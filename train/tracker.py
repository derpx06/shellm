"""Background tracker for the Colab run (started once from the notebook, runs independently of the cells).

Every PUSH_EVERY seconds it publishes status.json + run.log tail + loss traces + score files to the private Kaggle dataset
<user>/nl2sh-live (so they can be read from outside Colab); every PULL_EVERY seconds it fetches <user>/nl2sh-control
(control.json: {"action": "run"|"stop", "note": "..."}) into /content/work/control/. train.py checks that file and stops cleanly
(saving a checkpoint) when action == "stop". Needs the Kaggle token in ~/.kaggle/access_token. NL2SH_DRYRUN=1 skips network calls.
"""
import glob, json, os, shutil, subprocess, time

USER = os.environ.get("KAGGLE_USER", "derpx06"); DRY = os.environ.get("NL2SH_DRYRUN") == "1"
OUT = os.environ.get("NL2SH_OUT", "/content/work/outputs"); LIVE = os.environ.get("NL2SH_LIVE", "/content/live"); CTRL = os.environ.get("NL2SH_CONTROL_DIR", "/content/work/control")
PUSH_EVERY, PULL_EVERY = int(os.environ.get("PUSH_EVERY", 300)), int(os.environ.get("PULL_EVERY", 60))


def sh(cmd):
    if DRY: print("DRY:", cmd); return ""
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True); return (r.stdout + r.stderr).strip()


def status():
    s = {"time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "gpu": sh("nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total --format=csv,noheader") or "n/a"}
    traces = sorted(glob.glob(f"{OUT}/*/trace.jsonl"), key=os.path.getmtime)
    if traces:
        rows = [json.loads(l) for l in open(traces[-1]) if l.strip()]
        s["stage"] = os.path.basename(os.path.dirname(traces[-1]))
        s["last_train"] = next((r for r in reversed(rows) if "loss" in r), None); s["last_eval"] = next((r for r in reversed(rows) if "eval_loss" in r), None)
        s["best_eval_loss"] = min((r["eval_loss"] for r in rows if "eval_loss" in r), default=None)
    try: s["control_seen"] = json.load(open(f"{CTRL}/control.json"))
    except Exception: s["control_seen"] = None
    return s


def push():
    os.makedirs(LIVE, exist_ok=True)
    json.dump(status(), open(f"{LIVE}/status.json", "w"), indent=1)
    if os.path.exists(f"{OUT}/run.log"): open(f"{LIVE}/run_tail.log", "w").write("".join(open(f"{OUT}/run.log", errors="replace").readlines()[-80:]))
    for f in glob.glob(f"{OUT}/*/trace.jsonl"): shutil.copy(f, f"{LIVE}/trace_{os.path.basename(os.path.dirname(f))}.jsonl")
    for f in glob.glob(f"{OUT}/*_scores.txt"): shutil.copy(f, LIVE)
    json.dump({"title": "nl2sh-live", "id": f"{USER}/nl2sh-live", "licenses": [{"name": "other"}], "isPrivate": True}, open(f"{LIVE}/dataset-metadata.json", "w"))
    print(time.strftime("%H:%M:%S"), "push:", sh(f"kaggle datasets version -p {LIVE} -m {time.strftime('%Y%m%dT%H%M%S')} --dir-mode zip")[-120:], flush=True)


def pull():
    os.makedirs(CTRL, exist_ok=True)
    sh(f"kaggle datasets download {USER}/nl2sh-control -p {CTRL} --unzip --force")


if __name__ == "__main__":
    t_push = t_pull = 0
    while True:
        now = time.time()
        if now - t_pull >= PULL_EVERY: pull(); t_pull = now
        if now - t_push >= PUSH_EVERY: push(); t_push = now
        if DRY and t_push: break
        time.sleep(5)
