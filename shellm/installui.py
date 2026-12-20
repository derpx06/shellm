"""The installer's progress block, drawn in place under the cursor (not the whole screen). Standard library only: it runs
before shellm is installed.   SHELLM_STEPS="A|B|C" python3 installui.py INDEX -- command ...
Runs the command, shows the step list with a turning gradient ring and a gradient bar that shimmers, exits with the command's status.
Each step is one call; the block is redrawn over the one the step before left. Not a terminal: just runs the command."""
import os, shutil, subprocess, sys, time

STEPS = os.environ.get("SHELLM_STEPS", "").split("|")
I = int(sys.argv[1]); CMD = sys.argv[sys.argv.index("--") + 1:]
_loc = (os.environ.get("LC_ALL") or os.environ.get("LC_CTYPE") or os.environ.get("LANG") or "").lower()
UTF8 = _loc not in ("c", "posix") and os.environ.get("LANG", "").lower() not in ("c", "posix") and not any(w in _loc for w in ("ascii", "ansi_x3", "8859"))  # "en_IN" has no charset named, and is UTF-8 on every current system
BASE = (63, 69, 105, 141, 177, 213)                      # indigo to pink
PAL = BASE + BASE[-2:0:-1]                                # and back, so a moving gradient has no seam
RING, TICK, DOT, BAR, TRACK = ("◜◠◝◞◡◟", "✓", "○", "━", "─") if UTF8 else ("|/-\\", "v", "o", "=", "-")
paint = lambda code, t: f"\x1b[{code}m{t}\x1b[0m"
grad = lambda c, t: f"\x1b[1;38;5;{c}m{t}\x1b[0m"
H = len(STEPS) + 6


def logo(t):
    """'shellm': a gradient that drifts through the letters and a bright glint that sweeps across now and then."""
    out = ""
    for j, ch in enumerate("shellm"):
        c = PAL[(j * 2 + int(t * 5)) % len(PAL)]; d = abs(j - ((t * 7) % 16 - 5))  # the glint starts left of the word and leaves right of it
        out += grad(231 if d < 0.8 else 189 if d < 1.7 else c, ch)
    return out                                        # title, blank, steps, blank, card (3 lines)


def block(state, t):
    """state: run / ok / fail. Returns the lines of the block."""
    cols = shutil.get_terminal_size((80, 24)).columns; w = max(20, min(cols - 16, 56))
    done = I + (1 if state == "ok" else 0)
    within = 0 if state != "run" else 1 - 1 / (1 + t / 6)  # the running step fills slowly, never quite
    frac = min(1.0, (I + within) / len(STEPS)) if state == "run" else done / len(STEPS)
    lines = ["  " + logo(t) + paint("2", "  talk to your terminal"), ""]
    for n, name in enumerate(STEPS):
        if n < I or (n == I and state == "ok"): lines.append(f"  {paint('1;32', TICK)}  {name}")
        elif n == I and state == "fail": lines.append(f"  {paint('1;31', 'x')}  {name}")
        elif n == I:
            k = int(t * 10); lines.append(f"  {grad(PAL[(k // 2) % len(PAL)], RING[k % len(RING)])}  {name}")
        else: lines.append(f"  {paint('2', DOT)}  {paint('2', name)}")
    full = int(w * frac); shift = int(t * 6)
    bar = "".join(grad(PAL[(p * len(BASE) // w + shift) % len(PAL)], BAR) for p in range(full)) + paint("2", TRACK * (w - full))
    inner = f"{bar} {int(frac * 100):3d}%  {paint('2', f'step {min(I + 1, len(STEPS))} of {len(STEPS)}')}"
    tl, tr, bl, br, hz, vt = "╭╮╰╯─│" if UTF8 else "++++-|"
    lines += ["", "  " + paint("2", tl + hz * (w + 20) + tr), "  " + paint("2", vt) + " " + inner + " " + paint("2", vt),
              "  " + paint("2", bl + hz * (w + 20) + br)]
    return lines


def draw(state, t, first):
    out = ("" if first and I == 0 else f"\x1b[{H}A") + "\r" + "".join(l + "\x1b[K\n" for l in block(state, t))
    sys.stdout.write(out); sys.stdout.flush()


def main():
    if not (sys.stdout.isatty() and os.environ.get("TERM", "dumb") != "dumb" and not os.environ.get("NO_COLOR")):
        return subprocess.call(CMD)
    p = subprocess.Popen(CMD, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    t0, first, text = time.time(), True, b""
    sys.stdout.write("\x1b[?25l")
    try:
        while True:
            draw("run", time.time() - t0, first); first = False
            try: text, _ = p.communicate(timeout=0.1); break
            except subprocess.TimeoutExpired: pass
    except KeyboardInterrupt:
        p.kill(); sys.stdout.write("\x1b[?25h\n"); return 130
    finally: sys.stdout.write("\x1b[?25h")
    ok = p.returncode == 0
    draw("ok" if ok else "fail", time.time() - t0, False)
    if not ok: sys.stdout.write("\n".join("    " + l for l in text.decode(errors="replace").strip().splitlines()[-15:]) + "\n")
    sys.stdout.flush(); return p.returncode


if __name__ == "__main__": sys.exit(main())
