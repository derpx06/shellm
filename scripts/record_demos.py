"""Record real shellm answers for the website demo. Nothing is executed.
    .venv-shellm/bin/python scripts/record_demos.py          -> site/src/data/demos.json
Each request goes through the shipped harness (cli.answer, ground, safety) with the installed model, once per distro tag
for the distro requests. `ground` looks at the filesystem, so it runs inside a temporary folder holding FILES."""
import json, os, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shellm import cli, engine, serve
from shellm.ground import GAP, ground
from shellm.rerank import opposite
from shellm.safety import level

FILES = ["notes.txt", "app.py", "build/app.o", "logs/app.log", "photos.zip", "backup.tar.gz"]
DISTROS = ["debian", "rhel", "arch", "alpine", "suse"]
ANYWHERE = ["show the files", "what is using port 8080", "how much disk space is left", "find files bigger than 100MB", "show the last 20 lines of logs/app.log",
            "count the lines in app.py", "unzip photos.zip", "show my ip address", "which processes use the most memory", "delete the build folder",
            "ping a server", "delete a file", "undo my last commit but keep the changes", "make app.py executable", "search for TODO in all python files",
            "extract backup.tar.gz", "follow the log file logs/app.log", "kill whatever is on port 3000",
            "delete everything in build", "remove the build folder and everything in it", "delete all log files in logs", "ping google.com", "force push my branch",
            "show disk usage of each folder here", "who is logged in", "show running docker containers", "create a folder called projects", "show my git log in one line each",
            "count files in this folder", "find empty files", "show the kernel version", "how long has this machine been running", "show free memory", "list open ports",
            "download https://example.com/a.iso", "compress the logs folder into logs.tar.gz", "show environment variables", "switch to a new branch called fix",
            "what is my username", "show the cpu info", "rename notes.txt to todo.txt", "copy app.py to app.bak", "show hidden files", "list usb devices",
            "stop the docker container web", "show the date", "find python files", "show the first 5 lines of notes.txt"]
PER_DISTRO = ["install htop", "update everything", "remove nginx", "restart nginx"]


def main():
    model = engine.Model()
    serve.candidates = lambda request, tag, n, agree: model.generate(request, tag, n=n, agree=agree)  # one model, no background process
    work = tempfile.mkdtemp(); os.chdir(work)
    for f in FILES:
        os.makedirs(os.path.dirname(f) or ".", exist_ok=True); open(f, "w").close()
    out = []
    for request, distro in [(r, "arch") for r in ANYWHERE] + [(r, d) for r in PER_DISTRO for d in DISTROS]:
        cli.detect_distro = lambda: distro
        start = time.time()
        r = cli.answer(request)
        command, notes, _ = ground(r["command"], request)
        kind, why = level(command.replace(GAP, "FILE"))
        out.append({"request": request, "distro": distro, "per_distro": request in PER_DISTRO, "command": command.replace(GAP, "␣"),
                    "risk": kind, "why": why, "notes": notes, "opposite": opposite(request, command), "seconds": round(time.time() - start, 2)})
        print(f"{distro:7s} {request:45s} -> {command.replace(GAP, '____')}   [{kind}] {out[-1]['seconds']}s", flush=True)
    dest = os.path.join(ROOT, "site", "src", "data"); os.makedirs(dest, exist_ok=True)
    json.dump({"model": os.path.basename(model.path), "files": FILES, "answers": out}, open(os.path.join(dest, "demos.json"), "w"), indent=1, ensure_ascii=False)
    print("model:", model.path)


if __name__ == "__main__": main()
