"""The checks around the model: natural language -> ONE shell command.

Pipeline: detect distro -> sample candidates -> filter (one line, bash -n, known binary, flags in the man page) ->
majority vote -> best answer + confidence + warnings. No program named by the model is ever executed.
"""
import os, re, shlex, shutil, subprocess
from collections import Counter

SYSTEM = "Convert the request to one Linux shell command. Output only the command."
DISTRO_TAGS = {"debian": "debian", "ubuntu": "debian", "linuxmint": "debian", "raspbian": "debian", "kali": "debian",
               "rhel": "rhel", "fedora": "rhel", "centos": "rhel", "rocky": "rhel", "almalinux": "rhel", "amzn": "rhel",
               "arch": "arch", "manjaro": "arch", "endeavouros": "arch", "alpine": "alpine",
               "opensuse": "suse", "opensuse-leap": "suse", "opensuse-tumbleweed": "suse", "sles": "suse"}
# requests whose answer depends on the distro. Only these get the distro tag: with it, "list files" on Arch became "pacman -Ql".
DISTRO_WORDS = re.compile(r"\b(install\w*|uninstall\w*|reinstall\w*|upgrad\w*|downgrad\w*|updat(e|es|ing)|packages?|pkgs?|dependenc\w*|repos?|repositor\w*|mirrors?|"
                          r"apt|apt-get|dpkg|dnf|yum|rpm|pacman|apk|zypper|services?|daemons?|firewall|autostart|(on|at) boot)\b", re.I)


TYPO_WORDS = ("install", "uninstall", "reinstall", "upgrade", "downgrade", "update", "package", "packages", "dependency", "repository", "firewall", "service", "services")


def one_slip(a, b):
    """Same word with at most one typing slip: a letter missing, extra, wrong, or two neighbours swapped."""
    if abs(len(a) - len(b)) > 1: return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]: i += 1
    return a[i + 1:] == b[i + 1:] or a[i:] == b[i + 1:] or a[i + 1:] == b[i:] or (a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:])


LANG_PKG = re.compile(r"\b(pip3?|npm|npx|yarn|pnpm|gem|cargo|composer|conda|venv|virtualenv|python3?|node|nodejs|ruby|rust|golang|go get)\b", re.I)  # these installs are not the distro's package manager


NAMED = [(re.compile(p, re.I), t) for p, t in (
    (r"\b(ubuntu|debian|mint|raspbian|kali|pop!?_?os|apt(-get)?)\b", "debian"), (r"\b(fedora|rhel|red ?hat|centos|rocky|alma(linux)?|dnf|yum)\b", "rhel"),
    (r"\b(arch( ?linux)?|manjaro|endeavou?r(os)?|pacman)\b", "arch"), (r"\balpine\b|\bapk\b", "alpine"), (r"\b(open ?suse|suse|tumbleweed|zypper)\b", "suse"))]


def prompt_tag(request, distro):
    """The distro the request names ('on fedora'), else the host distro for requests about installing, packages, services or the firewall (typos allowed), else posix."""
    if LANG_PKG.search(request): return "posix"
    for rx, t in NAMED:
        if rx.search(request): return t
    if DISTRO_WORDS.search(request): return distro
    words = re.findall(r"[a-z]{5,}", request.lower())  # short words give too many false matches
    return distro if any(one_slip(w, k) for w in words for k in TYPO_WORDS) else "posix"


SYSTEM_TOOLS = {"apt", "apt-get", "apt-cache", "dpkg", "dnf", "yum", "rpm", "pacman", "apk", "zypper", "systemctl", "journalctl", "service", "rc-service", "rc-update", "firewall-cmd", "ufw", "snap"}


def system_command(cmd):
    """Does this answer install things or manage services? Then the right form depends on the distro."""
    return any(os.path.basename(p) in SYSTEM_TOOLS or (p in ("cargo", "pip", "pip3", "npm") and "install" in argv) for p, argv in programs(cmd))


def detect_distro(os_release="/etc/os-release"):
    try:
        kv = dict(l.strip().split("=", 1) for l in open(os_release) if "=" in l)
    except OSError:
        return "posix"
    ids = [kv.get("ID", "").strip('"').lower()] + kv.get("ID_LIKE", "").strip('"').lower().split()
    for i in ids:
        if i in DISTRO_TAGS: return DISTRO_TAGS[i]
    return "posix"


def to_local(command, have=shutil.which):
    """Same job, with a tool this computer has. Only plain one-program commands are rewritten; anything else is left alone.
    Also: a new login user gets a home folder (useradd without -m leaves none on several distros)."""
    words = command.split()
    if not words or re.search(r"[|;&<>$`'\"\\(){}]", re.sub(r"<\w+>", "x", command)): return command
    prog, args = words[0], words[1:]
    opts, names = [a for a in args if a.startswith("-")], [a for a in args if not a.startswith("-")]
    new = None
    if not have(prog):
        if prog == "adduser" and len(names) == 2 and not opts: new = ["usermod", "-aG", names[1], names[0]]
        elif prog == "adduser" and len(names) <= 1 and not opts: new = ["useradd", "-m"] + (names or ["<user>"])
        elif prog == "addgroup" and len(names) == 2 and not opts: new = ["usermod", "-aG", names[1], names[0]]
        elif prog == "addgroup" and len(names) == 1 and not opts: new = ["groupadd"] + names
        elif prog == "deluser" and len(names) == 2 and not opts: new = ["gpasswd", "-d"] + names
        elif prog == "deluser" and len(names) == 1 and set(opts) <= {"--remove-home"}: new = ["userdel"] + (["-r"] if opts else []) + names
        elif prog == "delgroup" and len(names) == 1 and not opts: new = ["groupdel"] + names
        elif prog == "ifconfig" and not args: new = ["ip", "addr"]
        elif prog == "netstat" and opts and not names and set("".join(opts)) <= set("-tulpna"): new = ["ss"] + opts
        elif prog == "route" and set(args) <= {"-n"}: new = ["ip", "route"]
        elif prog == "service" and len(names) == 2 and not opts: new = ["systemctl", names[1], names[0]]
        if new and not have(new[0]): new = None
    if prog == "useradd" and len(names) == 1 and not opts and have("useradd"): new = ["useradd", "-m"] + names
    return " ".join(new) if new else command


def normalise(cmd):
    return re.sub(r"\s+", " ", cmd.strip())


def parse_output(text):
    """First non-empty line, markdown fences/backticks/`$ ` and control characters (terminal escape codes) stripped."""
    t = re.sub(r"^```[a-zA-Z]*\n?", "", text.strip()).replace("```", "")
    t = "".join(c if c.isprintable() or c in "\n\t" else " " for c in t)
    for line in t.splitlines():
        line = line.strip()
        if line.count("`") == 2 and line[0] == line[-1] == "`" or line.count("`") == 1: line = line.strip("`").strip()
        line = re.sub(r"^\$\s+", "", line)
        if line: return line
    return ""


def syntax_ok(cmd):
    return subprocess.run([shutil.which("bash") or "sh", "-n"], input=cmd, text=True, capture_output=True).returncode == 0  # -n only parses


WRAPPERS = {"sudo", "doas", "env", "nohup", "time", "nice", "ionice", "xargs", "timeout", "stdbuf", "setsid", "flock", "chroot", "command", "builtin", "exec", "busybox", "unbuffer", "strace"}


def programs(cmd):
    """Program names of every simple command in a pipeline/list (best effort)."""
    out = []
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=True); lex.whitespace_split = True
        cur = []
        for t in lex:
            if t and not t.strip(";|&"):
                if cur: out.append(cur); cur = []
            else: cur.append(t)
        if cur: out.append(cur)
    except ValueError:
        return []
    split = []
    for argv in out:  # find ... -exec CMD ARGS {} +  -> two commands (find, CMD)
        k = next((i for i, x in enumerate(argv) if x in ("-exec", "-execdir", "-ok") and i + 1 < len(argv)), None)
        if k is None: split.append(argv); continue
        rest = argv[k + 1:]; rest = rest[:rest.index("+")] if "+" in rest else rest
        split += [argv[:k], rest]
    progs = []
    for argv in split:
        while argv and argv[0] in ("do", "then", "else", "elif", "if", "while", "until", "!", "{", "(", "time"): argv = argv[1:]
        a = argv
        while a and re.match(r"^\w+=", a[0]): a = a[1:]  # leading VAR=value only: `dd of=x` keeps its words
        while len(a) > 1 and os.path.basename(a[0]) in WRAPPERS:  # look through wrappers and their options
            if a[0] == "command" and a[1] in ("-v", "-V"): break  # only asks where a program is
            name, k = os.path.basename(a[0]), 1
            while k < len(a) - 1 and (a[k].startswith("-") or re.match(r"^\w+=", a[k])): k += 2 if a[k] in ("-u", "-g", "-n", "-I", "-d", "-P") else 1
            if name in ("timeout", "flock", "chroot") and k < len(a) - 1: k += 1  # their first word is a duration, lock file or folder
            a = a[min(k, len(a) - 1):]; argv = a
        if a: progs.append((a[0], a))
    return progs


_help_cache = {}


def help_text(prog):
    """The man page only. The program itself is NEVER run: its name comes from the model, and many scripts ignore --help."""
    if prog not in _help_cache:
        txt = ""
        if re.fullmatch(r"[A-Za-z0-9_][\w.+-]*", prog):
            try: txt = subprocess.run(["man", prog], capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL, env={**os.environ, "MANPAGER": "cat", "PAGER": "cat", "MANWIDTH": "200"}).stdout
            except Exception: pass
            txt = re.sub(r".\x08", "", txt)  # overstrike bold/underline
        _help_cache[prog] = txt
    return _help_cache[prog]


BUILTINS = {"cd", "export", "echo", "test", "[", "true", "false", "set", "read", "exit", "printf", "type", "ulimit", "umask", "alias", "unalias", "history", "jobs", "fg", "bg", "wait", "source", ".",
            "pwd", "kill", "command", "exec", "eval", "shift", "return", "unset", "readonly", "local", "declare", "trap", "for", "while", "if", "do", "done", "then", "fi", "else", "elif", "until", "case", "esac", "select", "{", "}", "[[", "!"}


def check_candidate(cmd, local=True):
    """Return (ok, reasons). local=True also checks that binaries exist and long flags appear in this machine's --help."""
    why = []
    if not cmd or "\n" in cmd: why.append("not-one-line")
    if cmd.startswith(("```", "$ ", "#")): why.append("not-a-command")
    if not why and not syntax_ok(cmd): why.append("bash-syntax")
    if not why and local:
        for prog, argv in programs(cmd):
            if prog.startswith(("./", "/", "~", "$", "(")) or prog in BUILTINS: continue
            if shutil.which(prog) is None: why.append(f"missing-binary:{prog}"); continue
            long = [t.split("=", 1)[0] for t in argv[1:4] if t.startswith("--") and len(t) > 3]  # first words only (cheap, few false alarms)
            if long:  # read the man page only when there is something to check
                ht = help_text(prog)
                if len(ht) > 200: why += [f"unknown-flag:{prog} {name}" for name in long if name not in ht]
    return (not why), why


def _same(c):
    c = re.sub(r"['\"]", "", c); c = re.sub(r" -- ", " ", c); c = re.sub(r"(\S)/(\s|$)", r"\1\2", c); c = re.sub(r"-n ?(\d+)", r"-n\1", c)
    return re.sub(r"\s+", " ", c).strip()


def choose(candidates, local=True):
    """candidates: list of raw model outputs. Returns dict(command, confidence, valid, warnings, tally)."""
    cleaned = [normalise(parse_output(c)) for c in candidates]
    verdicts = [(c,) + check_candidate(c, local) for c in cleaned]
    good = [c for c, ok, _ in verdicts if ok]
    pool = good if good else [c for c in cleaned if c]
    tally = Counter(pool)
    if tally:  # the same command spelled differently (quotes, "--", a trailing slash, -n 10 / -n10) is one vote
        groups = {}
        for c, n in tally.items(): groups.setdefault(_same(c), []).append((n, c))
        tally = Counter({max(g)[1]: sum(n for n, _ in g) for g in groups.values()})
    if not tally: return {"command": "", "confidence": 0.0, "valid": False, "warnings": ["no candidate"], "tally": {}}
    best, n = tally.most_common(1)[0]
    reasons = [] if good else sorted({w for c, ok, ws in verdicts if c == best for w in ws})
    return {"command": best, "confidence": round(n / len(cleaned), 2), "valid": bool(good), "warnings": reasons, "tally": dict(tally.most_common(3))}
