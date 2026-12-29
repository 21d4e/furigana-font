"""Learns the scores of rare neighbours again, place by place.

learn.py learns from pairs of contexts. Contexts that do not name the character next to the kanji, only its group, stand for many characters, and
there the pairs are too coarse. So their scores learn once more, from every single place of the texts and from places with neighbours drawn at
random, where the networks answer. The scores of the contexts that do name the character stay as they are.

What is known of a pair of contexts from all the texts comes before the networks: fully if both contexts name the neighbours, else for up to PAIRS
places, because such pairs mix different words.

usage: refine.py contexts.pkl counts.npz,... scores.npz numbering.npz count.pt,transformer.pt out.npz epochs places.npz[:name]=weight ...
DRAWN: millions of places drawn; PRIOR: how many places the networks' answer counts for; POWER: a place met n times counts n ** POWER
"""

import os
import pickle
import sys
import time

ctx, counts, fitted, numbering, models, out, epochs, *specs = sys.argv[1:]
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE + p for p in ("/../common", "/../../rule-ml", "/../../common")]
import answers as A
import numpy as np
import torch
from finish import WEIGHTS
from train import W, load

EPOCHS = int(epochs)
DRAWN, PRIOR, PAIRS, SHRINK, RATE, POWER = (
    float(os.environ.get(k, v)) for k, v in (("DRAWN", 4), ("PRIOR", 3), ("PAIRS", 3), ("SHRINK", 0.0003), ("RATE", 0.1), ("POWER", 0.5))
)
torch.set_num_threads(int(os.environ.get("THREADS", 4)))
torch.manual_seed(0)
t0, rng = time.time(), np.random.default_rng(0)
say = lambda *x: print(f"{time.time() - t0:.0f}s:", *x, flush=True)  # noqa: E731
d, f = pickle.load(open(ctx, "rb")), np.load(fitted)
cand, top = d["cand"], d["cand"].shape[1]
slots, first = f["slots"], [f["first0"], f["first1"]]
R, many = slots.shape[1], len(cand)
nets = [load(p, torch.from_numpy(cand).long()) for p in models.split(",")]
known = np.zeros(many, bool)
known[list(d["table"])] = True

# ---- places: kanji, nearest and next on both sides; reading, how often
keys, ys, ns = [], [], []
for s in specs:
    path, weight = s.rsplit("=", 1)
    if ":" in path:
        win, y, _, _ = A.read_places(path)
        win, n = win.astype(np.uint64), np.ones(len(y), np.float32)
        x = [win[:, j] for j in (W, W - 1, W - 2, W + 1, W + 2)]
    else:
        k, sides, _, y, n = A.read_squeezed(path)
        x = [v.astype(np.uint64) for v in (k, *sides[0], *sides[1])]
    ok = known[x[0].astype(np.int64)]
    key = np.zeros(len(ok), np.uint64)
    place = np.cumsum(known) - 1  # 12 bits instead of 13, so that all fits into 64
    for v, room in zip((place[x[0].astype(np.int64)].astype(np.uint64), *x[1:]), (12, 13, 13, 13, 13)):
        key = key << np.uint64(room) | v
    keys.append(key[ok]), ys.append(np.asarray(y)[ok].astype(np.int8)), ns.append(np.asarray(n, np.float32)[ok] * float(weight))
key, y, n = map(np.concatenate, (keys, ys, ns))
del keys, ys, ns
o = np.lexsort((y, key))
key, y, n = key[o], y[o], n[o]
new = np.flatnonzero(np.r_[True, (key[1:] != key[:-1]) | (y[1:] != y[:-1])])
n = np.add.reduceat(n, new)
key, y = key[new], y[new]
start = np.r_[True, key[1:] != key[:-1]]
row = np.cumsum(start) - 1
key = key[start]
x = np.empty((len(key), 5), np.int16)
for j, at in enumerate((52, 39, 26, 13, 0)):
    x[:, j] = key >> np.uint64(at) & np.uint64((1 << (12 if j == 0 else 13)) - 1)
x[:, 0] = np.flatnonzero(known)[x[:, 0]]
which = np.full((many, top + 1), R - 1, np.int8)  # reading -> its place among the R; any other: the last one
for j in range(R - 1, -1, -1):
    ok = slots[:, j] < top
    which[np.flatnonzero(ok), slots[ok, j]] = j
N = np.zeros((len(x), R), np.float32)
np.add.at(N, (row, which[x[row, 0], y]), n)
del key, y, n, start, row
say(f"{len(x):,} different places, {N.sum():,.0f} in all")

# ---- places with a neighbour drawn at random
seen = [sum(np.bincount(x[:, j], minlength=many) for j in js) for js in ((1, 2), (3, 4))]
pick = x[rng.choice(len(x), int(DRAWN * 1e6))]
for s in (0, 1):
    w = np.sqrt(seen[s].astype(np.float64))
    w[:2] = 0
    w /= w.sum()
    m = rng.random(len(pick)) < 0.6
    pick[m, 1 + 2 * s] = rng.choice(many, m.sum(), p=w)
    m &= rng.random(len(pick)) < 0.5
    pick[m, 2 + 2 * s] = rng.choice(many, m.sum(), p=w)
met, x = len(x), np.concatenate([x, pick])

# ---- the networks' answers, for the R
have = np.arange(R) < np.minimum((cand >= 0).sum(1), R)[:, None]
said, last = np.empty((len(x), R), np.float16), torch.from_numpy(slots[:, -1] == top) & torch.from_numpy((cand >= 0).sum(1) > R)
sl = torch.from_numpy(np.minimum(slots, top - 1)).long()
with torch.no_grad():
    for a in range(0, len(x), 16384):
        q = torch.from_numpy(x[a : a + 16384]).long()
        far = [(q[:, j] > 0).long() for j in (2, 4)]
        w = torch.stack([far[0], far[0], q[:, 2], q[:, 1], q[:, 0], q[:, 3], q[:, 4], far[1], far[1]], 1)
        p = torch.softmax(sum(m(w) for m in nets) / len(nets), -1)
        r = p.gather(1, sl[q[:, 0]]) * torch.from_numpy(slots[x[a : a + 16384, 0]] < top)
        r[:, -1] = torch.where(last[q[:, 0]], (1 - r[:, :-1].sum(1)).clamp(min=0), r[:, -1])
        said[a : a + 16384] = r.numpy()
say("the networks' answers")

# ---- contexts, and whether they name the nearest character
states, names = np.empty((len(x), 2), np.int32), [np.zeros(len(f[p]), bool) for p in ("left", "right")]
for s in (0, 1):
    for k, v in d["table"].items():
        for a in v[s]["x1"].values():
            for b in np.atleast_1d(a):
                names[s][first[s][k] + b] = True
        for a in v[s]["x2"].values():
            names[s][first[s][k] + a] = True
    for k, v in d["table"].items():  # what stands for "nothing beside it"
        names[s][first[s][k] + np.atleast_1d(v[s]["own"])[0]] = True
    q = x[:, 0].astype(np.int64) << 26 | x[:, 1 + 2 * s].astype(np.int64) << 13 | x[:, 2 + 2 * s]
    q, of = np.unique(q, return_inverse=True)
    one = [first[s][k] + A.state(d["table"][k][s], d["groups"][s], a, b) for k, a, b in zip((q >> 26).tolist(), (q >> 13 & 8191).tolist(), (q & 8191).tolist())]
    states[:, s] = np.array(one, np.int32)[of]
    del q, of, one
say(f"contexts; the nearest character has none of its own in {[f'{(~names[s][states[:met, s]]).mean():.0%}' for s in (0, 1)]} of the places met")

# ---- what is known of a pair of contexts from all the texts: it comes before the networks, if both contexts name the nearest characters
c, weights = A.read_counts(counts, WEIGHTS)
key = np.concatenate([c[w + ".key"] for w in weights])
n = np.concatenate([c[w + ".n"] * m for w, m in weights.items()]).astype(np.float32)
del c
k, y = key >> 46, np.minimum(key & 31, top)
one = first[0][k] + (key >> 23 & (1 << 18) - 1) << 32 | first[1][k] + (key >> 5 & (1 << 18) - 1)
pair, of = np.unique(np.r_[one, states[:, 0].astype(np.int64) << 32 | states[:, 1]], return_inverse=True)
of, mine = of[: len(one)], of[len(one) :].astype(np.int32)
j = which[k, y].astype(np.int64)
all_of = np.bincount(of * R + j, n, minlength=len(pair) * R).reshape(-1, R).astype(np.float32)
del key, n, k, y, one, of, j
clear = names[0][pair >> 32] & names[1][pair & (1 << 32) - 1]
share = np.where(clear, 1, np.minimum(1, PAIRS / np.maximum(all_of.sum(1), 1e-9)))[:, None]  # other pairs are too mixed to count for more
for i in range(0, len(x), 1 << 20):
    m = mine[i : i + (1 << 20)]
    t = all_of[m] * share[m] + PRIOR * said[i : i + (1 << 20)].astype(np.float32)
    said[i : i + (1 << 20)] = t / np.maximum(t.sum(1, keepdims=True), 1e-9)
say(f"{len(pair):,} pairs, {clear.mean():.0%} of them of named characters")

P = [torch.from_numpy(f[p].astype(np.float32)).requires_grad_() for p in ("left", "right")]
base = torch.from_numpy(f["base"].copy())
opt = torch.optim.Adam(P, betas=(0.9, 0.99))
fixed = [torch.from_numpy(m) for m in names]  # contexts that name the nearest character do not learn
X, S, N, said, ok = (torch.from_numpy(v) for v in (x, states, N, said, have))


def scores(i):
    k, (a, b) = X[i, 0].long(), S[i].long().T
    left, right = P[0][a], P[1][b]
    return (left + right + base[k]).masked_fill(~ok[k], -1e9), left.square().sum(1) + right.square().sum(1)


BATCH = 65536
learn = torch.from_numpy(np.flatnonzero(~clear[mine]))  # elsewhere there is nothing to learn
steps, done = EPOCHS * (len(learn) // BATCH + 1), 0
for e in range(EPOCHS):
    total = mass = floor = 0
    for i in learn[torch.randperm(len(learn))].split(BATCH):
        for g in opt.param_groups:
            g["lr"] = RATE / 2 * max(0.02, 1 - done / steps)
        t = said[i].float() * PRIOR
        m = i < met
        t[m] += N[i[m]]
        w = t.sum(1)
        t /= w[:, None]
        w = w**POWER
        s, size = scores(i)
        loss = -(t * torch.log_softmax(s, 1).clamp(min=-30)).sum(1)
        opt.zero_grad(set_to_none=True)
        ((loss * w).sum() / w.sum() + SHRINK * size.mean()).backward()
        for p, m in zip(P, fixed):
            p.grad[m] = 0
        opt.step()
        done += 1
        floor += (torch.xlogy(t, t).sum(1) * w).sum().item()
        total, mass = total + (loss * w).sum().item(), mass + w.sum().item()
    say(f"epoch {e + 1}: {(total + floor) / mass:.4f} above the least possible")
np.savez(
    out,
    left=P[0].detach().numpy().astype(np.float16),
    right=P[1].detach().numpy().astype(np.float16),
    base=base.numpy(),
    first0=first[0],
    first1=first[1],
    slots=slots,
)
