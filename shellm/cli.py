"""shellm: say what you want, get the Linux command typed on your prompt. Nothing is ever run for you.

  shellm show my ip            the command appears on your next prompt; press Enter to run it
  shellm                       a small panel: type the words, compare answers, pick one
  words, then Alt-E            turns what you typed into a command; Alt-E again shows other answers
  shellm --explain 'COMMAND'   what a command does and how risky it is, without running it

  --setup     set up or repair (checks, model, shell, try it)     --doctor   check everything
  --status    is the model loaded         --stop        free its memory
  --make-small  a smaller model copy for low-RAM machines
  --install-shell [bash|zsh|fish]         --uninstall   remove everything
  --version   --update   install the newest version
  --update-check on|off   the once-a-day ask for a newer version (only a plain request to shellm.derpx06.com)

Before the command: !! can destroy data, ! know this first, ~ changes something, no mark: only looks."""
import os, re, shutil, sys, threading, time
from . import __version__, engine, serve, shells, update
from .core import LANG_PKG, BUILTINS, choose, detect_distro, help_text, programs, prompt_tag, system_command, to_local, normalise, parse_output, fit
from .explain import explain
from .ground import SLOT, GAP, ground, last as slot_info, local_hint
from .safety import level
from .rerank import missed, opposite

COLOR = sys.stderr.isatty() and "NO_COLOR" not in os.environ
RED, YELLOW, DIM, OFF = ("\033[31m", "\033[33m", "\033[2m", "\033[0m") if COLOR else ("",) * 4



def answer(request, full=False):
    """full: more samples and no early stop, for the list of other answers."""
    distro = detect_distro(); tag = prompt_tag(request, distro)
    ask = lambda t: choose([to_local(normalise(parse_output(c))) for c in serve.candidates(request, t, 6 if full else 4, None if full else 3)])
    r = ask(tag)
    hint = local_hint(request)  # the words name a folder or program that exists here: that beats a guess
    if hint and (hint.startswith(("cd ", "claude", "codex")) or r["confidence"] < 0.75):  # an installed coding assistant that the words name, with start/resume/continue
        return {**r, "command": hint, "confidence": 1.0, "warnings": []}
    if tag == "posix" and distro != "posix" and system_command(r["command"]) and not LANG_PKG.search(request): r = ask(distro)  # the words did not say it, the answer did
    if distro == "posix" and system_command(r["command"]): r["warnings"].append("unknown-distro")
    return {**r, "command": fit(r["command"])}


def is_unsure(request, r):
    return r["confidence"] < 0.75 or bool(opposite(request, r["command"])) or bool(missed(request, r["command"])) or any(w.startswith("unknown-flag") for w in r["warnings"])


def warnings(cmd, extra=(), request=""):
    """!! red: can destroy.  ! yellow: know before Enter.  ~ it changes something.  Nothing: it only looks."""
    kind, why = level(cmd)
    mark = {"red": f"{RED}!! ", "yellow": f"{YELLOW}! ", "change": f"{DIM}~ "}
    out = [mark[kind] + w + OFF for w in why] if why else []
    out = [f"{RED}!! your words say {w}: check it{OFF}" for w in opposite(request, cmd)] + out
    for prog in dict.fromkeys(p for p, _ in programs(cmd)):
        if not prog.startswith(("./", "/", "~", "$", "(")) and prog not in BUILTINS and not shutil.which(prog): out.append(f"{YELLOW}! {prog} is not installed here{OFF}")
    if "bash-syntax" in extra: out.append(f"{YELLOW}! this may not be a valid command{OFF}")
    if "unknown-distro" in extra: out.append(f"{YELLOW}! shellm does not know your Linux: check the package or service command{OFF}")
    if serve.last_mode == "tiny": out.append(f"{DIM}(little free RAM: one answer only, no second opinion){OFF}")
    return out


def summary(cmd):
    """One line about a command: what its options mean, else what its program is."""
    flags = [f"{f} {why}" for _, f, why in explain(cmd) if why]
    if flags: return "; ".join(flags[:3])
    for prog, _ in programs(cmd)[:1]:
        lines = help_text(prog).splitlines()
        for i, line in enumerate(lines[:40]):
            if line.strip() == "NAME" and i + 1 < len(lines): return lines[i + 1].split(" - ")[-1].strip()
    return ""


SPIN = "◜◠◝◞◡◟" if "utf" in (sys.stderr.encoding or "").lower() else "|/-\\"
WAVE = (75, 75, 75, 74, 74, 68, 74, 74, 75, 75)  # one soft blue with a slight shimmer


def thinking(frame, seconds):
    """One picture of the wait: a spinner, the word with a colour wave running through it, and the time so far."""
    if not COLOR: return "thinking..."
    word = "".join(f"\033[1;38;5;{WAVE[(i + frame) % len(WAVE)]}m{c}" for i, c in enumerate("thinking"))
    return f"\033[1;38;5;{WAVE[frame % len(WAVE)]}m{SPIN[frame % len(SPIN)]}\033[0m {word}\033[0m \033[2m{seconds:.1f}s\033[0m"


def waiting(fn, widget):
    """Run fn, showing a hint only if it is slow. In a key binding, Ctrl-C / Esc cancels without losing the typed line."""
    try: fd = os.open("/dev/tty", os.O_RDWR)
    except OSError: return fn()
    from . import picker
    old = picker.raw(fd) if widget else None
    box, shown, frame, t0 = {}, False, 0, time.time()
    t = threading.Thread(target=lambda: box.update(_run(fn)), daemon=True); t.start()
    try:
        t.join(0.3)
        while t.is_alive():
            if COLOR or not shown: os.write(fd, b"\r" + thinking(frame, time.time() - t0).encode() + b"\033[K"); shown = True
            frame += 1
            if widget and picker.select.select([fd], [], [], 0.1)[0] and os.read(fd, 16) in (b"\x03", b"\x1b"): raise KeyboardInterrupt
            t.join(0.1 if not widget else 0)
    finally:
        if shown: os.write(fd, b"\r\033[K")
        if old: picker.termios.tcsetattr(fd, picker.termios.TCSADRAIN, old)
        os.close(fd)
    if "error" in box: raise box["error"]
    return box["value"]


def _run(fn):
    try: return {"value": fn()}
    except BaseException as e: return {"error": e}


def say(lines, widget=None):
    if not lines: return
    if widget in ("zsh", "fish"): print(file=sys.stderr)  # these two keep the cursor on the prompt line
    print("\n".join(lines), file=sys.stderr, flush=True)


def alternatives(request, r, current, widget):
    """Up to 3 different answers: the one in hand, the most common one, one under the other label, then the rest."""
    distro = detect_distro()
    other_tag = "posix" if prompt_tag(request, distro) == distro else distro  # differs more than one more sample would
    other = choose([to_local(normalise(parse_output(c))) for c in waiting(lambda: serve.candidates(request, other_tag, 1, None), widget)])["command"]
    ranked = list(r["tally"])
    grounded = [ground(c, request)[0] for c in ranked[:1] + [other] + ranked[1:] if c]
    return list(dict.fromkeys(fit(c) for c in [current] + grounded if c))[:3]


TAGS = {"red": "DESTRUCTIVE.", "yellow": "CAREFUL.", "change": "changes things."}


def menu(commands, words=None):
    from .picker import pick as choose_one
    items = [(c, " ".join(filter(None, [TAGS.get(level(plain(c))[0], ""), summary(plain(c))]))) for c in commands]
    return choose_one(items + ([(words, "back to your words")] if words else []))


def fill_gap(command, about):
    """No file was named: let the user pick one of the real files here (Esc: type it yourself)."""
    from .ground import quote
    kind = slot_info["slot"]
    if kind not in (None, "file", "dir"): return command  # a host, user, package... cannot be picked from a list: type it at the cursor
    files = sorted(f for f in os.listdir(".") if not f.startswith(".") and (kind != "dir" or os.path.isdir(f)))[:12]
    if not files: return command
    say(about[:0] + [f"{YELLOW}? which one? (arrows, Enter; Esc: type it yourself){OFF}"])
    got = choose_pick([(command.replace(GAP, quote(f, ""), 1), f + ("/" if os.path.isdir(f) else "")) for f in files])
    return got or command


def choose_pick(items):
    from .picker import pick
    return pick(items)


def plain(command): return command.replace(GAP, "")


def out(command):
    """Print for the hook (which moves the cursor to the gap) or for a person or script."""
    print(command if os.environ.get("SHELLM_HOOK") else plain(command), flush=True)
    if not os.environ.get("SHELLM_HOOK") and sys.stdout.isatty() and sys.stderr.isatty():  # a person, but this terminal has no hook: say why nothing was typed for them
        print(f"{DIM}({no_hook()}){OFF}", file=sys.stderr)


def interactive():
    """A person is watching: stderr is a terminal and there is one to read keys from."""
    if not sys.stderr.isatty(): return False
    try: os.close(os.open("/dev/tty", os.O_RDWR)); return True
    except OSError: return False


def no_hook():
    """Why the command was only printed: only the shell hook can put it on the prompt, and a program cannot load it into a running shell."""
    from . import shells
    try: parent = open(f"/proc/{os.getppid()}/comm").read().strip()
    except OSError: parent = ""
    if parent not in shells.INIT: return "to have it typed on your prompt, use shellm from bash, zsh or fish"
    return f"not typed on your prompt: shellm is not loaded in this terminal yet. Open a new one, or run:  source {shells.rc_file(parent)}"


def one(request, widget=None):
    r = waiting(lambda: answer(request), widget is not None)
    if not r["command"]: say(["shellm: no command came out; try other words"], widget); return 2
    command, found, others = ground(r["command"], request)  # check its file and device names against your words and this computer
    about = [f"{YELLOW}? {n}{OFF}" for n in found]
    if GAP in command and interactive(): command = fill_gap(command, about)
    if SLOT.search(r["command"]): r = {**r, "warnings": [w for w in r["warnings"] if w != "bash-syntax"]}  # <file> reads as a redirect to bash: the gap, not an error
    unsure = is_unsure(request, r)
    if (unsure or others) and GAP not in command:
        options = list(dict.fromkeys([command] + others + (alternatives(request, r, command, widget is not None) if unsure else [])))[:3] if interactive() else [command]
        if len(options) > 1:
            say([f"{YELLOW}? not sure - pick one (arrows, Enter; Esc: none){OFF}"], widget)
            command = menu(options)
            if command is None: return 1
            say(about + warnings(plain(command), (), request))
        else: say(about + warnings(command, r["warnings"], request) + [f"{YELLOW}? not sure - check it before you run it{OFF}"] * unsure, widget)
    else: say(about + warnings(plain(command), r["warnings"], request), widget)
    out(command)
    return 0


def pick(request, current):
    """Alt-E on a suggestion: other answers, or back to the words."""
    if not request.strip(): return 1  # a command chosen in the panel: there are no words to ask again
    r = waiting(lambda: answer(request, full=True), True)
    got = menu(alternatives(request, r, current, True), words=request)
    if got is None: return 1
    if got not in (current, request): say(warnings(plain(got), (), request), "bash")
    out(got)
    return 0


def explain_command(command):
    """What a command does, from its own text and your man pages. It is never run."""
    command = command.strip()
    if not command: print("usage: shellm --explain 'COMMAND'"); return 2
    kind, why = level(command)
    print({"red": f"{RED}!! can destroy data{OFF}", "yellow": f"{YELLOW}! know this first{OFF}", "change": f"{DIM}~{OFF}"}.get(kind, "only looks, changes nothing") + (f" {'; '.join(why)}" if why else ""))
    for prog in dict.fromkeys(p for p, _ in programs(command) if any(c.isalnum() for c in p)):
        about = next((l.strip() for l in help_text(prog).splitlines() if " - " in l), "")
        print(f"  {about[:100] if about else prog + ('' if shutil.which(prog) or prog in BUILTINS else '  (not installed here)')}")
    for _, flag, meaning in explain(command):
        if meaning: print(f"    {flag:14} {meaning[:90]}")
    return 0


def status():
    s = serve.call({"status": 1}, 2)
    print(f"model loaded: {s['model']} (process {s['pid']}, {s.get('mode', '?')} mode)" if s else "model not loaded (it loads on your next question)")
    found = engine.models(); small = found and engine.small_for(found[0])
    print(f"free RAM: {engine.available_mb()} MB -> {engine.mode()} mode; model: {', '.join(map(os.path.basename, found)) or 'NONE'}" + (", small copy ready" if small else ""))


def doctor():
    from . import download, setup
    found = engine.models()
    try: intact = bool(found) and download.sha256(found[0]) == setup.want_sha(os.path.basename(found[0]))
    except (OSError, download.Failed): intact = False
    checks = [("model file" + ("" if intact else " (missing, damaged or another version: run  shellm --setup)"), intact), ("man pages (for warnings and explanations)", bool(shutil.which("man"))),
              ("shell hook", any(os.path.exists(shells.rc_file(s)) and shells.BEGIN in open(shells.rc_file(s), errors="surrogateescape").read() for s in shells.INIT)),
              (f"enough free RAM ({engine.available_mb()} MB, {engine.mode()} mode)", engine.mode() != "none")]
    try: import llama_cpp; checks.insert(0, ("llama.cpp runtime", True))  # noqa: F401
    except Exception as e: checks.insert(0, (f"llama.cpp runtime ({e})", False))
    optional = ("man pages", "enough free RAM", "shell hook")
    for name, ok in checks: print(("ok      " if ok else "note    " if name.startswith(optional) else "MISSING ") + name)
    return 0 if all(ok or name.startswith(optional) for name, ok in checks) else 1


def uninstall():
    serve.call({"stop": 1}, 5)
    for s in shells.INIT:
        if shells.uninstall_rc(s): print(f"removed the hook from {shells.rc_file(s)}")
    link = os.path.expanduser("~/.local/bin/shellm")
    if os.path.islink(link) and os.path.realpath(link).startswith(os.path.realpath(engine.data_dir())): os.remove(link); print(f"removed {link}")
    if os.path.isdir(os.path.join(engine.data_dir(), "venv")): shutil.rmtree(engine.data_dir()); print(f"removed {engine.data_dir()}")


def main(argv=None):
    if sys.stdout is None: sys.stdout = open(os.devnull, "w")  # started with stdout closed
    argv = sys.argv[1:] if argv is None else argv
    head, rest = (argv[0] if argv else "--help"), argv[1:]
    try:
        if not argv:
            if sys.stdin.isatty():  # the panel: type the words, choose an answer
                from .tui import run
                got = run()
                if not got: return 1
                say(warnings(plain(got[1]), (), got[0])); out(got[1]); return 0
            print(__doc__, file=sys.stderr if os.environ.get("SHELLM_HOOK") else sys.stdout); return 0
        if head in ("--help", "-h"): print(__doc__); return 0
        if head == "--version": print(__version__); update.enabled() and update.note() and print(update.note(), file=sys.stderr); return 0
        if head == "--update": return update.update()
        if head == "--check-update": update.check(); return 0
        if head == "--update-check": return update.switch(rest[0] if rest else "")
        if head == "--init":  # its output is eval'd by the shell: a wrong name must never reach the model
            if len(rest) == 1 and rest[0] in shells.INIT: print(shells.INIT[rest[0]]); return 0
            print("usage: shellm --init bash|zsh|fish", file=sys.stderr); return 2
        if head == "--status": status(); return 0
        if head == "--stop": serve.call({"stop": 1}, 5); print("stopped"); return 0
        if head == "--make-small": print("making a smaller copy of the model for low RAM (a few seconds)..."); print(f"ready: {engine.make_small()}"); return 0
        if head == "--doctor": return doctor()
        if head == "--explain": return explain_command(" ".join(rest))
        if head in ("--setup", "--welcome"):
            from .setup import run
            return run(rest)
        if head == "--install-shell":
            bad = [s for s in rest if s not in shells.INIT]
            if bad: print(f"shellm: unknown shell '{bad[0]}' (bash, zsh or fish)", file=sys.stderr); return 2
            program = shutil.which("shellm") or os.path.abspath(sys.argv[0])
            for s in rest or shells.my_shells(): print(f"{s}: {shells.install_rc(s, program)} ({shells.rc_file(s)})")
            return 0
        if head == "--uninstall":
            if rest: print("usage: shellm --uninstall   (removes shellm; it takes no other words)", file=sys.stderr); return 2
            uninstall(); return 0
        if head == "--widget" and rest[:1]: return one(" ".join(rest[1:]).removeprefix("-- "), widget=rest[0])
        if head == "--pick" and len(rest) == 2: return pick(*rest)
        if head.startswith("--") and head != "--": print(f"shellm: unknown option {head}  (try: shellm --help; for words that start with a dash: shellm -- words)", file=sys.stderr); return 2
        words = argv[1:] if head == "--" else argv
        request = " ".join(words).strip()
        if not request: print(__doc__); return 0
        code = one(request)
        if not os.environ.get("SHELLM_HOOK") and sys.stderr.isatty() and update.enabled() and update.note(): print(f"{DIM}{update.note()}{OFF}", file=sys.stderr)
        update.maybe_check()
        return code
    except KeyboardInterrupt: return 130
    except BrokenPipeError:  # the reader went away (shellm ... | head): nothing to say
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno()); return 0
    except Exception as e:  # never a Python traceback in someone's shell
        if os.environ.get("SHELLM_DEBUG"): raise
        print(f"shellm: {e or type(e).__name__}  (try: shellm --doctor)", file=sys.stderr); return 1


if __name__ == "__main__": sys.exit(main())
