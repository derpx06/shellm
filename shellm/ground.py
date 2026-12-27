"""Check the names in a command against the user's words and this computer, because the model cannot see either.

  a file that is not there but exists once below this folder -> use the real path
  several such files                                         -> offer each
  a network device this machine does not have                -> use the active one
  a made-up name (not in your words, not on this machine)    -> take it out and leave the cursor in the gap
Only reads the filesystem; nothing is run. Names being created (mkdir x, cp a NEW, > out) are left alone."""
import os, re, shlex, shutil

GAP = "\x1f"
SLOT = re.compile(r"<(file|dir|name|package|service|host|word|user|url|container|pid|dest|port|message|pattern|old|new|command|zone|group|database)>")
last = {"slot": None}  # kind of the slot the last ground() call turned into a gap (cli reads it right after)  # where the cursor goes; the shell hook removes it
WORD = re.compile(r"""'[^']*'|"(?:\\.|[^"\\])*"|(?:\\.|[^\s;|&<>()'"\\])+|[;|&<>()]+""")
IFACE = re.compile(r"^(eth\d+|wlan\d+|en[ops]\d\w*|wlp\d\w*)$")
FAKE = re.compile(r"(\bexample\.(com|org|net)\b|1234567890|<[A-Za-z_ -]+>|\byour[_-]\w+|/path/to/|^(file|filename|yourfile|myfile|example)(\.\w+)?$)", re.I)
FILE_LIKE = re.compile(r"^(~|\.{1,2})?/|/|\.[A-Za-z][A-Za-z0-9]{0,7}(\.(gz|xz|bz2|zst))?$")
SYSTEM = ("/etc/", "/var/", "/proc/", "/sys/", "/dev/", "/usr/", "/run/", "/boot/", "/opt/", "/tmp/")
# programs whose arguments name files that must already exist
READERS = set("cat head tail less more tac wc stat file ls du rm shred chmod chown chgrp md5sum sha1sum sha256sum nl sort uniq cut nano vim vi source bash sh python python3 unzip xdg-open mv cp tar grep sed awk zcat zgrep du find zip ffprobe pdfinfo identify".split())
NOT_NAMES = re.compile(r"^([+-]?\d+[A-Za-z%]?|\+|\\;|;|\{\})$")  # numbers and shell punctuation
VALUE_AFTER = {"-o", "--output", "-d", "-C", "--directory", "-e", "-F", "-t", "-k"}  # the next word is a value or something being written


GENERIC = {"file", "files", "filename", "folder", "directory", "name", "example", "myfile", "yourfile"}  # naming the kind is not naming the file


def said(name, request):
    """Did the user mention this name (or its stem)?"""
    req = request.lower()
    base = os.path.basename(name.rstrip("/")).lower()
    stem = base.split(".")[0]
    return bool(base) and (base in req or len(stem) > 2 and stem not in GENERIC and re.search(rf"\b{re.escape(stem)}\b", req) is not None)


def below(name, root=".", limit=4000):
    """Paths under the current folder (3 levels) whose last part is this name; another spelling of the case only in this folder itself."""
    want, found, seen = name.lower(), [], 0
    for top, dirs, files in os.walk(root):
        depth = os.path.relpath(top, root).count(os.sep) + (os.path.relpath(top, root) != ".")
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "venv", "__pycache__") and depth < 3]
        for entry in files + dirs:
            seen += 1
            if entry == name or (top == root and entry.lower() == want): found.append(os.path.relpath(os.path.join(top, entry), root))
        if seen > limit or len(found) > 5: break
    return sorted(found, key=lambda p: (p.count(os.sep), p))


def active_interface(route="/proc/net/route"):
    try: return next(l.split()[0] for l in open(route).read().splitlines()[1:] if l.split()[1] == "00000000")
    except (OSError, StopIteration, IndexError): return None


def exists(path): return os.path.lexists(os.path.expandvars(os.path.expanduser(path)))


def inputs(command):
    """(start, end, text, quote) of every argument that should name something that already exists."""
    segment, out, previous = [], [], ""
    def flush():
        args = [(m, t) for m, t in segment]
        while args and (args[0][1] in ("sudo", "doas") or re.match(r"^\w+=", args[0][1])): args.pop(0)
        if not args: return
        prog = os.path.basename(args[0][1])
        if prog not in READERS: return  # only programs known to take existing files: `ping google.com` and `mkdir a/b` are left alone
        if prog in ("python", "python3", "sh", "bash") and any(re.fullmatch(r"-[a-zA-Z]*[cm]", t) for _, t in args[1:]): return  # -c code, -m module: not files
        rest = [(m, t) for i, (m, t) in enumerate(args[1:], 1) if not t.startswith("-") and not NOT_NAMES.match(t) and not (prog != "tar" and args[i - 1][1] in VALUE_AFTER)]
        if prog == "find": rest = rest[:1] if rest and args[1][1] == rest[0][1] else []  # only the folder it searches
        if prog == "tar":
            if any(re.match(r"^-?[a-zA-Z]*c", t) for _, t in args[1:2]) or "--create" in [t for _, t in args]: rest = rest[1:] if rest else rest  # first name is the new archive
            rest = [(m, t) for m, t in rest if not re.match(r"^[a-zA-Z]{1,6}$", t)]
        if prog in ("grep", "sed", "awk", "chmod", "chown", "chgrp"): rest = rest[1:]  # first word is a pattern, script or mode
        if prog in ("cp", "mv", "ln") and len(rest) > 1: rest = rest[:-1]  # the destination may be new
        if prog == "zip": rest = rest[1:]  # the archive being made
        out.extend((m, t, prog) for m, t in rest)
    for m in WORD.finditer(command):
        t = m[0]
        if not t.strip(";|&()"): flush(); segment = []
        elif t.strip("<>") == "": previous = t
        elif previous.startswith(">"): previous = ""  # redirect target: being written
        else: previous = ""; segment.append((m, t))
    flush()
    return [(m.start(), m.end(), t.strip("'\"") if t[0] in "'\"" else re.sub(r"\\(.)", r"\1", t), t[0] if t[0] in "'\"" else "", prog) for m, t, prog in out]


def quote(path, mark):
    if mark == '"': return '"' + re.sub(r'([\\"$`])', r"\\\1", path) + '"'  # keep $, ` and \ in a real file name from expanding
    if mark == "'": return "'" + path.replace("'", "'\\''") + "'"
    return path if re.fullmatch(r"[\w@%+=:,./~-]+", path) else "'" + path.replace("'", "'\\''") + "'"


def ground(command, request):
    """-> (command, notes, others): others are further commands when a name matched several files."""
    notes, edits, others, gap, several = [], [], [], False, []
    last["slot"] = None
    m = SLOT.search(command)
    if m:  # the model said "I do not know this": the cursor goes there; any further slots stay visible as <kind> (and a literal <kind> cannot run by accident)
        last["slot"] = m[1]; command = command[:m.start()] + GAP + command[m.end():]; gap = True
        notes.append(f"which {m[1]}? type it at the cursor")
    for start, end, text, mark, prog in inputs(command):
        if not text or text in (".", "..", "-", "/", "~") or re.search(r"[*?\[\]{}$`]|://|^[\w.-]+@|^[\w.-]+:", text): continue
        if (FAKE.search(text) or FAKE.search(os.path.basename(text))) and not said(text, request) and not exists(text): edits.append((start, end, GAP)); gap = True; continue
        if IFACE.match(text) or exists(text) or not (FILE_LIKE.search(text) or prog in ("rm", "cat", "head", "tail", "less", "wc", "nano", "vim")): continue
        name = os.path.basename(text.rstrip("/"))
        hits = below(name) if name not in ("", ".", "..") and not text.startswith(("/", "~")) else []  # a full path means that file and no other
        if hits and prog in ("rm", "shred", "mv") and hits[0] != os.path.normpath(text):  # never aim a delete or a move at a file the words did not point to
            edits.append((start, end, GAP)); gap = True; notes.append(f"found {hits[0]}: type it if that is the one")
        elif hits:
            edits.append((start, end, quote(hits[0], mark)))
            notes.append(f"using {hits[0]}" + (" (there are others)" if len(hits) > 1 else ""))
            several += [(start, end, quote(h, mark)) for h in hits[1:3]]
        elif said(text, request) or text.startswith(SYSTEM): notes.append(f"{text} is not here")
        else: edits.append((start, end, GAP)); gap = True
    for m in WORD.finditer(command):
        dev = m[0]
        if IFACE.match(dev) and not os.path.exists(f"/sys/class/net/{dev}") and dev not in request:
            real = active_interface()
            if real: edits.append((m.start(), m.end(), real)); notes.append(f"using your network device {real} (not {dev})")
    for alt in several:  # the other files of that name, each with every other fix applied too
        other = command
        for start, end, new in sorted([e for e in edits if e[0] != alt[0]] + [alt], reverse=True): other = other[:start] + new + other[end:]
        others.append(other)
    for start, end, new in sorted(edits, reverse=True): command = command[:start] + new + command[end:]
    if gap:
        first = command.index(GAP)
        command = command[:first] + GAP + command[first + 1:].replace(GAP, "")
        if last["slot"] is None: notes.append("which one? type the name at the cursor")
    elif re.fullmatch(r"\s*(sudo\s+)?(rm|cat|head|tail|nano|mv|cp)(\s+-[\w-]*)*\s*(--)?\s*", command):
        command = command.rstrip() + " " + GAP; notes.append("which file? type its name at the cursor")
    return command, notes, others


# What the words name on THIS machine. The model cannot know your programs or folders; the disk can.
_FILLER = {"take", "me", "jump", "head", "visit", "browse", "the", "a", "to", "into", "in", "folder", "directory", "dir", "please", "go", "cd", "change", "switch", "enter", "navigate", "move", "me", "current", "set", "working"}
_LAUNCH = {"start", "run", "launch", "open", "use", "begin", "fire", "boot", "execute", "load"}
_RESUME = {"resume", "continue", "reopen", "restore"}
_NOISE = {"please", "up", "the", "my", "a", "cli", "code", "app", "session", "chat", "conversation", "can", "you", "i", "want", "to", "need", "now", "me", "let", "lets", "let's", "for"}
_AGENTS = {"claude": ("claude --continue", "claude --resume"), "codex": ("codex resume --last", "codex resume"), "gemini": None}  # (most recent, pick one); None: start only
_HERE = {"here", "in", "this", "folder", "directory", "dir", "current", "project", "repo"}  # "start codex in this folder" -> start codex


def _flat(text): return "".join(c for c in text.lower() if c.isalnum())


def local_hint(request):
    """A command made only from things that exist here, or None. 'go to open source' -> cd open-source (a folder here); 'start claude' -> claude (a program here)."""
    words = request.lower().replace("'", " ").split()
    if not words: return None
    low = request.lower(); first = words[0]
    if first in ("go", "cd", "change", "switch", "enter", "navigate", "move", "open", "take", "jump", "head", "visit", "browse") or " folder" in low or " directory" in low:
        w = words[1:] if first == "open" else words  # "open" only as the very first word: it can also be part of a name
        while w and w[0] in _FILLER: w = w[1:]    # the verb phrase in front: "change directory to ..."
        while w and w[-1] in _FILLER: w = w[:-1]  # and "... folder", "... please"
        targets = {_flat("".join(w))}
        if w and w[0] in ("my", "the", "our"): targets.add(_flat("".join(w[1:])))  # "my project" can be a folder called my_project or project
        targets.discard("")
        for root in (".", os.path.expanduser("~")) if targets else ():
            try: hits = [d for d in os.listdir(root) if not d.startswith(".") and os.path.isdir(os.path.join(root, d)) and _flat(d) in targets]
            except OSError: continue
            if len(hits) == 1: return "cd " + (shlex.quote(hits[0]) if root == "." else "~/" + shlex.quote(hits[0]))
    w = [x for x in words if x not in _NOISE]  # "please start up my claude code" -> start claude
    prog = next((x for x in w if x in _AGENTS and shutil.which(x)), None)
    if prog and (set(w) & _RESUME or w[0] in _LAUNCH):
        if set(w) & _RESUME or set(w) & {"last", "previous", "recent"}:
            if _AGENTS[prog] is None: return None
            pick = bool(set(w) & {"pick", "choose", "select", "list", "which", "show", "old", "older", "past", "history"})
            return _AGENTS[prog][pick]
        if len([x for x in w if x not in _HERE]) == 2: return prog
    if first in _LAUNCH and len(words) == 2 and words[1].isalnum() and len(words[1]) > 2 and shutil.which(words[1]): return words[1]
    return None
