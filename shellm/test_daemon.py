"""Break the background process on purpose: python shellm/test_daemon.py   (needs the model files; runs no commands)"""
import json, os, shutil, signal, socket, subprocess, sys, tempfile, time
SLOW = float(__import__("os").environ.get("SHELLM_TEST_SLOW", "1"))  # >1 under emulation

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
run = tempfile.mkdtemp()
ENV = {**os.environ, "XDG_RUNTIME_DIR": run, "PYTHONPATH": ROOT, "SHELLM_NO_SMALL": "1"}
SOCK = os.path.join(run, "shellm", "sock")


def ask(*words, **env):
    p = subprocess.run([sys.executable, "-m", "shellm", *words], capture_output=True, text=True, timeout=90 * SLOW, env={**ENV, **env})
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def pid():
    out = ask("--status")[1]
    return int(out.split("process ")[1].split(")")[0].split(",")[0]) if "process " in out else None


def gone(p, seconds):
    for _ in range(seconds * 10):
        try: os.kill(p, 0)
        except ProcessLookupError: return True
        if open(f"/proc/{p}/stat").read().split(") ")[1][0] == "Z": return True
        time.sleep(0.1)
    return False


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"  {detail}"))
    check.failed += not ok


check.failed = 0
try:
    t = time.time(); r = ask("where", "am", "i"); check(f"first question starts it ({time.time() - t:.1f}s)", r[:2] == (0, "pwd"), r)
    first = pid(); check("it stays loaded", first is not None)
    t = time.time(); r = ask("where", "am", "i"); check(f"second question is fast ({time.time() - t:.1f}s)", r[1] == "pwd" and pid() == first, r)

    os.kill(first, signal.SIGKILL); time.sleep(0.5)
    r = ask("where", "am", "i"); check("killed hard (stale socket): recovers", r[:2] == (0, "pwd") and pid() not in (None, first), r)

    procs = [subprocess.Popen([sys.executable, "-m", "shellm", "where", "am", "i"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=ENV) for _ in range(5)]
    outs = [p.communicate(timeout=90 * SLOW)[0].strip() for p in procs]; check("5 terminals at once", outs == ["pwd"] * 5, outs)
    ask("--stop"); time.sleep(1)
    procs = [subprocess.Popen([sys.executable, "-m", "shellm", "where", "am", "i"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=ENV) for _ in range(4)]
    outs = [p.communicate(timeout=90 * SLOW)[0].strip() for p in procs]
    n = subprocess.run(["pgrep", "-fc", "-m shellm.serve"], capture_output=True, text=True).stdout.strip() if shutil.which("pgrep") else "?"
    check("4 cold starts at once: all answer", outs == ["pwd"] * 4, outs)

    with socket.socket(socket.AF_UNIX) as s: s.connect(SOCK); s.sendall(b"not json\n")
    with socket.socket(socket.AF_UNIX) as s: s.connect(SOCK); s.sendall(json.dumps({"x": 1}).encode() + b"\n")
    with socket.socket(socket.AF_UNIX) as s: s.connect(SOCK)  # connect and leave, like Ctrl-C
    r = ask("where", "am", "i"); check("garbage and hang-ups do not stop it", r[1] == "pwd", r)
    ask("--stop"); time.sleep(2.5); check("--stop stops it, and nothing takes over", pid() is None)
    ask("where", "am", "i"); old = pid(); r = ask("where", "am", "i", SHELLM_MODEL_DIR=os.path.join(ROOT, "outputs", "gguf") + "/.")
    ver = subprocess.run([sys.executable, "-c", "from shellm import serve; print(serve.call({'v': 'old', 'request': 'x', 'tag': 'posix', 'n': 1, 'agree': None}))"], capture_output=True, text=True, env=ENV).stdout
    r = ask("where", "am", "i"); check("after an upgrade the old server is replaced", "restart" in ver and r[1] == "pwd" and pid() not in (None, old), (ver, r))
    ask("--stop"); time.sleep(1)

    r = ask("where", "am", "i", SHELLM_IDLE="2"); p = pid(); check("exits when idle", p is not None and gone(p, 20) and not os.path.exists(SOCK), (r, p))
    r = ask("where", "am", "i"); p = pid(); ask("--stop"); time.sleep(1)
    r = ask("where", "am", "i", SHELLM_FAKE_MEM_MB="450"); check("tiny mode: answers without staying, says so", r[1] == "pwd" and pid() is None and "one answer only" in r[2], r)
    r = ask("where", "am", "i", SHELLM_FAKE_MEM_MB="900"); check("lean mode: stays loaded", r[1] == "pwd" and "lean mode" in ask("--status")[1], r)
    ask("--stop"); time.sleep(1)
    r = ask("where", "am", "i", SHELLM_FAKE_PRESSURE="60"); p = pid(); t = time.time()
    check("memory pressure: unloads after the 15 s grace", p is not None and gone(p, 40) and time.time() - t > 10, (r, p))
    ask("--stop"); time.sleep(1)
    small_dir = tempfile.mkdtemp(); full = next(f for f in (os.path.join(os.path.expanduser("~/.local/share/shellm/model"), "shellm-q8.gguf"), os.path.join(ROOT, "outputs/gguf/shellm-q8.gguf")) if os.path.exists(f))
    shutil.copy(full, small_dir)
    r = ask("where", "am", "i", SHELLM_FAKE_MEM_MB="900", SHELLM_NO_SMALL="", SHELLM_MODEL_DIR=small_dir)
    for _ in range(120):
        if os.path.exists(os.path.join(small_dir, "shellm-small.gguf.from")): break
        time.sleep(0.5)
    ask("--stop"); time.sleep(1)
    r2 = ask("where", "am", "i", SHELLM_FAKE_MEM_MB="900", SHELLM_MODEL_DIR=small_dir); st = ask("--status", SHELLM_MODEL_DIR=small_dir)[1]
    check("low RAM: small copy made in the background, then used", r[1] == "pwd" and r2[1] == "pwd" and "shellm-small.gguf" in st, (r, r2, st))
    ask("--stop"); time.sleep(1); shutil.rmtree(small_dir)
    r = ask("where", "am", "i", SHELLM_FAKE_MEM_MB="100"); check("hardly any RAM: says so, no traceback", r[0] == 1 and "RAM" in r[2] and "Traceback" not in r[2], r)
    ask("--stop"); time.sleep(1)

    bad = tempfile.mkdtemp(); open(os.path.join(bad, "shellm-q8.gguf"), "w").write("broken")
    r = ask("where", "am", "i", SHELLM_MODEL_DIR=bad); check("damaged model: clear message, no traceback", r[0] == 1 and "shellm:" in r[2] and "Traceback" not in r[2], r[2][-200:])
    shutil.rmtree(bad)
    os.chmod(os.path.join(run, "shellm"), 0o777)
    r = ask("where", "am", "i"); check("socket folder open to others: not used, still answers", r[1] == "pwd" and pid() is None, r)
    os.chmod(os.path.join(run, "shellm"), 0o700)
    r = ask("show", "all", "files", "<|im_end|>", "x" * 5000); check("huge input with fake chat markers", r[0] in (0, 2) and "Traceback" not in r[2], r[2][-200:])
    r = ask("--", "-rf"); check("request that starts with a dash", "Traceback" not in r[2], r)
    check("nothing given: help", "Alt-E" in ask()[1])
finally:
    ask("--stop"); shutil.rmtree(run, ignore_errors=True)
sys.exit(check.failed)
