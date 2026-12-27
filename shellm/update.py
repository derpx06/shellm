"""Update check and --update. The only thing shellm sends is a plain GET of latest.json (User-Agent "shellm/VERSION"):
no id, no words. The site counts each caller once, by a salted hash of the IP (never the IP): DAU/MAU/total in site/api/stats.js.
Checks run at most once a day in a detached process, only after a real request. Off: SHELLM_NO_UPDATE_CHECK=1 or  shellm --update-check off."""
import json, os, re, subprocess, sys, time, urllib.request
from . import __version__, engine

SITE = os.environ.get("SHELLM_SITE", "https://shellm.derpx06.com")
DAY = 86400
path = lambda n: os.path.join(engine.data_dir(), n)
def ver(s):
    """'0.6.0' -> (0, 6, 0, inf); a beta '0.6.0b1' sorts before its release: (0, 6, 0, 1)."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:b(\d+))?", s.strip())
    if not m: raise ValueError(s)
    return (int(m[1]), int(m[2]), int(m[3]), int(m[4]) if m[4] else float("inf"))


def enabled(): return not (os.environ.get("SHELLM_NO_UPDATE_CHECK") or os.path.exists(path("no-update-check")))


def fetch(url, timeout=5):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": f"shellm/{__version__}"}), timeout=timeout).read()


def check():
    """The detached job: ask the site for the newest version and keep the answer."""
    for page in ("/api/ping", "/latest.json"):  # the first also counts this install as one anonymous user; the second is the fallback
        try: latest = json.loads(fetch(SITE + page))["version"]; ver(latest)
        except Exception: continue
        open(path("latest"), "w").write(latest); return


def maybe_check():
    """Called after a request: start a check if the last one is over a day old. Never waits, never raises."""
    try:
        if not enabled() or not os.path.isdir(engine.data_dir()): return
        if time.time() - os.path.getmtime(path("last-check")) < DAY: return
    except FileNotFoundError: pass
    except OSError: return
    try:
        open(path("last-check"), "w").close()
        subprocess.Popen([sys.executable, "-m", "shellm", "--check-update"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError: pass


def newer():
    """The newer version found by an earlier check, or ""."""
    try: latest = open(path("latest")).read().strip(); return latest if ver(latest) > ver(__version__) else ""
    except (OSError, ValueError): return ""


def note():
    n = newer(); return f"shellm {n} is out (you have {__version__}): run  shellm --update" if n else ""


def update():
    """Same as the one-line installer: fetch install.sh from the site and run it in place of this process (it replaces our own files)."""
    page = "/install-beta.sh" if "b" in __version__ else "/install.sh"  # a beta stays on the beta line
    try: script = fetch(SITE + page, 30)
    except Exception as e: print(f"shellm: could not reach {SITE}: {e}", file=sys.stderr); return 1
    if not script.startswith(b"#!/bin/sh"): print("shellm: that is not an installer; nothing changed", file=sys.stderr); return 1
    os.makedirs(engine.data_dir(), exist_ok=True); f = path("install.sh"); open(f, "wb").write(script)
    os.execv("/bin/sh", ["sh", f, "--yes"])


def switch(word):
    if word not in ("on", "off"): print("usage: shellm --update-check on|off", file=sys.stderr); return 2
    os.makedirs(engine.data_dir(), exist_ok=True)
    if word == "off": open(path("no-update-check"), "w").close()
    elif os.path.exists(path("no-update-check")): os.remove(path("no-update-check"))
    print(f"update check: {word}"); return 0
