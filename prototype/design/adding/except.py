"""Pairs of contexts whose counted readings say something else than the sum: written out as exceptions.
usage: except.py gsub-folder contexts.pkl counts.npz,... rounded.npz out.npz [gain]

As in finish.py: a pair met T times, N times with reading j, to which the sum gives the chance p, shows j if (N + PRIOR p) / (T + PRIOR) > 0.75.
gain: how many errors (no ruby counts a quarter) an exception must save in the counted texts"""

import pickle
import sys

import numpy as np

gsub, ctx, counts, rounded, out, *rest = sys.argv[1:]
sys.path[:0] = [gsub + "/rule-ml", gsub + "/common", gsub + "/ml/common"]
import answers as A
from finish import WEIGHTS

GAIN, PRIOR, SHOW, top = float(rest[0]) if rest else 1, 3, 0.75, 24
f = dict(np.load(rounded))
c, weights = A.read_counts(counts, WEIGHTS)
key = np.concatenate([c[s + ".key"] for s in weights])
n = np.concatenate([c[s + ".n"] * w for s, w in weights.items()])
k, a, b, y = key >> 46, key >> 23 & (1 << 18) - 1, key >> 5 & (1 << 18) - 1, key & 31  # answers.py count, with the room of count_all.py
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
said = np.where(o[:, -1] - o[:, -2] >= f["lead"], f["slots"][k, s.argmax(1)], top)
p = np.exp((s - o[:, -1:]) * float(f["step"]))
p /= p.sum(1, keepdims=True)
T, post = N.sum(1), N.copy()
np.add.at(post, (np.arange(len(pair))[:, None], f["slots"][k]), PRIOR * p)
post[:, top] = 0
j = post.argmax(1)
best = np.where(post.max(1) > SHOW * (T + PRIOR), j, top)
cost = lambda x: np.where(x == top, T / 4, T - N[np.arange(len(x)), x])  # noqa: E731
keep = (best != said) & (cost(said) - cost(best) >= GAIN)
f |= {"but": pair[keep], "say": best[keep]}
np.savez(out, **f)
print(f"{len(pair):,} pairs met, {np.sum(best != said):,} say something else, {keep.sum():,} written out")
