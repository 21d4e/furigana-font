"""Can a network that reads unseen names well be written down as ordinary rules?

usage: zoo_compile.py data.npz net.pt kind rules.pkl [t,t...]      net.pt: zoo_nets.py
The network is asked beforehand about a kanji and the ONE kanji beside it (left or right), the rest unknown; where it is surer than t, that is a
rule (kanji, neighbour) -> reading. The rules speak only where the table decides without naming a neighbour (or shows nothing).
"any pair" = every pair the test asks for; then only the N pairs likeliest from how often each kanji stands at that side of another in the
training words, which is what a font could hold.
"""

import pickle
import sys

import numpy as np
import torch
from torch.nn import functional as F

from distill import ANY, TEMPLATES
from zoo_nets import SETS, Net, W

path, net_path, kind, rules_path, *more = sys.argv[1:]
z = dict(np.load(path))
cand = torch.from_numpy(z["cand"]).long()
chars = ["", "\ufffd", *z["chars"]]
pair = {k: i for i, k in enumerate(z["kana"])}
HAN = np.array([bool(c) and ("一" <= c <= "鿿" or "㐀" <= c <= "䶿" or c == "々") for c in chars])
net = Net(kind, len(cand), int(cand.max()) + 1)
net.load_state_dict(torch.load(net_path))
net.eval()


def ask(win):
    got, sure = [], []
    with torch.no_grad():
        for k in range(0, len(win), 16384):
            x = torch.from_numpy(win[k : k + 16384].astype(np.int64))
            c = cand[x[:, W]]
            s, j = F.softmax(net(x, c.clamp(min=0)).masked_fill(c < 0, -1e9), -1).max(-1)
            got.append(c.gather(1, j[:, None])[:, 0])
            sure.append(s)
    return torch.cat(got).numpy(), torch.cat(sure).numpy()


def from_pairs(k, other, side):
    """the reading of k beside `other`, if the word ends there and if more unknown kanji follow agree; the lesser confidence"""
    out = []
    for fill in (0, 1):
        w = np.zeros((len(k), 2 * W + 1), int)
        w[:, W], w[:, W + side] = k, other
        w[:, W - side] = fill  # what is on the far side: nothing, or something unknown
        out.append(ask(w))
    (a, s), (b, t) = out
    return a, np.where(a == b, np.minimum(s, t), 0)


idx = {k: (rs[0][3], {(t, a, b): r for t, a, b, r in rs[1:]}) for k, rs in pickle.load(open(rules_path, "rb")).items()}


def table(win):
    """what the table shows (-1 nothing) and whether a rule that names a neighbour said so"""
    out, named = np.full(len(win), -1), np.zeros(len(win), bool)
    for i, w in enumerate(win):
        k = chars[w[W]]
        if k not in idx:
            continue
        got, rs = idx[k]
        for t in range(len(TEMPLATES) - 1, -1, -1):
            c, l, r = TEMPLATES[t]
            a, b = w[W - l : W], w[W + 1 : W + 1 + r]
            if (a == 0).any() or (b == 0).any() or c == "c" and not (HAN[a].all() and HAN[b].all()):
                continue
            key = (t, ANY * l, ANY * r) if c == "c" else (t, "".join(chars[x] for x in a), "".join(chars[x] for x in b))
            if key in rs:
                got, named[i] = rs[key], c == "s"
                break
        out[i] = -1 if got in (None, "?") else pair.get(k + got, -2)
    return out, named


# how often each kanji stands before / after another in the training words
tr, trv = z["train.win"], z["train.view"] == 0
tr = np.unique(tr[trv], axis=0)
freq = {s: np.bincount(tr[HAN[tr[:, W + s]], W], minlength=len(chars)).astype(float) for s in (-1, 1)}
rng = np.random.default_rng(0)
data = {}
for s, v in SETS:
    at = np.flatnonzero(z[f"{s}.view"] == v)
    at = np.sort(rng.permutation(at)[:30000])
    win, y = z[f"{s}.win"][at].astype(int), z[f"{s}.y"][at]
    shown, named = table(win)
    said = []
    for side in (-1, 1):
        a, sure = from_pairs(win[:, W], win[:, W + side], side)
        likely = freq[side][win[:, W]] * freq[-side][win[:, W + side]]
        said.append((a, np.where(HAN[win[:, W + side]], sure, 0), likely))
    full, full_sure = ask(win)
    beside = HAN[win[:, W - 1]] | HAN[win[:, W + 1]]
    data[s, v] = np.where(y < 0, -9, y), shown, named, said, full, np.where(beside, full_sure, 0)
print(f"{'right wrong, % (30,000 places)':34}" + "".join(f"{n + (' Chromium' if v else ''):>18}" for n, v in SETS))


def line(name, f):
    cells = []
    for s in SETS:
        y, a = data[s][0], f(*data[s][1:])
        cells.append(f"{100 * np.mean(a == y):.2f} {100 * np.mean((a != y) & (a != -1)):.2f}")
    print(f"{name:34}" + "".join(f"{c:>18}" for c in cells), flush=True)


def pairs(t, least=0):
    def f(shown, named, said, *_):
        (a, s, p), (b, u, q) = said
        s, u = np.where(p >= least, s, 0), np.where(q >= least, u, 0)
        return np.where(~named & (np.maximum(s, u) > t), np.where(s > u, a, b), shown)

    return f


line("table", lambda shown, *_: shown)
for t in map(float, (more[0] if more else "0.8,0.9,0.95").split(",")):
    line(f"network itself > {t}", lambda shown, named, said, full, sure: np.where(~named & (sure > t), full, shown))
    line(f"any pair > {t}", pairs(t))
    han = np.flatnonzero(HAN)
    grid = np.concatenate([np.outer(freq[s][han], freq[-s][han]).ravel() for s in (-1, 1)])
    for n in (100000, 300000, 1000000):
        least = np.partition(grid, -n)[-n]
        line(f"{n} likeliest pairs > {t}", pairs(t, least))
