"""Gives every context of every kanji a number of its own, not merged into states, and writes down the networks' numbers for it.

usage: number_contexts.py numbering.npz count.pt,transformer.pt contexts.pkl numbers.npz places.npz:name ...    (ROW as in ../common/contexts.py)
"""

import os
import pickle
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/../common")
import contexts as C  # before numpy: it sets the number of threads
import numpy as np

numbering, models, out, numbers, *specs = sys.argv[1:]
C.decisions = lambda *_: np.zeros((1, 1), np.int8)  # nothing is merged, so what the networks decide is not needed
C.T.merge = lambda D, w, o: (np.zeros(len(w), np.int64), np.zeros(1, np.int64))


def use(k, m, b, slots, contexts, vec, often, states, D):
    return contexts, [v.astype(np.float16) for v in vec], [w.astype(np.float32) for w in often]


d, M, bias, done = C.every_kanji(numbering, models, specs, use)
d["table"] = {k: (*(C.side_of(g, c, range(len(c))) for g, c in zip(d["groups"], both)), [], *map(len, both)) for k, (both, _, _) in done.items()}
at = {}
for s in (0, 1):
    first, n = np.full(len(d["cand"]), -1, np.int64), 0  # where the contexts of a kanji begin
    for k in done:
        first[k], n = n, n + len(done[k][0][s])
    at |= {f"first{s}": first, f"v{s}": np.concatenate([v[1][s] for v in done.values()]), f"often{s}": np.concatenate([v[2][s] for v in done.values()])}
    print(("left", "right")[s], n, "contexts", flush=True)
np.savez(numbers, M=M, bias=bias, **at)
pickle.dump(d, open(out, "wb"))
