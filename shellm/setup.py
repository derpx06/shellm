"""`shellm --setup`: check this computer, get the model, connect the shell, try it. Re-run any time; it only fixes what is missing.
Full screen on a terminal (restored on exit, Ctrl-C included); plain lines with --yes or without one.
  shellm --setup [--yes] [--model-dir DIR] [--model-url URL]"""
import re, locale, os, platform, select, shutil, signal, sys, termios, textwrap, threading, time
from . import download, engine, picker, shells
from .core import detect_distro

HERE = os.path.dirname(os.path.abspath(__file__))
MIRRORS = ["https://huggingface.co/Manas200/shellm/resolve/main"]  # web folders holding the model files
MODEL = "shellm-q8.gguf"
UTF8 = "utf" in (locale.getpreferredencoding(False) or "").lower()
MARK = {"ok": ("32", "✓" if UTF8 else "ok"), "note": ("33", "!" if UTF8 else "!"), "bad": ("31", "✗" if UTF8 else "x"), "info": ("2", "·" if UTF8 else "-")}
FAMILY = {"debian": "Debian family, packages with apt", "rhel": "Red Hat family, packages with dnf", "arch": "Arch family, packages with pacman",
          "alpine": "Alpine, packages with apk", "suse": "SUSE family, packages with zypper", "posix": "not recognised: answers stay generic"}
MAN = {"debian": "sudo apt install man-db", "rhel": "sudo dnf install man-db", "arch": "sudo pacman -S man-db", "alpine": "sudo apk add mandoc man-pages", "suse": "sudo zypper install man"}


def want_sha(name=MODEL):
    for line in open(os.path.join(HERE, "model.sha256")):
        if line.split()[1:] == [name]: return line.split()[0]
    raise download.Failed(f"no checksum for {name} in this shellm version")


def mb(n): return f"{n / 1e6:,.0f} MB" if n < 1e9 else f"{n / 1e9:.1f} GB"


# ---- the two faces: a full-screen page, or plain lines -------------------------------------------------------------

class Plain:
    """--yes, scripts, dumb terminals: every step prints, nothing waits for a key."""
    interactive = False
    def __enter__(self): return self
    def __exit__(self, *a): pass
    def page(self, step, title, rows, keys=""): print(f"\n[{step}/4] {title}"); [print("  " + text(r, plain=True)) for r in rows]
    def confirm(self, question, default=True): print(f"  {question} -> {'yes' if default else 'no'}"); return default
    def line(self, question, default=""): return default
    def progress(self, kind, done, total):
        p = progress_text(kind, done, total, 40, plain=True)
        if p and (done == total or time.time() - getattr(self, "_t", 0) > 2): self._t = time.time(); print("  " + p, flush=True)
    def wait(self): pass
    def done(self, step, text): pass
    def keep(self, rows): pass


class Screen(Plain):
    """A small block drawn under the cursor on /dev/tty (not the whole screen). Always gives the terminal back as it was."""
    interactive = True

    def __enter__(self):
        self.fd = os.open("/dev/tty", os.O_RDWR); self.old = self.cbreak(); self.last = None; self.t = 0; self.brief = {}; self.bar = ""; self.notes = []
        self.frame = 0; self.paused = False; self.alive = True; self.lock = threading.RLock()
        if picker.COLOR and not os.environ.get("SHELLM_NO_ANIM"): self.ticker = threading.Thread(target=self.tick, daemon=True); self.ticker.start()
        else: self.frame = 99  # no colour or no motion wanted: the finished picture, standing still
        self.drawn = 0; self.w("\x1b[?25l")
        signal.signal(signal.SIGWINCH, lambda *a: self.redraw()); signal.signal(signal.SIGTSTP, signal.SIG_IGN)
        for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT): signal.signal(s, self.interrupt)
        return self

    def cbreak(self):
        """No echo, one key at a time, but Ctrl-C stays a real interrupt: it must work while a download hangs."""
        old = picker.raw(self.fd); a = termios.tcgetattr(self.fd); a[3] |= termios.ISIG; termios.tcsetattr(self.fd, termios.TCSADRAIN, a)
        return old

    def tick(self):
        """About 10 pictures a second: the logo wave, the spinner. Stops while a line is being typed."""
        while self.alive:
            time.sleep(0.1)
            if not self.paused:
                with self.lock: self.frame += 1; self.redraw()

    def __exit__(self, *a):
        self.alive = False
        if getattr(self, "ticker", None): self.ticker.join(1)
        for s in (signal.SIGWINCH, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT, signal.SIGTSTP): signal.signal(s, signal.SIG_DFL)
        self.w("\x1b[?25h\x1b[0m\r\n"); termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old); os.close(self.fd)

    def interrupt(self, *a): raise KeyboardInterrupt
    def w(self, s): os.write(self.fd, s.encode())
    def size(self):
        try: c = os.get_terminal_size(self.fd); return max(40, c.columns), max(8, c.lines)
        except OSError: return 80, 24

    def page(self, step, title, rows, keys=""):
        self.last = (step, title, rows, keys); self.bar = ""; self.redraw()

    def done(self, step, text): self.brief[step] = text
    def keep(self, rows): self.notes = rows

    def redraw(self):
        with self.lock:
            if not self.paused: self._draw()  # a line is being typed: drawing would wipe it

    def _draw(self):
        if not self.last: return
        step, title, rows, keys = self.last; cols, lines = self.size(); width = min(cols - 4, 76); P = picker.paint
        tick, dot, ring, rule = ("✓", "●", "○", "─") if UTF8 else ("v", "*", "o", "-")
        out = [""]
        f = self.frame; wave = lambda i, j, t: P(f"1;38;5;{WAVE[(j // 2 + i + f // 2) % len(WAVE)]}", t)
        glint = lambda j: abs(j - ((f * 0.7) % 16 - 5))  # a bright spot sweeping across the word now and then
        if lines >= 18: out += ["  " + "".join(P(f"1;38;5;{231 if glint(j) < 0.8 else 189 if glint(j) < 1.7 else WAVE[(j * 2 + f // 2) % len(WAVE)]}", ch) for j, ch in enumerate("shellm")) + P("2", "   your terminal, now fluent in plain English"), ""]
        for n in range(1, 5):
            if lines < 18 and n != step: continue
            if n < step: out.append(f"  {P('1;32', tick)}  {P('32', NAMES[n].ljust(20))}{P('2', self.brief.get(n, '')[:width - 24])}")
            elif n == step:
                asking = "yes" in keys or "accept" in keys  # waiting for the person, not working
                out.append(f"  {P(f'1;38;5;{220 if asking else WAVE[(f // 2) % len(WAVE)]}', '?' if asking else SPIN[f % len(SPIN)])}  {P('1', NAMES[n].ljust(20))}{P('38;5;220', 'your turn' if asking else 'working')}")
            else: out.append(f"  {P('2', ring)}  {P('2', NAMES[n])}")
        out.append("")
        inner = width - 4
        body = [l for r in self.notes + ([""] if self.notes and rows else []) + rows for l in wrap(r, inner)] + (["", self.bar] if self.bar else [])
        room = max(2, lines - len(out) - 3)
        if len(body) > room: body = [P("2", "...")] + body[-(room - 1):]  # too tall: keep the newest lines (the question)
        out += ["  " + l for l in card(body, width, P)] + ["  " + P("2", keys[:cols - 4])]; self.used = len(out)
        self.w((f"\r\x1b[{self.drawn}A" if self.drawn else "\r") + "\x1b[K\r\n".join(out) + "\x1b[K\x1b[J"); self.drawn = len(out) - 1  # redraw in place

    def key(self, seconds=None):
        while True:
            if select.select([self.fd], [], [], seconds)[0]:
                k = picker.read_key(self.fd)
                if k == b"\x03": raise KeyboardInterrupt
                return k
            if seconds is not None: return b""

    def wait(self):
        """Enter continues; Esc goes back (the caller repeats the step before)."""
        while True:
            k = self.key()
            if k in (b"\r", b"\n"): return True
            if k == b"\x1b" or k == b"q": return False

    def confirm(self, question, default=True):
        step, title, rows, _ = self.last
        self.page(step, title, rows + ["", ("question", question + ("  [Y/n]" if default else "  [y/N]"))], "y yes   n no   enter " + ("yes" if default else "no"))
        while True:
            k = self.key().lower()
            if k in (b"y",) or (k in (b"\r", b"\n") and default): return True
            if k in (b"n", b"\x1b") or (k in (b"\r", b"\n") and not default): return False

    def line(self, question, default=""):
        """One typed line, drawn under the page (reuses the panel's editor). None when the person leaves."""
        from .tui import edit
        step, title, rows, _ = self.last
        self.page(step, title, rows, "enter accept   empty line: finish")
        with self.lock: self.paused = True
        self.w("\x1b[?25h\r\n" + picker.paint("1;38;5;45", ("  ❯ " if UTF8 else "  > ") + question)); self.drawn += 1
        termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)  # edit() sets raw mode itself
        try: return edit(self.fd, default)
        finally: self.cbreak(); self.w("\x1b[?25l"); self.paused = False

    def progress(self, kind, done, total):
        if time.time() - self.t < 0.1 and done != total: return  # at most 10 redraws a second
        self.t = time.time(); cols, _ = self.size()
        self.bar = progress_text(kind, done, total, min(cols - 4, 76) - 6); self.redraw()


def text(r, plain=False):
    """A row is a string, or (kind, text) with kind ok / note / bad / info / question / cmd."""
    if isinstance(r, str): return r
    kind, t = r
    if kind == "cmd": return "    " + t
    if kind == "question": return t
    code, sign = MARK[kind]
    return f"{sign} {t}" if plain else picker.paint(code, sign) + " " + t


def wrap(r, width):
    t = text(r)
    if isinstance(r, tuple) and r[0] == "cmd":  # shown whole, never cut: it is what will be written or run
        return ["    " + picker.paint("36", r[1][i:i + width - 4]) for i in range(0, max(len(r[1]), 1), width - 4)]
    indent = "  " if isinstance(r, tuple) and r[0] in MARK else ""
    return textwrap.wrap(t, width, subsequent_indent=indent, break_on_hyphens=False) or [""]


START = {}
RAMP = (63, 69, 105, 141, 177, 213)  # the download bar: indigo to pink


def vlen(t): return len(re.sub(r"\x1b\[[0-9;]*m", "", t))


def card(lines, width, P):
    """Lines inside a rounded, dim-blue frame (ASCII when the terminal is not UTF-8)."""
    tl, tr, bl, br, h, v = ("╭", "╮", "╰", "╯", "─", "│") if UTF8 else ("+", "+", "+", "+", "-", "|")
    c = lambda t: P("38;5;67", t)
    return [c(tl + h * (width - 2) + tr)] + [c(v) + " " + l + " " * (width - 4 - vlen(l)) + " " + c(v) for l in lines] + [c(bl + h * (width - 2) + br)]


def progress_text(kind, done, total, width, plain=False):
    if kind not in START or done < START[kind][1]: START[kind] = (time.time(), done)
    t0, d0 = START[kind]; spent = max(time.time() - t0, 1e-3); speed = (done - d0) / spent
    label = {"download": "fetching the brain", "copy": "copying the brain"}.get(kind, "checking")
    if not total: return f"{label}  {mb(done)}  {mb(speed)}/s"
    frac = min(1.0, done / total); left = (total - done) / speed if speed > 0 else 0
    info = f" {frac:4.0%}  {mb(done)} of {mb(total)}" + (f"  {mb(speed)}/s  {int(left // 60)}:{int(left % 60):02d} left" if kind in ("download", "copy") and done < total else "")
    pie = ""
    bar_w = max(10, width - len(info) - len(label) - 5)
    full = int(bar_w * frac)
    bar = ("█" * full + "░" * (bar_w - full)) if UTF8 else ("#" * full + "-" * (bar_w - full))
    return f"{pie}{label} " + (bar if plain else "".join(picker.paint(f"38;5;{RAMP[i * len(RAMP) // bar_w]}", ch) for i, ch in enumerate(bar[:full])) + picker.paint("2", bar[full:])) + info


LOGO = ["      _          _ _             ", "  ___| |__   ___| | |_ __ ___   ", " / __| '_ \\ / _ \\ | | '_ ` _ \\  ", " \\__ \\ | | |  __/ | | | | | | | ", " |___/_| |_|\\___|_|_|_| |_| |_| "]
BLUES = (51, 45, 39, 33, 99)
WAVE = (63, 69, 105, 141, 177, 213, 177, 141, 105, 69)  # indigo to pink and back, so the drift has no seam
SPIN = "◜◠◝◞◡◟" if UTF8 else "|/-\\"  # a ring that turns
PIE = "○◔◑◕●" if UTF8 else "01234"  # fills as the download goes
NAMES = {1: "Your computer", 2: "The little brain", 3: "Your terminal", 4: "First hello"}


# ---- the four steps --------------------------------------------------------------------------------------------------

def os_name():
    try: return next(l.split("=", 1)[1].strip().strip('"') for l in open("/etc/os-release") if l.startswith("PRETTY_NAME="))
    except (OSError, StopIteration): return "Linux"


def check_computer(ui):
    """Returns False when shellm cannot work here at all."""
    distro, arch = detect_distro(), platform.machine()
    rows, fatal = [], False
    rows.append(("ok" if distro != "posix" else "note", f"{os_name()}: {FAMILY[distro]}"))
    if arch == "x86_64":
        avx2 = "avx2" in open("/proc/cpuinfo").read()
        rows.append(("ok", "Processor: x86_64 with AVX2") if avx2 else ("bad", "Processor: x86_64 without AVX2 (older than about 2013): the model runtime cannot run here"))
        fatal |= not avx2
    elif arch in ("aarch64", "arm64"): rows.append(("ok", "Processor: ARM 64-bit"))
    else: rows.append(("bad", f"Processor: {arch} is not supported (x86_64 and ARM 64-bit only)")); fatal = True
    total = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"); free = engine.available_mb(); how = engine.mode(free)
    meaning = {"full": "Plenty: the model stays ready for 10 minutes after each use", "lean": "A bit short: shellm keeps a smaller copy and frees memory sooner",
               "tiny": "Short: shellm loads the model for each question and gives one answer", "none": "Too little free right now; close some programs"}
    rows.append(("ok" if how == "full" else "note", f"Memory: {mb(total)} total, {mb(free * 2**20)} free. {meaning[how]}"))
    os.makedirs(engine.data_dir(), exist_ok=True); disk = shutil.disk_usage(engine.data_dir()).free
    have = os.path.exists(os.path.join(engine.data_dir(), "model", MODEL))
    rows.append(("ok", f"Disk: {mb(disk)} free") if have or disk > 700 * 2**20 else ("bad", f"Disk: only {mb(disk)} free; the model needs about 600 MB"))
    fatal |= not have and disk < 600 * 2**20
    found = [s for s in shells.INIT if shutil.which(s)]; login = os.path.basename(os.environ.get("SHELL", ""))
    rows.append(("ok", f"Shells: {', '.join(found)}" + (f" (yours: {login})" if login in found else "")) if login in shells.INIT
                else ("note", f"Your shell ({login or 'unknown'}) cannot have commands typed onto its prompt; shellm will print them. bash, zsh and fish can."))
    if shutil.which("man"): rows.append(("ok", "Man pages: present (used to explain options)"))
    else: rows += [("note", "Man pages: not installed, so option explanations will be shorter. To add them:"), ("cmd", MAN.get(distro, "install man-db"))]
    if fatal: rows += ["", ("bad", "shellm cannot run on this computer.")]
    ui.keep([r for r in rows if isinstance(r, tuple) and r[0] in ("note", "bad", "cmd")]); ui.page(1, "This computer", rows); ui.done(1, f"{os_name()}, {mb(total)} memory")
    return not fatal


def get_model(ui, model_dir=None, model_url=None):
    dest = os.path.join(engine.data_dir(), "model", MODEL); want = want_sha()
    if os.path.exists(dest):
        ui.page(2, "Model", [("info", "Checking the installed model...")])
        if download.sha256(dest, ui.progress) == want:
            ui.page(2, "Model", [("ok", f"Installed and checked ({mb(os.path.getsize(dest))}).")]); ui.done(2, "already here, checked"); return True
        pass  # damaged or older: fetch() below replaces it only after the new file checks out
    sources = [os.path.join(model_dir, MODEL)] if model_dir else []
    bases = [model_url] if model_url else [os.environ["SHELLM_MODEL_URL"]] if os.environ.get("SHELLM_MODEL_URL") else MIRRORS
    sources += [b.rstrip("/") + "/" + MODEL for b in bases]
    dev = os.path.join(HERE, "..", "outputs", "gguf", MODEL)
    if not sources and os.path.exists(dev): sources = [dev]  # running from a source checkout
    while not sources:
        if not ui.interactive: raise download.Failed("no model source: pass --model-dir DIR (a folder with shellm-q8.gguf) or --model-url URL")
        ui.page(2, "Model", [("note", "No download address is set in this version yet."), "Type the folder that holds shellm-q8.gguf (a copy you were given, a USB stick...)."])
        folder = ui.line("folder: ")
        if folder is None: return False
        folder = os.path.expanduser(folder.strip())
        if os.path.isfile(os.path.join(folder, MODEL)): sources = [os.path.join(folder, MODEL)]
        elif os.path.isfile(folder) and folder.endswith(".gguf"): sources = [folder]
        else:
            ui.page(2, "Model", [("bad", f"No {MODEL} in {folder}.")])
            if not ui.confirm("Try another folder?"): return False
    web = sources[0].startswith(("http://", "https://"))
    ui.page(2, "Model", [("info", ("Downloading" if web else "Copying") + f" the model ({MODEL}, about 530 MB)." + (" Ctrl-C pauses; run  shellm --setup  again to continue." if web else ""))], "ctrl-c pause")
    download.fetch(sources, dest, want, ui.progress)
    os.chmod(dest, 0o644)
    for old in ("shellm-q4.gguf", "shellm-q4.gguf.part"):  # files of older versions
        if os.path.exists(os.path.join(os.path.dirname(dest), old)): os.remove(os.path.join(os.path.dirname(dest), old))
    rows = [("ok", "Model downloaded and checked." if web else "Model copied and checked.")]
    total = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    if total < 4.5 * 2**30 and not engine.small_for(dest):  # small machine: make the smaller copy now rather than at a busy moment
        ui.page(2, "Model", rows + [("info", "This computer has little memory: making a smaller copy of the model (a few seconds)...")], "")
        try: engine.make_small(dest); rows.append(("ok", "Smaller copy ready for when memory is short."))
        except Exception as e: rows.append(("note", f"Could not make the smaller copy ({e}); the full model will be used."))
    ui.page(2, "Model", rows); ui.done(2, "downloaded and checked" if web else "copied and checked"); return True


def connect_shell(ui):
    program = shutil.which("shellm") or os.path.join(os.path.expanduser("~/.local/bin"), "shellm")
    mine = shells.my_shells()
    files = " and ".join(shells.rc_file(sh).replace(os.path.expanduser("~"), "~") for sh in mine)
    ui.page(3, "Your shell", [f"shellm adds a few lines to {files}. A backup is kept the first time.", "",
                              ("info", "They let shellm type the command onto your prompt, and add the Alt-E shortcut."),
                              ("info", "Want to read them first?  shellm --init " + (mine[0] if mine else "bash"))])
    if not ui.confirm("Add them?"):
        ui.page(3, "Your shell", [("note", "Not added. shellm will print commands instead of typing them. Run  shellm --setup  again to add them.")]); ui.done(3, "skipped"); return True
    done = [(sh, shells.install_rc(sh, program)) for sh in mine]
    ui.page(3, "Your shell", [("ok" if r in ("added", "already set up") else "note", f"{sh}: {r}") for sh, r in done]
            + ["", ("info", "Open a new terminal (or reload the file) for it to work there.")]); ui.done(3, ", ".join(mine) + " connected")
    return True


def try_it(ui):
    from .cli import answer, plain, warnings
    from .ground import GAP, ground
    rows = ["Try one request, in your own words. The command is shown here, never run.", "", ("info", "For example: biggest files here, or: show my ip.  Enter on an empty line skips.")]
    first = True
    while True:
        ui.page(4, "Try it", rows)
        words = ui.line("you: ")
        if not words: ui.done(4, "skipped" if first else "tried it"); return True
        ui.page(4, "Try it", rows + ["", ("info", f"thinking about: {words}")], "")
        try: r = answer(words)
        except Exception as e: rows += ["", ("note", f"could not answer: {e or type(e).__name__}")]; continue  # e.g. not enough memory right now
        if not r["command"]: rows += ["", ("note", f"{words}: no command came out; try other words")]; continue
        command = ground(r["command"], words)[0]
        first = False; rows = ["Another? Enter on an empty line finishes.", "", ("question", f"you: {words}"), ("cmd", "$ " + command.replace(GAP, "____"))]
        rows += [("note", picker.clean(re.sub(r"\x1b\[[0-9;]*m", "", w)).strip()) for w in warnings(plain(command), r["warnings"], words)]


def has_tty():
    try: os.close(os.open("/dev/tty", os.O_RDWR)); return True
    except OSError: return False


def run(argv):
    rest = list(argv)
    while rest:  # anything unknown must not start a setup that may edit startup files
        a = rest.pop(0)
        if a in ("--model-dir", "--model-url") and rest: rest.pop(0)
        elif a not in ("--yes", "-y"):
            print("usage: shellm --setup [--yes] [--model-dir DIR] [--model-url URL]", file=sys.stdout if a in ("--help", "-h") else sys.stderr)
            return 0 if a in ("--help", "-h") else 2
    yes = "--yes" in argv or "-y" in argv
    arg = lambda name: argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else None
    tty = not yes and sys.stdin.isatty() and os.environ.get("TERM", "dumb") != "dumb" and has_tty()
    try:
        with (Screen() if tty else Plain()) as ui:
            step = 1
            while step <= 4:
                if step == 1: ok = check_computer(ui)
                elif step == 2: ok = get_model(ui, arg("--model-dir"), arg("--model-url"))
                elif step == 3: ok = connect_shell(ui)
                else: ok = try_it(ui) if ui.interactive else True
                if step == 1 and not ok:
                    if ui.interactive: ui.wait()
                    return 1
                step += 1
            if ui.interactive:
                ui.keep([]); ui.page(5, "Ready", ready_rows(), "enter  finish"); ui.wait()
        print(summary())
        return 0
    except KeyboardInterrupt:
        print("shellm setup stopped. Run  shellm --setup  again any time; a download continues where it stopped."); return 130
    except download.Failed as e:
        print(f"shellm setup: {e}", file=sys.stderr); return 1


def ready_rows():
    login = os.path.basename(os.environ.get("SHELL", "")); rc = shells.rc_file(login) if login in shells.INIT else None
    rows = [("ok", "shellm is ready."), "", "shellm show my ip        the command appears on your prompt; Enter runs it", "type words, press Alt-E  the same, right where you typed",
            "shellm                   a small panel to compare answers", "", ("info", "Marks before a command:  !! can destroy data   ! know this first   ~ changes something")]
    if rc: rows += ["", ("info", f"Open a new terminal, or run:  source {rc.replace(os.path.expanduser('~'), '~')}")]
    return rows


def summary():
    paint = picker.paint if sys.stdout.isatty() else (lambda code, t: t)
    login = os.path.basename(os.environ.get("SHELL", "")); rc = shells.rc_file(login) if login in shells.INIT else None
    lines = ["", paint("1", "shellm is ready."), "",
             "  shellm show my ip        the command appears on your prompt; read it, press Enter to run it",
             "  type words, press Alt-E  the same, right where you typed",
             "  shellm                   a small panel to compare answers", "",
             paint("2", "  Marks before a command:  !! can destroy data   ! know this first   ~ changes something")]
    if rc: lines += ["", paint("2", f"  Open a new terminal, or run:  source {rc.replace(os.path.expanduser('~'), '~')}")]
    return "\n".join(lines) + "\n"
