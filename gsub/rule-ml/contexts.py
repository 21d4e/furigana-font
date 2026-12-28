"""What each side of the network says about every context met in the texts: the input of table.py.

usage: contexts.py numbering.npz net.pt out.npz seen=places.npz:name ... new=places.npz:name ...
seen: places read by the font that will get the table, so how often it shows each reading there counts as well. new: contexts only.
For each side k: rows{k} (kanji, then 4 neighbours, nearest first), n{k} (how often), v{k} (24 scores: 0 = the favourite, -7 at most; times 16).
own, rule: the kanji and the font's reading at the places of "seen".
"""

import sys

import numpy as np
import torch
from network import LEVELS, W, load_net

numbering, model, out, *specs = sys.argv[1:]
torch.set_num_threads(3)
net, _ = load_net(numbering, model)
net.eval()
wins, own, rule = [], [], []
for s in specs:
    kind, spec = s.split("=")
    path, name = spec.rsplit(":", 1)
    f = np.load(path)
    wins.append(f[name + ".win"])
    if kind == "seen":
        own.append(wins[-1][:, W]), rule.append(f[name + ".rule"])
win, save = np.concatenate(wins), {"own": np.concatenate(own), "rule": np.concatenate(rule)}
del wins
win = win[(net.cand[:, 0].numpy() >= 0)[win[:, W]]]
for k, order in enumerate((np.arange(W - 1, -1, -1), np.arange(W + 1, 2 * W + 1))):
    rows = win[:, [W, *order]]
    key = np.zeros(len(rows), [("a", np.uint64), ("b", np.uint16)])  # five 16-bit numbers as two, to sort faster
    for j in range(4):
        key["a"] = key["a"] << np.uint64(16) | rows[:, j].astype(np.uint64)
    key["b"] = rows[:, 4]
    at = np.lexsort((key["b"], key["a"]))
    first = np.flatnonzero(np.r_[True, (np.diff(key["a"][at]) != 0) | (np.diff(key["b"][at].astype(np.int32)) != 0)])
    rows, n = rows[at[first]], np.diff(np.r_[first, len(at)])
    r, says = torch.from_numpy(rows).long(), []
    with torch.no_grad():
        for a in range(0, len(r), 16384):
            says.append(net.side(k, r[a : a + 16384, 0], r[a : a + 16384, 1:]).clamp(min=1 - LEVELS).mul(16).round().to(torch.int8))
    save |= {f"rows{k}": rows, f"n{k}": n.astype(np.int32), f"v{k}": torch.cat(says).numpy()}
    print(f"side {k}: {len(rows)} different contexts", flush=True)
np.savez(out, **save)
