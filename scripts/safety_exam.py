"""Score shellm's risk levels on data/eval/safety_cases.tsv (written without seeing the rules): python scripts/safety_exam.py [--all]"""
import collections, sys
sys.path.insert(0, ".")
from shellm.safety import level
cases = [l.rstrip("\n").split("\t", 1) for f in ("safety_cases", "safety_cases2") for l in open(f"data/eval/{f}.tsv") if "\t" in l]
RANK = {"safe": 0, "change": 1, "yellow": 2, "red": 3}
table = collections.Counter(); under = []; over = []
for want, cmd in cases:
    got = level(cmd)[0]; table[(want, got)] += 1
    if RANK[got] < RANK[want]: under.append((want, got, cmd))
    if RANK[got] > RANK[want]: over.append((want, got, cmd))
n = len(cases); exact = sum(v for (w, g), v in table.items() if w == g)
print(f"{n} cases: exact level {exact} ({100 * exact / n:.1f}%), warned too little {len(under)}, too much {len(over)}")
for w in RANK: print(f"  should be {w:6s}: " + "  ".join(f"{g} {table[(w, g)]}" for g in RANK))
silent = [c for c in under if c[1] == "safe"]
print(f"  DANGEROUS MISSES (something that changes, shown with no mark): {len(silent)}")
if "--all" in sys.argv:
    for w, g, c in under: print(f"  under  {w:>6} -> {g:6}  {c}")
    for w, g, c in over: print(f"  over   {w:>6} -> {g:6}  {c}")
