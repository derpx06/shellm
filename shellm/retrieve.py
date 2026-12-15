"""Reference lookup for shellm: BM25 over verified (request -> command) pairs. Returns the k most similar DISTINCT commands for a request+distro.
Pure python (no deps). The bank is data/final/train_lean.jsonl plus any extra verified jsonl in the same chat format."""
import json, math, re
from collections import Counter, defaultdict

STOP = set("the a an of to in on for and or is it my me i you please can could would how do does what which that this with from by at as be are was show give tell want need get just".split())


def toks(s):
    out = []
    for w in re.findall(r"[a-z0-9_./:-]+", s.lower()):
        for p in re.split(r"[./:_-]+", w) + ([w] if re.search(r"[./:_-]", w) else []):
            if len(p) > 1 and p not in STOP: out.append(p[:-1] if p.endswith("s") and len(p) > 3 else p)
    return out


class Bank:
    def __init__(self, paths, k1=1.4, b=0.75):
        by = defaultdict(lambda: {"prompts": [], "tags": set()})
        for p in paths:
            for l in open(p):
                m = json.loads(l)["messages"]; tag, req = re.match(r"\[(\w+)\] (.*)", m[1]["content"], re.S).groups(); cmd = m[2]["content"].strip()
                e = by[cmd]; e["tags"].add(tag)
                if len(e["prompts"]) < 12: e["prompts"].append(req)
        self.cmds = list(by); self.tags = [by[c]["tags"] for c in self.cmds]; self.reqs = [by[c]["prompts"] for c in self.cmds]
        self.docs = [Counter(t for r in rs for t in toks(r)) for rs in self.reqs]
        self.len = [sum(d.values()) for d in self.docs]; self.avg = sum(self.len) / len(self.len); self.k1, self.b = k1, b
        df = Counter(t for d in self.docs for t in d); n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + .5) / (f + .5)) for t, f in df.items()}
        self.inv = defaultdict(list)
        for i, d in enumerate(self.docs):
            for t in d: self.inv[t].append(i)

    def search(self, request, tag, k=3):
        q = toks(request); scores = Counter()
        for t in set(q):
            idf = self.idf.get(t)
            if idf is None: continue
            for i in self.inv[t]:
                tf = self.docs[i][t]; scores[i] += idf * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
        ranked = sorted(scores, key=lambda i: -scores[i] * (1.0 if (tag in self.tags[i] or "posix" in self.tags[i]) else 0.6))
        return [(self.reqs[i][0], self.cmds[i], round(scores[i], 1)) for i in ranked[:k]]
