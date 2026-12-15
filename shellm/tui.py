"""Bare `shellm`: type the words (quotes, pipes and * need no escaping), see the answers with what they do, put one on the prompt.
Drawn on /dev/tty so the shell hook can capture the chosen command. Keeps nothing."""
import codecs, os, termios
from . import picker
from .core import detect_distro


def edit(fd, text=""):
    """A one-line editor. Returns the line, or None when the user leaves."""
    cur, utf8 = len(text), codecs.getincrementaldecoder("utf-8")("replace")
    draw = lambda s: os.write(fd, ("\r\x1b[K " + picker.paint("32;1", ">") + " " + s).encode())
    old = picker.raw(fd)
    try:
        while True:
            room = picker.width_of(fd) - 4
            start = max(0, cur - room + 1)
            shown = text[start:start + room]
            hint = "" if text else picker.paint("2", "describe it, e.g. biggest files here"[:room])
            draw((shown or hint) + "\r" + f"\x1b[{3 + cur - start}C")
            k = picker.read_key(fd)
            if k in (b"\x1b", b"\x03", b""): return None
            if k == b"\x04" and not text: return None
            if k in (b"\x1b[D", b"\x1bOD"): cur = max(0, cur - 1)
            elif k in (b"\x1b[C", b"\x1bOC"): cur = min(len(text), cur + 1)
            elif k in (b"\x01", b"\x1b[H", b"\x1bOH"): cur = 0
            elif k in (b"\x05", b"\x1b[F", b"\x1bOF"): cur = len(text)
            elif k == b"\x1b[3~": text = text[:cur] + text[cur + 1:]
            elif k.startswith(b"\x1b"): continue
            else:
                for ch in utf8.decode(k):  # may be a paste: several characters, maybe with the Enter
                    if ch in "\r\n": draw(picker.fit(text, room)); return text.strip()  # a paste returns before the next redraw
                    if ch in "\x7f\x08": text, cur = text[:max(0, cur - 1)] + text[cur:], max(0, cur - 1)
                    elif ch == "\x15": text, cur = text[cur:], 0
                    elif ch == "\x17": head = text[:cur].rstrip(); head = head[:head.rfind(" ") + 1]; text, cur = head + text[cur:], len(head)
                    elif ch.isprintable(): text, cur = text[:cur] + ch + text[cur:], cur + 1
    finally:
        os.write(fd, b"\r\n"); termios.tcsetattr(fd, termios.TCSADRAIN, old)


def run():
    """Returns (words, command) or None."""
    from .cli import alternatives, answer, plain, summary, waiting, warnings, TAGS
    from .ground import ground
    from .safety import level
    fd = os.open("/dev/tty", os.O_RDWR)
    say = lambda s: os.write(fd, (s + "\r\n").encode())
    try:
        from .engine import mode
        note = {"lean": ", low memory: smaller model", "tiny": ", very low memory: one answer each"}.get(mode(), "")
        say(picker.paint("1", " shellm") + picker.paint("2", f"  {detect_distro()}{note}, offline. Nothing is run. Enter asks, Esc leaves."))
        words = ""
        while True:
            words = edit(fd, words)
            if not words: return None
            r = waiting(lambda: answer(words), True)
            if not r["command"]: say("   no command came out; try other words"); continue
            first = ground(r["command"], words)[0]
            options = alternatives(words, r, first, True)
            items = [(c, TAGS.get(level(plain(c))[0], "")) for c in options]
            about = lambda c: warnings(plain(c), (), words) + [summary(plain(c))]
            got = picker.pick(items, details=about, editable=True)
            os.write(fd, b"\x1b[1A\r\x1b[J")  # take the words line away before drawing it again
            if got is None: return None
            if got is not picker.EDIT: return words, got
    except KeyboardInterrupt: return None
    finally: os.close(fd)
