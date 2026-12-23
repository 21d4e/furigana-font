"""Which answers of runnet.py's tables go into the font: (kanji, left state, right state) met in the learning texts, surer than t.

usage: runnet_rules.py tables.npz t out.npz texts.jsonl ...       out.npz: the same tables, every other answer struck out
"""

import sys

import numpy as np

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from distill import is_han, load
from runnet import Tables

path, t, out, *texts = sys.argv[1:]
net, met, runs = Tables(path), set(), set()
for p in texts:
    for text, _ in load(p):
        a = 0
        for i in range(len(text) + 1):
            if i == len(text) or not is_han(text[i]):
                if i - a > 1:
                    runs.add(text[a:i])
                a = i + 1
for run in runs:
    for c, (l, r) in zip(run, net.ends(run)):
        met.add((net.id.get(c, 1), l, r))
z = dict(np.load(path))
keep = np.zeros(z["answer"].shape, bool)
keep[tuple(np.array(sorted(met)).T)] = True
keep &= z["sure"] > float(t)
z["answer"] = np.where(keep, z["answer"], -1)
z["sure"] = np.where(keep, z["sure"], 0)
np.savez_compressed(out, **z)
print(f"{len(runs)} runs, {len(met)} combinations met, {int((keep & (z['answer'] >= 0)).sum())} answers kept")
