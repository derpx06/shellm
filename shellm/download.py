"""Getting the model file: download (resumes, retries, tries each mirror) or copy from a folder, then a checksum check,
and only then the final name. Standard library only; https_proxy / HTTPS_PROXY are honoured by urllib."""
import errno, http.client, hashlib, os, shutil, time, urllib.error, urllib.parse, urllib.request

CHUNK = 1 << 16
SPARE_MB = 50  # keep this much disk free after the download


class Failed(Exception):
    """A plain sentence for the person installing; never a traceback."""


def sha256(path, progress=None):
    h, size, done = hashlib.sha256(), os.path.getsize(path), 0
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk); done += len(chunk)
            if progress: progress("check", done, size)
    return h.hexdigest()


def room_for(folder, need):
    free = shutil.disk_usage(folder).free
    if free < need + SPARE_MB * 2**20:
        raise Failed(f"not enough disk space in {folder}: need {(need >> 20) + SPARE_MB} MB, {free >> 20} MB free")


def _copy(src, part, progress):
    size = os.path.getsize(src); room_for(os.path.dirname(part), size)
    with open(src, "rb") as a, open(part, "wb") as b:
        done = 0
        while chunk := a.read(1 << 20):
            b.write(chunk); done += len(chunk)
            if progress: progress("copy", done, size)
        b.flush(); os.fsync(b.fileno())


def _download(url, part, progress, timeout):
    """One attempt; continues a .part left by an earlier attempt when the server allows it."""
    have = os.path.getsize(part) if os.path.exists(part) else 0
    headers = {"User-Agent": "shellm-installer"} | ({"Range": f"bytes={have}-"} if have else {})
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
        if have and r.status != 206: have = 0  # the server ignored the range: start again
        left = int(r.headers.get("Content-Length") or 0)
        total = have + left if left else 0
        room_for(os.path.dirname(part), left)
        with open(part, "ab" if have else "wb") as f:
            done = have
            while chunk := r.read(CHUNK):
                f.write(chunk); done += len(chunk)
                if progress: progress("download", done, total)
            f.flush(); os.fsync(f.fileno())
        if total and done != total: raise ConnectionError("the connection closed early")


def fetch(sources, dest, want, progress=None, tries=5, timeout=30, wait=2.0):
    """sources: web addresses (tried in order) or local file paths. want: sha256. Returns dest.
    Ctrl-C keeps the .part file, so running it again continues where it stopped."""
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    if os.path.exists(dest) and sha256(dest, progress) == want: return dest
    part, problems = dest + ".part", []
    if os.path.exists(part) and sha256(part, progress) == want: os.replace(part, dest); return dest  # stopped during the last check: already whole
    for src in sources:
        web = urllib.parse.urlparse(src).scheme in ("http", "https")
        for attempt in range(tries if web else 1):
            try:
                if web: _download(src, part, progress, timeout)
                else: _copy(src, part, progress)
                if sha256(part, progress) == want:
                    os.replace(part, dest); return dest
                os.remove(part)  # a whole file with the wrong content: not worth resuming
                problems.append(f"{where(src)}: the file is not the expected one (checksum differs)")
                break
            except Failed: raise
            except urllib.error.HTTPError as e:
                if e.code == 416 and os.path.exists(part): os.remove(part); continue  # our .part is longer than the file: restart
                problems.append(f"{where(src)}: the server said {e.code} {e.reason}")
                if e.code < 500 and e.code != 429: break  # missing or forbidden: try the next mirror
            except (OSError, http.client.HTTPException) as e:  # URLError, timeouts, resets and local file problems are all OSError
                if e.errno == errno.ENOSPC: raise Failed(f"the disk filled up while saving {dest}") from None
                reason = getattr(e, "reason", None) or e
                problems.append(f"{where(src)}: {reason}")
                if not web: break
            if attempt + 1 < tries: time.sleep(min(wait * 2 ** attempt, 30))
    hint = "check the internet connection (or https_proxy), then run it again: it continues where it stopped" if any(urllib.parse.urlparse(s).scheme for s in sources) else ""
    raise Failed("could not get the model.\n  " + "\n  ".join(dict.fromkeys(problems)) + (f"\n  {hint}" if hint else ""))


def where(src):
    u = urllib.parse.urlparse(src)
    return u.netloc or src
