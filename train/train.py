"""Full fine-tune of a small causal LM on data/final (prompt -> one shell command).

    python train/train.py --model Qwen/Qwen2.5-Coder-0.5B-Instruct --data data/final/train_lean.jsonl --out outputs/run1 \
        [--max-examples 30000] [--epochs 2] [--lr 2e-5] [--batch 32] [--accum 2] [--seed 1] [--max-len 256] [--smoke]

Design (see docs / plan): completion-only loss (only the command + <|im_end|> is trained on), no packing, bf16 on GPU,
pad token != eos token, chat template identical to evaluation. Prints one decoded example with its loss mask so the
masking can be checked by eye. Saves checkpoints every --save-steps (resumable with --resume) and the final model.
"""
import argparse, json, os, random, shutil, sys, time

import torch
from datasets import Dataset
from transformers import AutoModelForCausalLM, AutoTokenizer
import torch.nn.functional as F
from trl import SFTConfig, SFTTrainer


def load(path, n, seed):
    rows = [json.loads(l) for l in open(path)]
    random.Random(seed).shuffle(rows)
    rows = rows[:n] if n else rows
    return Dataset.from_list([{"prompt": r["messages"][:2], "completion": r["messages"][2:]} for r in rows])


from transformers import TrainerCallback


class Control(TrainerCallback):  # lets an outside tracker stop the run cleanly: {"action": "stop"} in control.json
    def __init__(self, path): self.path = path
    def on_step_end(self, args, state, control, **kw):
        if state.global_step % 20: return
        try:
            if json.load(open(self.path)).get("action") == "stop":
                print(f"[control: stop requested at step {state.global_step}]", flush=True); control.should_training_stop = True; control.should_save = True
        except Exception: pass


class Export(TrainerCallback):  # keeps the K best checkpoints (lowest dev loss) as half-precision copies in <out>/exports/step-N (about 1 GB each)
    def __init__(self, out, tok, k=int(os.environ.get("NL2SH_EXPORT_K", 99))): self.root = os.path.join(out, "exports"); self.tok = tok; self.k = k
    def on_save(self, args, state, control, model=None, **kw):
        if state.global_step % int(os.environ.get("NL2SH_EXPORT_EVERY", 1)): return  # checkpoints are saved often (resume); exports only every N steps
        ev = [h["eval_loss"] for h in state.log_history if "eval_loss" in h and h.get("step") == state.global_step]
        if model is None or not ev: return
        d = os.path.join(self.root, f"step-{state.global_step}"); os.makedirs(d, exist_ok=True)
        model.save_pretrained(d, state_dict={k: v.detach().to(torch.float16).cpu().contiguous() for k, v in model.state_dict().items()}); self.tok.save_pretrained(d)
        json.dump({"step": state.global_step, "eval_loss": ev[-1]}, open(os.path.join(d, "export_info.json"), "w"))
        items = sorted((json.load(open(os.path.join(self.root, x, "export_info.json")))["eval_loss"], x) for x in os.listdir(self.root) if os.path.exists(os.path.join(self.root, x, "export_info.json")))
        for _, x in items[self.k:]: shutil.rmtree(os.path.join(self.root, x), ignore_errors=True)
        print(f"[exports kept (best dev loss first): {[(x, round(l, 4)) for l, x in items[:self.k]]}]", flush=True)


class Trace(TrainerCallback):  # one JSON line per log/eval event -> <out>/trace.jsonl (survives crashes; shows loss curve and best step)
    def __init__(self, path): self.path = path
    def on_log(self, args, state, control, logs=None, **kw):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        open(self.path, "a").write(json.dumps({"step": state.global_step, "epoch": state.epoch, **(logs or {})}) + "\n")
    def on_save(self, args, state, control, **kw):
        print(f"[checkpoint saved at step {state.global_step}; best so far {state.best_metric} @ {state.best_model_checkpoint}]", flush=True)


def kd_loss(model, teacher, inputs, lam):
    """Normal loss on the answer tokens, plus a pull towards the teacher wherever the teacher already gets the token right.
    Runs its own forwards: TRL 1.18 returns logits computed under no_grad, which would give the teacher term no gradient."""
    x = {"input_ids": inputs["input_ids"], "attention_mask": inputs.get("attention_mask"), "use_cache": False}
    y = inputs["labels"][:, 1:]; m = y != -100; y = y[m]
    # explicit half precision: the Trainer's autocast did not cover this path on the T4 (it ran out of memory; measured 2026-12-08)
    with torch.autocast("cuda", dtype=torch.float16, enabled=y.is_cuda):
        s = model.lm_head(model.model(**x).last_hidden_state[:, :-1][m]).float()  # only the answer positions: small and fast
        with torch.no_grad(): t = teacher.lm_head(teacher.model(**x).last_hidden_state[:, :-1][m]).float()
    loss = F.cross_entropy(s, y)
    k = t.argmax(-1) == y
    if k.any(): loss = loss + lam * F.kl_div(F.log_softmax(s[k], -1), F.log_softmax(t[k], -1), log_target=True, reduction="batchmean")
    return loss


def sampling_order(trainer):
    """The row order the trainer's own sampler uses in the first pass, so a continued run can skip what was already trained."""
    def read():
        s = trainer.get_train_dataloader().batch_sampler
        while hasattr(s, "batch_sampler"): s = s.batch_sampler
        s = s.sampler
        if hasattr(s, "set_epoch"): s.set_epoch(0)
        return list(s)
    order = read()
    assert order == read() and sorted(order) == list(range(len(trainer.train_dataset))), "sampling order is not repeatable: cannot continue exactly"
    return order


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True); ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--eval-data", default="data/final/dev.jsonl"); ap.add_argument("--eval-n", type=int, default=1000)
    ap.add_argument("--max-examples", type=int, default=0); ap.add_argument("--epochs", type=float, default=2.0)
    ap.add_argument("--lr", type=float, default=2e-5); ap.add_argument("--batch", type=int, default=32); ap.add_argument("--accum", type=int, default=2)
    ap.add_argument("--seed", type=int, default=1); ap.add_argument("--max-len", type=int, default=256)
    ap.add_argument("--save-steps", type=int, default=500); ap.add_argument("--resume", action="store_true")
    ap.add_argument("--select-best", action="store_true", help="reload the lowest-dev-loss checkpoint at the end (off by default: dev loss tracks accuracy poorly)")
    ap.add_argument("--group-by-length", action="store_true")
    ap.add_argument("--smoke", action="store_true", help="tiny run for pipeline checks (few steps, no checkpoints)")
    a = ap.parse_args()
    cuda = torch.cuda.is_available()
    BF16 = cuda and torch.cuda.get_device_capability()[0] >= 8  # native bf16 needs compute capability 8+ (T4 is 7.5)
    tok = AutoTokenizer.from_pretrained(a.model)
    if tok.pad_token is None or tok.pad_token == tok.eos_token:
        tok.add_special_tokens({"pad_token": "<|pad|>"}) if "<|endoftext|>" not in tok.get_vocab() else setattr(tok, "pad_token", "<|endoftext|>")
    if os.environ.get("NL2SH_CHAT_TEMPLATE"):  # train in exactly the prompt format shellm sends (no Qwen3 thinking block)
        tok.chat_template = open(os.environ["NL2SH_CHAT_TEMPLATE"]).read()
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.float32)  # fp32 master weights + bf16 autocast (pure-bf16 loses small updates)
    if len(tok) > model.get_input_embeddings().num_embeddings: model.resize_token_embeddings(len(tok))
    if os.environ.get('NL2SH_FREEZE_EMB'): model.get_input_embeddings().weight.requires_grad_(False); print('embeddings frozen (tied with lm_head)', flush=True)  # saves ~1.6 GB grads+Adam state on CPU
    train = load(a.data, a.max_examples if not a.smoke else 64, a.seed)
    dev = load(a.eval_data, a.eval_n if not a.smoke else 16, a.seed)
    eos = "<|im_end|>" if "<|im_end|>" in tok.get_vocab() else tok.eos_token
    cfg = SFTConfig(
        output_dir=a.out, num_train_epochs=a.epochs if not a.smoke else 1, max_steps=3 if a.smoke else -1,
        learning_rate=a.lr, lr_scheduler_type="cosine", warmup_steps=0.03, weight_decay=0.0,
        per_device_train_batch_size=a.batch if not a.smoke else 4, gradient_accumulation_steps=a.accum if not a.smoke else 1,
        per_device_eval_batch_size=int(os.environ.get("NL2SH_EVAL_BS", 8)), bf16=BF16, fp16=cuda and not BF16, gradient_checkpointing=bool(os.environ.get("NL2SH_GC")), max_length=a.max_len, packing=False,
        completion_only_loss=True, eos_token=eos, seed=a.seed, report_to="none", logging_steps=25,
        eval_strategy="no" if a.smoke else "steps", eval_steps=a.save_steps, save_strategy="no" if a.smoke else "steps", save_steps=a.save_steps,
        save_total_limit=int(os.environ.get("NL2SH_SAVE_LIMIT", 2)), save_only_model=bool(os.environ.get("NL2SH_SAVE_ONLY_MODEL")),  # no optimiser state: 2 GB a copy instead of 6
        load_best_model_at_end=a.select_best and not a.smoke, metric_for_best_model="eval_loss", greater_is_better=False,
        dataloader_num_workers=0,  # helpers forked here deadlocked on Colab (huggingface_hub, 2026-12-11); the data is tiny
         train_sampling_strategy="group_by_length" if (a.group_by_length and not a.smoke) else "random", use_cpu=not cuda,
    )
    cls = SFTTrainer
    if os.environ.get("NL2SH_KD"):  # keep what the starting model knows: pull towards it wherever IT already predicts the correct token
        teacher = AutoModelForCausalLM.from_pretrained(os.environ["NL2SH_KD"], dtype=torch.float16 if cuda else torch.float32).eval().requires_grad_(False)
        teacher = teacher.cuda() if cuda else teacher
        lam = float(os.environ.get("NL2SH_KD_WEIGHT", 1.0))

        class cls(SFTTrainer):
            def compute_loss(self, model, inputs, return_outputs=False, **kw):
                loss = kd_loss(model, teacher, inputs, lam)
                # with split batches the Trainer expects an already-scaled loss when it passes num_items_in_batch
                if kw.get("num_items_in_batch") is not None: loss = loss / self.current_gradient_accumulation_steps
                return (loss, {}) if return_outputs else loss
    trainer = cls(model=model, args=cfg, train_dataset=train, eval_dataset=dev, processing_class=tok, callbacks=[Trace(os.path.join(a.out, "trace.jsonl")), Control(os.environ.get("NL2SH_CONTROL", "/content/work/control/control.json")), Export(a.out, tok)])
    # "115200" or "115200,9600": rows trained by each earlier run, in the order the runs happened
    for skip in (int(x) for x in os.environ.get("NL2SH_SKIP_ROWS", "").split(",") if int(x or 0)):
        trainer.train_dataset = trainer.train_dataset.select(sampling_order(trainer)[skip:])
        print(f"continuing: skipped the {skip} rows already trained, {len(trainer.train_dataset)} left", flush=True)
    # mask check: show the first example with only trained-on tokens marked
    ex = trainer.train_dataset[0]
    ids, labels = ex["input_ids"], ex["labels"]
    print("---- mask check: tokens inside <<...>> are trained on, the rest is context ----")
    print("".join(f"<<{tok.decode([t])}>>" if l != -100 else tok.decode([t]) for t, l in zip(ids, labels)))
    n_tr = sum(1 for l in labels if l != -100)
    assert 0 < n_tr < len(ids), "loss mask looks wrong (all or nothing is trained)"
    assert labels[-1] != -100 or labels[-2] != -100, "the end-of-turn token is not trained on"
    print("trainable params: %.1fM | train examples %d | dev %d | cuda %s" % (sum(p.numel() for p in model.parameters()) / 1e6, len(train), len(dev), cuda))
    t0 = time.time()
    import glob
    have_ckpt = bool(glob.glob(os.path.join(a.out, "checkpoint-*")))
    trainer.train(resume_from_checkpoint=True if (a.resume and have_ckpt) else None)
    trainer.save_model(os.path.join(a.out, "final")); tok.save_pretrained(os.path.join(a.out, "final"))
    json.dump({"best_metric": trainer.state.best_metric, "best_checkpoint": trainer.state.best_model_checkpoint, "args": vars(a), "seconds": round(time.time() - t0), "log": trainer.state.log_history[-5:]}, open(os.path.join(a.out, "train_summary.json"), "w"), indent=1)
    print("done in %ds" % (time.time() - t0))


if __name__ == "__main__":
    main()
