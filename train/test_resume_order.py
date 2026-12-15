"""A continued run must train exactly the rows the lost run had not reached. python train/test_resume_order.py (CPU, tiny random model)"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__))
import train
from transformers import AutoTokenizer, Qwen2Config, Qwen2ForCausalLM, Trainer

tmp = tempfile.mkdtemp(dir="outputs/v14"); tok = AutoTokenizer.from_pretrained("outputs/models/v11_blend_85")
Qwen2ForCausalLM(Qwen2Config(vocab_size=len(tok), hidden_size=16, num_hidden_layers=1, num_attention_heads=2, num_key_value_heads=1, intermediate_size=32)).save_pretrained(tmp + "/m"); tok.save_pretrained(tmp + "/m")
open(tmp + "/d.jsonl", "w").writelines(open("data/final/train_v14.jsonl").readlines()[:48])
seen, real = [], Trainer.training_step
def record(self, model, inputs, *a, **k):
    seen.extend(tok.decode([t for t in row if t != tok.pad_token_id]) for row in inputs["input_ids"].tolist())
    return real(self, model, inputs, *a, **k)
Trainer.training_step = record

def run(name, skip):
    seen.clear(); os.environ["NL2SH_SKIP_ROWS"] = str(skip)
    sys.argv = ["train.py", "--model", tmp + "/m", "--data", tmp + "/d.jsonl", "--eval-data", tmp + "/d.jsonl", "--eval-n", "4", "--out", tmp + "/" + name, "--epochs", "1", "--batch", "4", "--accum", "1", "--save-steps", "1000"]
    train.main()
    return list(seen)

full, rest = run("a", 0), run("b", 16)
import shutil; shutil.rmtree(tmp)
assert len(full) == 48 and len(rest) == 32, (len(full), len(rest))
assert sorted(rest) == sorted(full[16:]), f"continued run overlaps the trained rows in {len(set(rest) & set(full[:16]))} cases"
print("OK: the continued run trained exactly the 32 rows the first run had not reached")
