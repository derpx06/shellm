"""Update check against a local server: newer version is noticed, same/garbage is not, opt-out and --update refuse bad scripts."""
import http.server, os, sys, tempfile, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
body = {"/api/ping": b'{"version":"9.0.0"}', "/latest.json": b'{"version":"9.0.0"}', "/install.sh": b"not a script", "/install-beta.sh": b"not a script"}
seen = []
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s): seen.append(s.headers["User-Agent"]); s.send_response(200); s.end_headers(); s.wfile.write(body[s.path])
    log_message = lambda *a: None
srv = http.server.HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp(); os.makedirs(os.environ["XDG_DATA_HOME"] + "/shellm")
os.environ["SHELLM_SITE"] = f"http://127.0.0.1:{srv.server_port}"
from shellm import update, __version__
assert update.newer() == ""
update.check(); assert update.newer() == "9.0.0" and seen == [f"shellm/{__version__}"], seen
assert "shellm --update" in update.note()
body["/latest.json"] = b"garbage"; body["/api/ping"] = b"garbage"; update.check(); assert update.newer() == "9.0.0"   # a bad answer keeps the old one
assert update.update() == 1                                                      # not an installer: nothing runs
update.switch("off"); assert not update.enabled(); update.switch("on"); assert update.enabled()
print("ok")

from shellm.update import ver
assert ver("0.6.0b1") < ver("0.6.0") < ver("0.6.1") and ver("0.5.5") < ver("0.6.0b1") < ver("0.6.0b2") and ver("v0.5.5") == ver("0.5.5")
