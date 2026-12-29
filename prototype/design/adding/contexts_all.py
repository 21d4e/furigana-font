"""Every context of every kanji under a number of its own, not merged into states, with the networks' numbers for it.
usage: contexts_all.py gsub-folder numbering.npz count.pt,transformer.pt out.pkl out-numbers.npz places.npz:name ...    (ROW as in contexts.py)"""

import os
import pickle
import sys

gsub, numbering, models, out, numbers, *specs = sys.argv[1:]
sys.path.insert(0, os.path.join(gsub, "ml/common"))
import contexts as C  # before numpy: it sets the number of threads
import numpy as np

C.decisions = lambda *_: np.zeros((1, 1), np.int8)  # no merging: this part is not needed
C.T.merge = lambda D, w, o: (np.zeros(len(w), np.int64), np.zeros(1, np.int64))


def use(k, m, b, slots, contexts, vec, often, states, D):
    return contexts, [v.astype(np.float16) for v in vec], [w.astype(np.float32) for w in often]


d, M, bias, done = C.every_kanji(numbering, models, specs, use)
d["table"] = {k: (*(C.side_of(g, c, range(len(c))) for g, c in zip(d["groups"], c2)), [], *map(len, c2)) for k, (c2, _, _) in done.items()}
at = {}
for s in (0, 1):
    ks, n = list(done), 0
    first = np.full(len(d["cand"]), -1, np.int64)
    for k in ks:
        first[k], n = n, n + len(done[k][0][s])
    at |= {f"first{s}": first, f"v{s}": np.concatenate([done[k][1][s] for k in ks]), f"often{s}": np.concatenate([done[k][2][s] for k in ks])}
    print("left right".split()[s], n, "contexts", flush=True)
np.savez(numbers, M=M, bias=bias, **at)
pickle.dump(d, open(out, "wb"))
