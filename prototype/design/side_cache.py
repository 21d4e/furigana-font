"""What each side of a sidenet.py network says about every context met in teaching text: the input of side_rules.py.
usage: side_cache.py lut-data.npz net.pt out.npz seen=places.npz:prefix ... new=places.npz:prefix ...
seen: places read by the font that will get the table; how often each reading is shown there counts as well. new: contexts only.
v: 24 scores (0 = the favourite, -7 at most) and, last, how far to trust the rule here (-4 .. 3), in steps, times 16."""

import sys

import numpy as np
import torch

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sidenet import LEVELS, W, load_net

base, model, out, *specs = sys.argv[1:]
torch.set_num_threads(3)
net, z = load_net(base, model)
net.eval()
wins, own, rule = [z["train.win"]], [], []
for s in specs:
    kind, spec = s.split("=")
    path, prefix = spec.split(":")
    f = np.load(path)
    wins.append(f[prefix + ".win"])
    if kind == "seen":
        own.append(wins[-1][:, W]), rule.append(f[prefix + ".rule"])
win, res = np.concatenate(wins), {"own": np.concatenate(own), "rule": np.concatenate(rule)}
has = net.cand[:, 0].numpy() >= 0
win = win[has[win[:, W]]]
for k, order in enumerate((np.arange(W - 1, -1, -1), np.arange(W + 1, 2 * W + 1))):
    rows = win[:, [W, *order]]
    key = np.zeros(len(rows), [("a", np.uint64), ("b", np.uint16)])  # 5 numbers below 2^15 -> two, to sort faster
    for j in range(4):
        key["a"] = key["a"] << np.uint64(16) | rows[:, j].astype(np.uint64)
    key["b"] = rows[:, 4]
    at = np.lexsort((key["b"], key["a"]))
    new = np.r_[True, (np.diff(key["a"][at]) != 0) | (np.diff(key["b"][at].astype(np.int32)) != 0)]
    first = np.flatnonzero(new)
    rows, n = rows[at[first]], np.diff(np.r_[first, len(at)])
    r, vs = torch.from_numpy(rows).long(), []
    with torch.no_grad():
        for a in range(0, len(r), 16384):
            s, t = net.side(k, r[a : a + 16384, 0], r[a : a + 16384, 1:])
            vs.append(torch.cat([s.clamp(min=1 - LEVELS), t.clamp(-4, 3)[:, None]], 1).mul(16).round().to(torch.int8))
    res.update({f"rows{k}": rows, f"n{k}": n.astype(np.int32), f"v{k}": torch.cat(vs).numpy()})
    print(f"side {k}: {len(rows)} different contexts", flush=True)
np.savez(out, **res)
