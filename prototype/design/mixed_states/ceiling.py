"""How much could the two networks add to the rules if a font could run them? On the dev texts: the networks' reading is taken where they are
surer than a threshold (one where the rules show a reading, one where they show none), else the rules' stays; and rubies the networks doubt
are left out.  usage: ceiling.py numbering.npz count.pt,transformer.pt places.npz:name ...      GSUB: the folder gsub"""

import os
import sys

import numpy as np
import torch

G = os.environ.get("GSUB", "gsub")
sys.path[:0] = [G + "/ml", G + "/rule-ml", G + "/common"]
from places import read_places
from train import load

numbering, models, *specs = sys.argv[1:]
torch.set_num_threads(int(os.environ.get("THREADS", 2)))
cand = torch.from_numpy(np.load(numbering)["cand"]).long()
nets, top = [load(p, cand) for p in models.split(",")], cand.shape[1]
D = []
for s in specs:
    win, y, rule, view = read_places(s)
    P = []
    with torch.no_grad():
        for k in range(0, len(win), 16384):
            x = torch.from_numpy(win[k : k + 16384].astype(np.int64))
            P.append(torch.softmax(sum(n(x) for n in nets) / len(nets), -1).numpy())
    P = np.concatenate(P)
    D.append((s, P.argmax(1), P.max(1), np.where(rule < top, P[np.arange(len(P)), np.minimum(rule, top - 1)], 1), y, rule, view))


def show(title, f):
    cells, loss = [], 0
    for _, j, p, q, y, r, view in D:
        g = f(j, p, q, r)
        for v in (0, 1):
            m = view == v
            w, b = np.mean((g != y)[m] & (g != top)[m]), np.mean((g == top)[m])
            cells.append(f"{w:.2%} / {b:.2%}")
            loss += (w + b / 4) / 2 / len(D)
    print(f"{title:34} {loss:.3%}  " + "   ".join(cells), flush=True)


show("rules", lambda j, p, q, r: r)
show("networks alone, 0.75", lambda j, p, q, r: np.where(p > 0.75, j, top))
for a in (0.6, 0.75, 0.85, 0.92):
    for b in (0.75, 0.85):
        show(f"over a reading {a}, over none {b}", lambda j, p, q, r: np.where(p > np.where(r == top, b, a), j, r))  # noqa: B023
for h in (0.02, 0.05, 0.1, 0.2):
    show(f"0.75, 0.75, left out below {h}", lambda j, p, q, r: np.where(p > 0.75, j, np.where(q < h, top, r)))  # noqa: B023
