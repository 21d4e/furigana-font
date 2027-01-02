"""Writes down where the counted readings say something else than the sum, and puts all a font needs into one file.

usage: exceptions.py contexts.pkl counts.npz,... whole.npz out.pkl [gain]

As in ../common/finish.py: a pair met T times, N times with reading j, to which the sum gives the chance p, shows j if (N + PRIOR p) / (T + PRIOR)
> SHOW. The kanji of ALWAYS (../../common/rules.py) show their likeliest reading whatever its chance.
gain: how many errors (no ruby counts a quarter) an exception must save in the counted texts.
"""

import os
import pickle
import sys
from collections import defaultdict

import numpy as np

ctx, counts, rounded, out, *rest = sys.argv[1:]
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE + p for p in ("/../common", "/../../rule-ml", "/../../common")]
import answers as A
from finish import WEIGHTS
from rules import ALWAYS

GAIN, PRIOR, SHOW, top = float(rest[0]) if rest else 1, 3, 0.75, 24
d, f = pickle.load(open(ctx, "rb")), dict(np.load(rounded))
c, weights = A.read_counts(counts, WEIGHTS)
key = np.concatenate([c[s + ".key"] for s in weights])
n = np.concatenate([c[s + ".n"] * w for s, w in weights.items()])
k, a, b, y = key >> 46, key >> 23 & (1 << 18) - 1, key >> 5 & (1 << 18) - 1, key & 31  # as count.py packs them
a, b = f["of0"][f["first0"][k] + a], f["of1"][f["first1"][k] + b]
key = ((k << 18 | a) << 18 | b) << 5 | y
key, inv = np.unique(key, return_inverse=True)
n = np.bincount(inv, n)
pair, row = np.unique(key >> 5, return_inverse=True)
N = np.zeros((len(pair), top + 1), np.float32)
N[row, key & 31] = n
k, a, b = pair >> 36, pair >> 18 & (1 << 18) - 1, pair & (1 << 18) - 1
s = f["code0"][a].astype(np.int64) + f["code1"][b]
o = np.sort(s, 1)
always = np.array([i + 2 for i, x in enumerate(d["chars"]) if x in ALWAYS], np.int64)
any_lead = np.isin(k, always)
said = np.where((o[:, -1] - o[:, -2] >= f["lead"]) | any_lead, f["slots"][k, s.argmax(1)], top)
p = np.exp((s - o[:, -1:]) * float(f["step"]))
p /= p.sum(1, keepdims=True)
T, post = N.sum(1), N.copy()
np.add.at(post, (np.arange(len(pair))[:, None], f["slots"][k]), PRIOR * p)
post[:, top] = 0
j = post.argmax(1)
best = np.where((post.max(1) > SHOW * (T + PRIOR)) | any_lead, j, top)
cost = lambda x: np.where(x == top, T / 4, T - N[np.arange(len(x)), x])  # noqa: E731
keep = (best != said) & (cost(said) - cost(best) >= GAIN)
f |= {"but": pair[keep], "say": best[keep], "always": always}

# the vectors that stand most often on each side of a kanji: the font starts from them
often = [defaultdict(lambda: defaultdict(int)) for _ in "LR"]
for name in ("newcc", "newwiki"):
    key, n = c[name + ".key"], c[name + ".n"]
    k = key >> 46
    for s, at in enumerate((key >> 23 & (1 << 18) - 1, key >> 5 & (1 << 18) - 1)):
        v = f[f"of{s}"][f[f"first{s}"][k] + at]
        both, inv = np.unique(k << 18 | v, return_inverse=True)
        for x, m in zip(both.tolist(), np.bincount(inv, n).tolist()):
            often[s][x >> 18][x & (1 << 18) - 1] += m
f["start"] = [{k: max(v, key=v.get) for k, v in side.items()} for side in often]
pickle.dump({"contexts": d, **f}, open(out, "wb"))
print(f"{len(pair):,} pairs met, {np.sum(best != said):,} say something else, {keep.sum():,} written out")
