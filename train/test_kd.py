"""Check that the teacher term reaches the student's gradients. python train/test_kd.py MODEL_DIR  (a tiny model is enough)"""
import sys, torch
from transformers import AutoModelForCausalLM
from train import kd_loss
torch.manual_seed(0)
s, t = (AutoModelForCausalLM.from_pretrained(sys.argv[1], dtype=torch.float32) for _ in range(2))
with torch.no_grad():
    for p in t.parameters(): p.add_(torch.randn_like(p) * 0.05)  # a teacher that differs from the student
ids = torch.randint(0, 1000, (2, 12))
labels = torch.full_like(ids, -100)
with torch.no_grad(): labels[:, 6:] = t(ids).logits[:, 5:-1].argmax(-1)  # the teacher is "right", so the pull must apply
inp = {"input_ids": ids, "attention_mask": torch.ones_like(ids), "labels": labels}
def grad(lam):
    s.zero_grad(); loss = kd_loss(s, t, inp, lam); loss.backward()
    return loss.item(), s.model.layers[0].mlp.up_proj.weight.grad.clone()
(l0, g0), (l1, g1) = grad(0.0), grad(1.0)
assert l1 > l0, (l0, l1)
assert (g1 - g0).abs().max() > 1e-8, "teacher term has no gradient"
plain = s(**inp).loss.item()
assert abs(plain - l0) < 1e-4, (plain, l0)  # with the teacher off it is exactly the normal loss
print(f"OK: loss {l0:.4f} -> {l1:.4f} with teacher; gradient changes; teacher off equals the normal loss")
