"""Explain the flags of a command: curated flag cards first (data/flagcards.json), then the line from the local --help/man text."""
import json, os, re
from .core import programs, help_text

_CARDS = None


def cards():
    global _CARDS
    if _CARDS is None:
        try: _CARDS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "flagcards.json")))
        except OSError: _CARDS = {}
    return _CARDS


def from_help(prog, flag):
    lines = help_text(prog).splitlines()
    for i, line in enumerate(lines):
        if re.match(rf"^\s*(-\w,?\s+)?{re.escape(flag)}(\W|$)", line):
            t = re.sub(r"\s+", " ", line.strip())
            if t.strip(" ,-=<>[]abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_").lower() in ("", flag.lstrip("-").lower()) or len(t) <= len(flag) + 3:  # description is on the next line (man pages)
                t += " " + next((l.strip() for l in lines[i + 1:i + 4] if l.strip()), "")
            return re.sub(r"\s+", " ", t)[:110]
    return ""


def explain(cmd):
    """-> list of (program, flag, meaning). A single-dash token is one flag if known (find -type), else split (tar -xzf -> -x -z -f)."""
    out, seen = [], set()
    for prog, argv in programs(cmd):
        card = cards().get(prog, {})
        look = lambda f: card.get(f) or from_help(prog, f)
        for t in argv[1:]:
            if not t.startswith("-") or t in ("-", "--"): continue
            name = t.split("=", 1)[0]
            parts = [name]
            if not name.startswith("--") and len(name) > 2 and name[1:].isalpha() and not look(name): parts = [f"-{c}" for c in name[1:]]
            for f in parts:
                if (prog, f) not in seen: seen.add((prog, f)); out.append((prog, f, look(f)))
    return out
