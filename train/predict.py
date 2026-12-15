"""Generate commands for the private test set (and the public ALFA test) with a model, then score.

    python train/predict.py --model outputs/run1/final --name run1 [--limit 0] [--batch 32]
    python train/predict.py --model Qwen/Qwen2.5-Coder-0.5B-Instruct --name baseline_base [--parser]

Prompt format is identical to training: system + "[<tag>] <request>". Greedy decoding, max 96 new tokens.
`--parser` applies the output parser (first non-empty line, markdown fences/backticks/`$ ` stripped); it is meant for the UNTUNED
baseline, where the model may add prose or fences. The fine-tuned model is also scored with the parser on (permanent post-step).
Writes outputs/preds/<name>_{private,alfa}.jsonl and prints the score tables (data/eval/score.py logic).
"""
import argparse, csv, json, os, re, subprocess, sys
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

SYSTEM = "Convert the request to one Linux shell command. Output only the command."


def parse(text):
    t = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()  # Qwen3 writes an empty thinking block before the answer
    t = re.sub(r"^```[a-zA-Z]*\n?", "", t); t = t.replace("```", "")
    for line in t.splitlines():
        line = line.strip().strip("`").strip()
        line = re.sub(r"^\$\s+", "", line)
        if line: return line
    return ""


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--model", required=True); ap.add_argument("--name", required=True)
    ap.add_argument("--limit", type=int, default=0); ap.add_argument("--batch", type=int, default=32); ap.add_argument("--parser", action="store_true")
    a = ap.parse_args()
    cuda = torch.cuda.is_available()
    tok = AutoTokenizer.from_pretrained(a.model); tok.padding_side = "left"
    if tok.pad_token is None: tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=(torch.bfloat16 if torch.cuda.get_device_capability()[0] >= 8 else torch.float16) if cuda else torch.float32).to("cuda" if cuda else "cpu").eval()
    stop = [tok.eos_token_id] + ([tok.convert_tokens_to_ids("<|im_end|>")] if "<|im_end|>" in tok.get_vocab() else [])

    def gen(prompts):
        out = []
        for i in range(0, len(prompts), a.batch):
            chunk = prompts[i:i + a.batch]
            texts = [tok.apply_chat_template([{"role": "system", "content": SYSTEM}, {"role": "user", "content": p}], tokenize=False, add_generation_prompt=True) for p in chunk]
            enc = tok(texts, return_tensors="pt", padding=True).to(model.device)
            with torch.no_grad():
                g = model.generate(**enc, max_new_tokens=96, do_sample=False, eos_token_id=stop, pad_token_id=tok.pad_token_id)
            out += [tok.decode(x[enc["input_ids"].shape[1]:], skip_special_tokens=True) for x in g]
        return out

    os.makedirs("outputs/preds", exist_ok=True)
    items = [json.loads(l) for l in open("data/eval/private_test.jsonl")]
    items = items[:a.limit] if a.limit else items
    raw = gen([f"[{x['distro']}] {x['prompt']}" for x in items])
    preds = [parse(r) if True else r for r in raw]
    with open(f"outputs/preds/{a.name}_private.jsonl", "w") as f:
        for x, r, p in zip(items, raw, preds): f.write(json.dumps({"id": x["id"], "prediction": p, "raw": r}) + "\n")
    print("== private test"); subprocess.run([sys.executable, "data/eval/score.py", f"outputs/preds/{a.name}_private.jsonl"])
    sys.path.insert(0, "data/eval"); import score as _sc
    if os.path.exists("data/eval/everyday_test.jsonl"):
        ev = [json.loads(l) for l in open("data/eval/everyday_test.jsonl")]; ev = ev[:a.limit] if a.limit else ev
        eraw = gen([f"[{x['distro']}] {x['prompt']}" for x in ev]); epred = {x["id"]: parse(r) for x, r in zip(ev, eraw)}
        with open(f"outputs/preds/{a.name}_everyday.jsonl", "w") as f:
            for x, r in zip(ev, eraw): f.write(json.dumps({"id": x["id"], "prediction": epred[x["id"]], "raw": r}) + "\n")
        okd = _sc.correct({x["id"]: x for x in ev}, epred)
        for nm, sel in (("all", ev), ("daily", [x for x in ev if x["frequency"] == "daily"]), ("regular+rare", [x for x in ev if x["frequency"] != "daily"]), ("pipeline", [x for x in ev if x["difficulty"] == "pipeline"])):
            k = sum(okd[x["id"]] for x in sel); print(f"== everyday {nm:14s} {k}/{len(sel)} = {k / max(len(sel), 1):.1%}")
    # public ALFA test: exact match to either reference command (lower bound; the official metric uses an equivalence judge)
    alfa = list(csv.DictReader(open("data/real/raw/alfa/test.csv")))
    alfa = alfa[:a.limit] if a.limit else alfa
    araw = gen([f"[posix] {r['nl']}" for r in alfa]); apred = [parse(r) for r in araw]
    norm = lambda s: re.sub(r"\s+", " ", s.strip())
    ok = [norm(p) in {norm(r["bash"]), norm(r["bash2"])} for r, p in zip(alfa, apred)]
    with open(f"outputs/preds/{a.name}_alfa.jsonl", "w") as f:
        for r, p, o in zip(alfa, apred, ok): f.write(json.dumps({"nl": r["nl"], "prediction": p, "exact_match": o}) + "\n")
    print(f"== ALFA test exact match (lower bound): {sum(ok)}/{len(ok)} = {sum(ok) / len(ok):.1%}")


if __name__ == "__main__":
    main()
