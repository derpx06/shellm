"""Background model process: starts on the first question; exits after 10 idle minutes (2 when RAM is short),
or early when the system needs the memory. The client loads the model itself whenever this is not usable."""
import fcntl, json, os, socket, subprocess, sys, time
from . import __version__, engine

GRACE_S, PRESSURE = 15, 10.0  # PRESSURE: % of time tasks waited for memory (last 10 s) that makes it unload


def idle_s(how): return int(os.environ.get("SHELLM_IDLE") or (600 if how == "full" else 120))


def run_dir():
    """A folder only this user can touch (never a shared place like /tmp: another user could pose as the server)."""
    base = os.environ.get("XDG_RUNTIME_DIR")
    d = os.path.join(base, "shellm") if base else os.path.join(os.path.expanduser("~/.cache"), "shellm", "run")
    os.makedirs(d, mode=0o700, exist_ok=True)
    st = os.lstat(d)
    if os.path.islink(d) or st.st_uid != os.getuid() or st.st_mode & 0o077: raise OSError(f"{d} is not private to you")
    return d


def sock_path(): return os.path.join(run_dir(), "sock")


def version():
    """Changes when the code or any model file changes, so an old server is replaced."""
    return __version__ + "".join(f":{os.path.getsize(p)}-{int(os.path.getmtime(p))}" for p in engine.models())


def should_leave(idle, how):
    """Idle too long, or the system is short of memory (then shellm gives its memory back first)."""
    return idle > idle_s(how) or (idle > GRACE_S and (engine.mode() in ("tiny", "none") or engine.pressure() > PRESSURE))


def start_small():
    """Low RAM and no small copy yet: make one in the background, at the lowest priority, one at a time."""
    found = engine.models()
    if not found or engine.small_for(found[0]) or not os.access(os.path.dirname(found[0]), os.W_OK): return
    try:
        lock = open(os.path.join(run_dir(), "small.lock"), "w"); fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: return  # already being made
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(x for x in (root, os.environ.get("PYTHONPATH")) if x)}
    with open(os.path.join(run_dir(), "small.log"), "w") as log:
        subprocess.Popen([sys.executable, "-m", "shellm.engine", "--make-small"], stdin=subprocess.DEVNULL, stdout=log, stderr=log, cwd="/", env=env, start_new_session=True, pass_fds=(lock.fileno(),))


def call(msg, timeout=30):
    """Reply of a running server, or None."""
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(timeout); s.connect(sock_path()); s.sendall(json.dumps(msg).encode() + b"\n")
            return json.loads(s.makefile().readline())
    except (OSError, ValueError): return None


def spawn():
    """Start the server fully detached: it must not keep the shell's $(...) pipe open."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(x for x in (root, os.environ.get("PYTHONPATH")) if x)}
    with open(os.path.join(run_dir(), "serve.log"), "w") as log:
        return subprocess.Popen([sys.executable, "-m", "shellm.serve"], stdin=subprocess.DEVNULL, stdout=log, stderr=log, cwd="/", env=env, start_new_session=True)


last_mode = None  # the memory mode of the last question, for the CLI's note


def candidates(request, tag, n, agree):
    """From the server (started if there is room for it), else from a model loaded here (one answer when RAM is short)."""
    global last_mode
    how = last_mode = engine.mode()
    if how == "lean" and not os.environ.get("SHELLM_NO_SMALL"): start_small()
    msg = {"v": version(), "request": request, "tag": tag, "n": n, "agree": agree}
    try:
        reply = call(msg)
        if (reply is None or reply.get("restart")) and how in ("full", "lean") and not os.environ.get("SHELLM_NO_SERVER"):
            server = spawn()
            end = time.time() + 40  # the new server may spend a while loading the model; never wait longer than this in total
            while time.time() < end:
                time.sleep(0.05)
                reply = call(msg)
                if reply and not reply.get("restart"): break
                if server.poll() not in (None, 0): break  # it crashed (bad model file): do not wait for it
        if reply and "out" in reply: return reply["out"]
    except OSError: pass
    m = engine.Model()
    return m.generate(request, tag, n=n if m.mode != "tiny" else 1, agree=agree)


def serve():
    d = run_dir()
    lock = open(os.path.join(d, "lock"), "w")
    path = os.path.join(d, "sock")
    for _ in range(100):
        try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB); break
        except OSError:
            if os.path.exists(path): return  # a live server: this copy is not needed
            time.sleep(0.05)  # the owner is starting, or an old one is still exiting (it removes the socket first)
    else: return
    if os.path.exists(path): os.remove(path)  # stale: we hold the lock
    mine = version()
    with socket.socket(socket.AF_UNIX) as srv:
        srv.bind(path); os.chmod(path, 0o600); srv.listen(8)
        try:
            model = engine.Model()  # clients that connect meanwhile wait in the queue
            last = time.time(); srv.settimeout(5)
            while True:
                try: conn, _ = srv.accept()
                except socket.timeout:
                    idle = time.time() - last
                    if should_leave(idle, model.mode): break
                    continue
                with conn:
                    try:
                        conn.settimeout(10); q = json.loads(conn.makefile().readline())
                        if q.get("stop"): os.remove(path); conn.sendall(b'{"ok": 1}\n'); break
                        if q.get("status"): conn.sendall(json.dumps({"model": os.path.basename(model.path), "pid": os.getpid(), "mode": model.mode}).encode() + b"\n"); continue
                        if q["v"] != mine: os.remove(path); conn.sendall(b'{"restart": 1}\n'); break
                        conn.sendall(json.dumps({"out": model.generate(q["request"], q["tag"], n=q["n"], agree=q["agree"])}).encode() + b"\n")  # stateless: nothing is kept between requests
                    except Exception as e: print("request failed:", repr(e), file=sys.stderr, flush=True)  # e.g. client pressed Ctrl-C
                    last = time.time()
        finally:
            if os.path.exists(path): os.remove(path)


if __name__ == "__main__": serve()
