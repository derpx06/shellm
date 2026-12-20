"""Drive real interactive shells in a pseudo-terminal: python shellm/test_shells.py [bash zsh fish]
It presses Enter on model-written commands, so it only runs inside a container (scripts/test_install.sh). Needs the model files. The fake terminal answers the status query the way real terminals do."""
import os, pty, re, select, shutil, signal, subprocess, sys, tempfile, time
SLOW = float(__import__("os").environ.get("SHELLM_TEST_SLOW", "1"))  # >1 under emulation

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROG = shutil.which("shellm") if os.environ.get("SHELLM_INSTALLED") else os.path.join(ROOT, "bin", "shellm")
ALT_E, ENTER, DOWN, CTRL_C, CTRL_U = b"\x1be", b"\r", b"\x1b[B", b"\x03", b"\x15"


class Shell:
    def __init__(self, kind):
        self.home = tempfile.mkdtemp(); self.buf = b""
        env = {**os.environ, "HOME": self.home, "ZDOTDIR": self.home, "TERM": "xterm", "XDG_DATA_HOME": os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "PATH": os.path.dirname(PROG) + os.pathsep + os.environ["PATH"], "XDG_CONFIG_HOME": self.home + "/.config"}
        hook = f'eval "$({PROG} --init {kind})"'
        if kind == "bash":
            open(self.home + "/rc", "w").write(f"PS1='READY> '\nHISTFILE=\n{hook}\n"); argv = ["bash", "--rcfile", self.home + "/rc", "-i"]
        elif kind == "zsh":
            open(self.home + "/.zshrc", "w").write(f"PROMPT='READY> '\nbindkey -e\n{hook}\n"); argv = ["zsh", "-d", "-i"]
        else:
            os.makedirs(self.home + "/.config/fish"); open(self.home + "/.config/fish/config.fish", "w").write(f"function fish_prompt; echo -n 'READY> '; end\nfunction fish_greeting; end\n{PROG} --init fish | source\n"); argv = ["fish", "-i"]
        self.pid, self.fd = pty.fork()
        if self.pid == 0: os.chdir(self.home); os.execvpe(argv[0], argv, env)
        self.wait("READY> ")

    def read(self, seconds):
        end = time.time() + seconds * SLOW
        while time.time() < end:
            if select.select([self.fd], [], [], 0.05)[0]:
                try: data = os.read(self.fd, 4096)
                except OSError: return
                self.buf += data
                for query, reply in ((b"\x1b[5n", b"\x1b[0n"), (b"\x1b[c", b"\x1b[?62c"), (b"\x1b[0c", b"\x1b[?62c"), (b"\x1b[6n", b"\x1b[1;1R")):
                    for _ in range(data.count(query)): os.write(self.fd, reply)

    def text(self): return re.sub(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?<>=]*[a-zA-Z]|\x1b[=>()][0-9A-Za-z]?|\r", "", self.buf.decode(errors="replace"))

    def wait(self, pattern, seconds=30):
        end = time.time() + seconds * SLOW
        while time.time() < end:
            if re.search(pattern, self.text()): return
            self.read(0.1)
        raise AssertionError(f"waited for {pattern!r}, screen: {self.text()[-600:]!r}")

    def send(self, data, pause=0.4):
        self.read(0.1); os.write(self.fd, data); self.read(pause)

    def clear(self): self.read(0.2); self.buf = b""

    def run_line(self):
        """Press Enter and return what the command printed."""
        self.clear(); self.send(ENTER); self.wait("READY> "); return self.text()

    def close(self):
        os.kill(self.pid, signal.SIGKILL); os.waitpid(self.pid, 0); shutil.rmtree(self.home, ignore_errors=True)


def check(kind):
    s = Shell(kind)
    try:
        s.clear(); s.send(b"shellm where am i" + ENTER); s.wait(r"READY> pwd")
        assert s.home in s.run_line(), "typed form: Enter did not run the prefilled command"
        s.clear(); s.send(b"where am i"); s.send(ALT_E, 0.2); s.wait(r"pwd")
        assert s.home in s.run_line(), "Alt-E: command not on the line"
        s.clear(); s.send(b"where am i"); s.send(ALT_E, 3); s.send(ALT_E, 0.2); s.wait("back to your words")
        s.send(DOWN); s.send(DOWN); s.send(DOWN); s.send(DOWN); s.send(CTRL_C, 1)  # leave the picker: the line must survive
        assert s.home in s.run_line(), "leaving the picker lost the command"
        s.send(b"touch a.xyz b.xyz" + ENTER, 1); s.clear()
        if kind == "zsh":  # only zsh can stop * expanding for one command; bash and fish: documented in --help
            s.send(b"shellm delete *.xyz files?" + ENTER, 4)
            assert "no matches" not in s.text() and "a.xyz b.xyz" not in s.text(), "unquoted ? * were expanded"
        else: s.send(b"shellm 'delete *.xyz files?'" + ENTER, 4)
        s.send(CTRL_C); s.send(CTRL_U)
        s.clear(); s.send(b"ls" + ENTER, 1)
        assert "a.xyz" in s.text(), "a suggestion was executed without Enter"
        # nothing is named: the command arrives with a gap and the cursor in it, so typing the name completes it
        s.send(b"touch zzgone.txt" + ENTER, 1); s.clear()
        s.send(b"shellm delete a file" + ENTER, 4); s.wait("which")
        s.send(b"\x1b", 1); s.send(b"zzgone.txt", 1); s.run_line(); s.clear(); s.send(b"ls" + ENTER, 1)
        assert "zzgone.txt" not in s.text().split("ls", 1)[-1], "typing the name into the gap did not complete the command"
        s.clear(); s.send(b"shellm --version" + ENTER, 2); s.wait(r"0\.\d+\.\d+"); s.send(CTRL_C)
        for bare in (b"shellm", b"shellm -h", b"shellm --status"):  # tool output must never land on the prompt
            s.clear(); s.send(bare + ENTER, 3); s.clear(); s.send(ENTER, 1)
            assert "not found" not in s.text() and "Unknown command" not in s.text() and "what you want" not in s.text(), f"{bare}: output was put on the command line"
        s.clear(); s.send(b"set -o | grep noglob" + ENTER if kind == "bash" else b"true" + ENTER, 1)
        assert kind != "bash" or re.search(r"noglob\s+off", s.text()), "globbing was left switched off"
        s.send(CTRL_C); s.send(CTRL_U); s.clear()
        s.send(b"shellm" + ENTER, 1); s.wait("describe it"); s.send(b"where am i" + ENTER, 1); s.wait("put on prompt"); s.send(ENTER, 2)
        assert s.home in s.run_line(), "panel: the chosen command was not put on the prompt"
        s.clear(); s.send(b"shellm" + ENTER, 1); s.send(b"\x1b", 1); s.clear(); s.send(ENTER, 1)
        assert "READY> " in s.text() and "not found" not in s.text(), "panel: Esc left something on the line"
        s.clear(); s.send(b"shellm --explain 'rm -rf x'" + ENTER, 3); s.wait("can destroy")
        print(f"{kind}: ok")
    finally: s.close()


def drive(keys, until, seconds=120):
    """Run shellm --setup in a pty; send each key once its cue appears. Returns everything it drew."""
    pid, fd = pty.fork()
    if pid == 0: os.execvpe(PROG, [PROG, "--setup"], {**os.environ, "SHELL": "/bin/bash", "TERM": "xterm"})
    import fcntl, struct, termios
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))  # a normal terminal size (a bare pty says 0x0)
    buf, sent, end = b"", set(), time.time() + seconds * SLOW
    while time.time() < end and until not in buf:
        if select.select([fd], [], [], 0.2)[0]:
            try: buf += os.read(fd, 4096)
            except OSError: break
        for cue, key in keys:
            if cue in buf and cue not in sent: sent.add(cue); time.sleep(0.5); os.write(fd, key)
    time.sleep(0.5)
    while select.select([fd], [], [], 0.5)[0]:  # whatever is left, without ever blocking
        try: buf += os.read(fd, 65536)
        except OSError: break
    os.kill(pid, signal.SIGKILL); os.waitpid(pid, 0)
    return buf


def check_setup():
    """The one-screen setup all the way through, then Ctrl-C at its question: the terminal must come back both times."""
    buf = drive([(b"Add them?", b"y"), ("\u276f".encode(), b"where am i\r"), (b"$ pwd", b"\r"), (b"enter  finish", b"\r")], b"\x1b[?25h\x1b[0m")
    assert b"shellm is ready." in buf and b"$ pwd" in buf and b"\x1b[?25h\x1b[0m" in buf, f"setup did not finish: {buf[-400:]!r}"
    buf = drive([(b"Add them?", b"\x03")], b"stopped")
    assert b"stopped" in buf and b"\x1b[?25h\x1b[0m" in buf and b"Traceback" not in buf, f"Ctrl-C: {buf[-300:]!r}"
    print("setup: ok")


if __name__ == "__main__":
    if not os.path.exists("/.dockerenv") and not os.path.exists("/run/.containerenv"): sys.exit("refusing to run outside a container")
    kinds = sys.argv[1:] or [k for k in ("bash", "zsh", "fish") if shutil.which(k)]
    failed = 0
    for k in kinds:
        try: check(k)
        except AssertionError as e: failed += 1; print(f"{k}: FAIL {e}")
    try: check_setup()
    except AssertionError as e: failed += 1; print(f"setup: FAIL {e}")
    sys.exit(failed)
