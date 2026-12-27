"""gsub/rnn/answers.py for count_table.py's tables, with the network's sureness as the vote it brings.
usage: finish.py table.pkl counts.npz out.json running=places.npz:name ... [test=places.npz:name ...]      PRIOR SHOW UNMET: settings

A pair of states has been met T times, N times with reading j; the network gives j the chance p. The vote: (N + PRIOR p) / (T + PRIOR).
A reading is shown if its vote is above SHOW. Pairs never met: the network alone, if UNMET places or more were to be expected.
answers.py let the network's answer count as PRIOR places whether it was sure or not."""

import os
import pickle
import sys
from collections import defaultdict

os.environ["ALONE"] = "1"
sys.path[:0] = ["gsub/rnn", "gsub/common"]
import answers as A
import numpy as np

PRIOR, SHOW, UNMET = (float(os.environ.get(k, v)) for k, v in (("PRIOR", 6), ("SHOW", 0.75), ("UNMET", 1)))


def choose(d, c):
    top = d["cand"].shape[1]
    keys = np.concatenate([c[s + ".key"] for s in A.WEIGHTS])
    n = np.concatenate([c[s + ".n"] * w for s, w in A.WEIGHTS.items()])
    keys, inv = np.unique(keys, return_inverse=True)
    n, y = np.bincount(inv, n), (keys & 31).astype(int)
    cells = keys >> 5
    (rows, sure, expected) = d["said"]
    net = ((rows[:, 0].astype(np.int64) << 5 | top) << 7 | rows[:, 1]) << 7 | rows[:, 2]
    every = np.unique(np.concatenate([cells, net]))
    N, T = np.zeros((len(every), top), np.float32), np.zeros(len(every), np.float32)
    at = np.searchsorted(every, cells)
    N[at, y] = n
    T += np.bincount(at, n, len(every)).astype(np.float32)
    at = np.searchsorted(every, net)
    N[at, rows[:, 3]] += PRIOR * sure
    met = T > 0
    often = np.zeros(len(every), np.float32)
    often[at] = expected
    j = N.argmax(1)
    keep = (N[np.arange(len(j)), j] > SHOW * (T + PRIOR)) & (met | (often >= UNMET))
    out = defaultdict(list)
    for x, r in zip(every[keep].tolist(), j[keep].tolist()):
        out[x >> 19].append((top, x >> 7 & 127, x & 127, r))
    print(f"{(keep & met).sum()} answers for pairs met, {(keep & ~met).sum()} for others")
    return {k: (v[0], v[1], out[k], *v[3:]) for k, v in d["table"].items() if k in out}


if __name__ == "__main__":
    path, counts, out, *rest = sys.argv[1:]
    d = pickle.load(open(path, "rb"))
    with np.load(counts) as c:
        d["table"] = choose(d, {k: c[k] for k in c.files})
    d["table"] = {k: A.tidy(v, d["groups"]) for k, v in d["table"].items()}
    A.quiet(d, [x.split("=")[1] for x in rest if x.startswith("running=")])
    A.export(d, out)
    A.score(d, [x for x in rest if not x.startswith("running=")])
