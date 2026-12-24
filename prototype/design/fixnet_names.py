"""fixnet.py's networks on names whose real reading a dictionary gives (names no text it learned from had a rule for).

usage: fixnet_names.py font.ttf lut-data.npz names.json:start:end out.pt[=start.pt] ...      names whole: right / wrong / not all shown"""

import json
import os
import sys

import numpy as np
import torch
from torch.nn import functional as F

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from distill import is_han
from kana import canon
from other_text import reader

font, base, spec, *paths = sys.argv[1:]
sys.argv = sys.argv[:1]
from lutnet import HEAT, Lut, W  # noqa: E402
from zoo_nets import Net  # noqa: E402

torch.set_num_threads(1)
z = np.load(base)
cand, says = torch.from_numpy(z["cand"]).long(), [str(x)[1:] for x in z["kana"]]
TOP, pairs, chars = cand.shape[1], int(cand.max()) + 1, {str(c): i + 2 for i, c in enumerate(z["chars"])}
path, a, b = spec.split(":")
shape = reader(font)[0]
names = [n for n in json.load(open(path))[int(a) : int(b)] if None not in shape(n[0])]  # a kanji the typeface lacks is not the network's fault
base_said = [shape(n[0]) for n in names]


def judge(got, gold):
    if "?" in got:
        return 2
    return 0 if canon("".join(r.split("/")[0] for r in got if r != "~")) in {canon(r) for r in gold} else 1


line = lambda v: " / ".join(f"{np.mean(np.array(v) == k):.1%}" for k in range(3))  # noqa: E731
now = [judge(g, n[1]) for g, n in zip(base_said, names)]
print(f"{len(names)} names, right / wrong / not all shown\nthe font {line(now)}")
at = [(n, i) for n, x in enumerate(names) for i, c in enumerate(x[0]) if c in chars and is_han(c) and cand[chars[c], 0] >= 0]
win = torch.tensor([[chars.get(names[n][0][j], 1) if 0 <= j < len(names[n][0]) else 0 for j in range(i - W, i + W + 1)] for n, i in at])
for p in paths:
    d = torch.load(p)
    start = torch.load(d["start"].split(",")[0])
    net = Lut(len(cand), pairs, start["classes"], start["states"]) if "net" in start else Net(d["start"].rsplit("-", 1)[1][:-3], len(cand), pairs)
    net.load_state_dict(d["net"])
    net.eval()
    HEAT.update(tau=0.3)
    trust, said, sure = d["trust"]["weight"][:, 0], [], []
    c = cand[win[:, W]]
    rule = torch.tensor([next((j for j in range(TOP) if c[k, j] >= 0 and says[c[k, j]] == base_said[n][i]), TOP) for k, (n, i) in enumerate(at)])
    with torch.no_grad():
        for k in range(0, len(win), 8192):
            x, q, cc = win[k : k + 8192], rule[k : k + 8192], c[k : k + 8192]
            s = net(x, cc.clamp(min=0)).masked_fill(cc < 0, -1e9)
            r = q.clamp(max=TOP - 1)
            s = s + F.one_hot(r, TOP) * (trust[cc.gather(1, r[:, None]).clamp(min=0)[:, 0]] * (q < TOP))[:, None]
            v, j = F.softmax(s, -1).max(-1)
            said.append(cc.gather(1, j[:, None])[:, 0]), sure.append(v)
    said, sure = torch.cat(said).numpy(), torch.cat(sure).numpy()
    for t in (0.6, 0.7, 0.8, 0.9, 0.95):
        out = [list(g) for g in base_said]
        for (n, i), r, v in zip(at, said, sure):
            if v > t:
                out[n][i] = says[r]
        print(f"{os.path.basename(p)} > {t}: {line([judge(g, n[1]) for g, n in zip(out, names)])}", flush=True)
