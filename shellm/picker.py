"""A few lines under the prompt: arrows (or j/k) choose, Enter takes, Esc / q / Ctrl-C leaves."""
import os, re, select, termios

EDIT = object()  # returned for "e": change the words
COLOR = "NO_COLOR" not in os.environ


def fit(text, width):
    """Cut the middle, never the end: a trailing -delete or | sh must stay visible."""
    if len(text) <= width: return text
    head = (width - 3) // 2
    return text[:head] + "..." + text[-(width - 3 - head):]


def raw(fd):
    """Terminal settings without line buffering, echo or signals (Ctrl-C arrives as a byte, so the shell keeps its line)."""
    old = termios.tcgetattr(fd); new = termios.tcgetattr(fd)
    new[3] &= ~(termios.ICANON | termios.ECHO | termios.ISIG)
    termios.tcsetattr(fd, termios.TCSADRAIN, new)
    return old


def clean(text): return "".join(c if c.isprintable() else " " for c in text.replace("\x1f", "____"))  # never emit the model's escape codes


def paint(code, text): return f"\x1b[{code}m{text}\x1b[0m" if COLOR else text


def width_of(fd):
    try: return max(20, (os.get_terminal_size(fd).columns or 80) - 1)  # stdout is captured by the hook: ask the terminal (0 = it does not say)
    except OSError: return 79


def read_key(fd):
    k = os.read(fd, 256)
    while k in (b"\x1b", b"\x1b[", b"\x1bO") and select.select([fd], [], [], 0.05)[0]: k += os.read(fd, 32)  # an arrow split over a slow link
    return k


def detail_line(line, width):
    """A warning keeps its colour; it is cut to one screen row so the redraw stays correct."""
    code = re.match(r"\x1b\[([0-9;]*)m", line)
    text = clean(re.sub(r"\x1b\[[0-9;]*m", "", line))[:width - 3]
    return "   " + paint(code.group(1) if code else "2", text)


def pick(items, details=None, editable=False):
    """items: [(value, note)]. details(value) -> lines shown under the list for the highlighted one. Returns the value, EDIT or None."""
    fd = os.open("/dev/tty", os.O_RDWR); old = raw(fd); i = 0
    out = lambda s: os.write(fd, s.encode())
    try:
        termios.tcflush(fd, termios.TCIFLUSH)  # an Enter typed while waiting must not choose for you
        out("\n"); queued = []  # keys that arrived together (arrow then Enter over a slow link)
        while True:
            width = width_of(fd); lines = []
            for j, (value, note) in enumerate(items):
                value = fit(clean(value), width - 4)
                note = clean(note)
                mark = paint("31;1", "!") if note.startswith("DESTRUCTIVE") else paint("33", "!") if note.startswith("CAREFUL") else paint("2", "~") if note.startswith("changes things") else " "
                note = "" if note in ("DESTRUCTIVE.", "CAREFUL.", "changes things.") else note[:max(0, width - len(value) - 7)]  # the mark already says it
                lines.append(f" {paint('32;1', '>') if i == j else ' '} {mark} {paint('1' if i == j else '0', value)}" + (f"  {paint('2', note)}" if note else ""))
            if details: lines += [detail_line(d, width) for d in details(items[i][0])[:5]]
            lines.append(paint("2", clean(" up/down choose   enter put on prompt   " + ("e change words   " if editable else "") + "esc leave")[:width]))
            out("\r\x1b[J" + "\r\n".join(lines))
            if not queued: k = read_key(fd); queued = re.findall(rb"\x1b[\[O][0-9;]*[@-~]|.", k, re.S) or [k]
            k = queued.pop(0)
            out(f"\x1b[{len(lines) - 1}A" if len(lines) > 1 else "")
            if k in (b"\x1b[A", b"\x1bOA", b"k"): i = (i - 1) % len(items)
            elif k in (b"\x1b[B", b"\x1bOB", b"j", b"\t"): i = (i + 1) % len(items)
            elif k in (b"\r", b"\n"): return items[i][0]
            elif k == b"e" and editable: return EDIT
            elif k in (b"\x1b", b"q", b"\x03", b"\x04", b""): return None
    finally:
        out("\r\x1b[J\x1b[1A"); termios.tcsetattr(fd, termios.TCSADRAIN, old); os.close(fd)
