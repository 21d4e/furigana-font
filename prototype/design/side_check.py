"""Does the font of side_layer.py say what the table of side_rules.py says?
usage: side_check.py before.ttf after.ttf table.pkl texts.jsonl[:start:end]      before: the same font without the table (it gives the rules' readings)"""

import pickle
import sys
from collections import Counter

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from chromium_view import chromium_runs
from distill import is_han, load
from other_text import reader

before, after, table, spec = sys.argv[1:]
sys.argv = sys.argv[:1]
import numpy as np  # noqa: E402
from side_rules import W, play, play_groups  # noqa: E402

d = pickle.load(open(table, "rb"))
table, cand, kana, chars = d["table"], d["cand"], d["kana"], {c: i + 2 for i, c in enumerate(d["chars"])}
TOP = cand.shape[1]
slot = {(c, kana[p]): j for c, i in chars.items() for j, p in enumerate(cand[i]) if p >= 0}
path, *cut = spec.split(":")
texts = load(path)[slice(*[int(x) if x else None for x in cut])] if cut else load(path)
one, two = reader(before)[0], reader(after)[0]
c, ex, at = Counter(), Counter(), []
for t0, _ in texts:
    for a, b in [(0, len(t0)), *chromium_runs(t0)]:
        t = t0[a:b]
        r1, r2 = one(t), two(t)
        for i, ch in enumerate(t):
            if is_han(ch) and ch in chars and r1[i] is not None:
                at.append((t, i, r1[i], r2[i]))
win = np.array([[chars.get(t[j], 1) if 0 <= j < len(t) else 0 for j in range(i - W, i + W + 1)] for t, i, *_ in at])
rule = np.array([TOP if r == "?" else slot.get((t[i], r), TOP + 1) for t, i, r, _ in at])
for (t, i, r, got), q, n in zip(at, rule, play_groups(d, win, rule) if "groups" in d else play(table, win, rule)):
    want = r if n == q else "?" if n == TOP else kana[cand[chars[t[i]]][n]]
    kind = "same" if got == want else "hidden by PAIR" if got == "?" else "DIFFERENT"
    c["changed by the table" if want != r else "left as it was", kind] += 1
    if kind == "DIFFERENT":
        ex[t[max(0, i - 4) : i] + "[" + t[i] + "]" + t[i + 1 : i + 5], f"rules {r}, table {want}, font {got}"] += 1
for k, n in sorted(c.items()):
    print(f"{k[0]}, {k[1]}: {n}")
print(ex.most_common(12))
