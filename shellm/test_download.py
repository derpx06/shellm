"""python shellm/test_download.py : the downloader against a local server that cuts connections, lies and goes missing."""
import hashlib, http.server, os, shutil, sys, tempfile, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from shellm import download as d

BODY = os.urandom(3 * 2**20 + 123)
WANT = hashlib.sha256(BODY).hexdigest()
state = {"cut": 0, "ranges": False, "hits": 0}


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        state["hits"] += 1
        if self.path == "/missing": return self.send_error(404)
        if self.path == "/busy": return self.send_error(503)
        body = BODY if self.path != "/wrong" else BODY[::-1]
        start = int(self.headers["Range"].split("=")[1].split("-")[0]) if self.headers.get("Range") and state["ranges"] else 0
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(body) - start)); self.end_headers()
        chunk = body[start:]
        if state["cut"]: state["cut"] -= 1; chunk = chunk[:len(chunk) // 3]  # drop the connection a third of the way in
        try: self.wfile.write(chunk)
        except ConnectionError: pass  # the client hung up on purpose (e.g. the disk-space check)


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}"
tmp = tempfile.mkdtemp(); dest = os.path.join(tmp, "m.gguf"); failed = 0


def check(name, ok, detail=""):
    global failed
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"  {detail}")); failed += not ok


def fresh():
    for f in (dest, dest + ".part"):
        if os.path.exists(f): os.remove(f)


def get(*sources, **kw):
    try: return d.fetch(list(sources), dest, WANT, wait=0.01, **kw), None
    except d.Failed as e: return None, str(e)


try:
    seen = []
    got, err = get(URL + "/m", progress=lambda kind, done, total: seen.append(kind))
    check("plain download, checksum, final name", got == dest and open(dest, "rb").read() == BODY and not os.path.exists(dest + ".part") and {"download", "check"} <= set(seen), err)
    state["hits"] = 0; got, err = get(URL + "/m"); check("already there and correct: nothing downloaded", got == dest and state["hits"] == 0, err)

    fresh(); state.update(cut=2, ranges=True); got, err = get(URL + "/m")
    check("connection cut twice: resumes and finishes", got == dest and open(dest, "rb").read() == BODY, err)
    fresh(); state.update(cut=1, ranges=False); got, err = get(URL + "/m")
    check("server ignores resume: starts again, still correct", got == dest and open(dest, "rb").read() == BODY, err)

    fresh(); state.update(ranges=True); got, err = get(URL + "/missing", URL + "/m")
    check("first mirror missing: uses the next", got == dest, err)
    fresh(); got, err = get(URL + "/wrong")
    check("wrong file: refused, nothing left behind", got is None and "checksum" in err and not os.path.exists(dest) and not os.path.exists(dest + ".part"), err)
    fresh(); got, err = get(URL + "/missing")
    check("missing everywhere: plain message", got is None and "404" in err and "Traceback" not in err, err)
    fresh(); got, err = get(URL + "/busy", tries=2)
    check("server busy: retries, then plain message", got is None and "503" in err, err)
    fresh(); got, err = get("http://127.0.0.1:9/m", tries=2)
    check("offline: says to check the connection", got is None and "internet" in err, err)

    src = os.path.join(tmp, "local.gguf"); open(src, "wb").write(BODY)
    fresh(); got, err = get("/no/such/file", src)
    check("copy from a folder (after a bad path)", got == dest and open(dest, "rb").read() == BODY, err)
    real = shutil.disk_usage; d.shutil.disk_usage = lambda p: real(p)._replace(free=10 * 2**20)
    fresh(); got, err = get(URL + "/m"); d.shutil.disk_usage = real
    check("disk too small: says how much is needed, before downloading", got is None and "disk space" in err and not os.path.exists(dest + ".part"), err)

    fresh(); state.update(cut=1); open(dest + ".part", "wb").write(BODY[:1000]); got, err = get(URL + "/m")
    check("a .part from an earlier Ctrl-C is continued", got == dest and open(dest, "rb").read() == BODY, err)
finally:
    srv.shutdown(); shutil.rmtree(tmp)
sys.exit(failed)
