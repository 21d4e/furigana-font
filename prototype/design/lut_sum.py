"""Several table networks (lutnet.py) whose scores are added, the scores being small whole numbers, so that the adding is a table too.

usage: lut_sum.py data.npz levels[,levels...] net.pt ...      levels: how many values a score can have (0 = real numbers)
Each network gives every reading of the kanji a score: 0 for its favourite, down to levels-1 for the hopeless (one step = 0.7 in log
probability). The sums choose. Right / wrong when as many readings are shown as the rule table shows, the clearest first.
"""

import sys

import numpy as np
import torch
from torch.nn import functional as F

path, levels, *nets = sys.argv[1:]
sys.argv = sys.argv[:1]
from lutnet import Lut, W  # noqa: E402

torch.set_num_threads(1)
z = np.load(path)
cand = torch.from_numpy(z["cand"]).long()
SETS = [("web", 0), ("web", 1), ("unseen-words", 0)]
data = {}
for n, v in SETS:
    at = np.flatnonzero(z[n + ".view"] == v)
    at = at[:: max(1, len(at) // 30000)]
    data[n, v] = [z[f"{n}.{k}"][at] for k in ("win", "y", "rule")]


def scores(p):
    d = torch.load(p)
    net = Lut(len(cand), int(cand.max()) + 1, d["classes"], d["states"])
    net.load_state_dict(d["net"])
    net.eval()
    out = {}
    with torch.no_grad():
        for s, (win, _, _) in data.items():
            got = []
            for k in range(0, len(win), 8192):
                x = torch.from_numpy(win[k : k + 8192]).long()
                c = cand[x[:, W]]
                got.append(F.log_softmax(net(x, c.clamp(min=0)).masked_fill(c < 0, -1e9), -1))
            out[s] = torch.cat(got).clamp(min=-50)
    return out


each = [scores(p) for p in nets]
say = lambda y, a: f"{np.mean(a == y):7.2%} {np.mean((a != y) & (a != -1)):6.2%}"  # noqa: E731
print("right / wrong".ljust(38) + "".join(f"{n + (', Chromium' if v else ''):>18}" for n, v in SETS))
print("rule table".ljust(38) + "".join(f"{say(np.where(y < 0, -9, y), r):>18}" for _, y, r in data.values()))
for lv in map(int, levels.split(",")):
    for m in range(1, len(nets) + 1):
        cells = []
        for s, (win, y, rule) in data.items():
            total = sum((e[s] if not lv else -torch.clamp(torch.round((e[s].max(-1, keepdim=True).values - e[s]) / 0.7), max=lv - 1)) for e in each[:m])
            total = total + 1e-3 * each[0][s]  # equal sums: the first network's order
            top = total.topk(2, -1)
            got = cand[torch.from_numpy(win[:, W]).long()].gather(1, top.indices[:, :1])[:, 0].numpy()
            sure = (top.values[:, 0] - top.values[:, 1]).numpy()
            cut = np.quantile(sure, 1 - np.mean(rule != -1))
            cells.append(say(np.where(y < 0, -9, y), np.where(sure > cut, got, -1)))
        print(f"{m} network{'s' if m > 1 else ' '}, {f'{lv} levels' if lv else 'real numbers'}".ljust(38) + "".join(f"{c:>18}" for c in cells), flush=True)
