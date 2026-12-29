"""More terms to add, for neighbours the font does not know beside this kanji: such a character is described by several codes, from coarse to
fine, and each code brings scores of its own, for it and for the character beyond it. The scores of the known contexts stay as fit.py left them.

usage: terms.py gsub-folder contexts.pkl counts.npz,... fitted.npz numbering.npz count.pt,transformer.pt out.npz near next [epochs] -- places.npz:name=weight ...
near, next: codes of the nearest character and of the one beyond it
DRAWN: millions of places with a neighbour drawn at random, answered by the networks; KEPT: folder for the places and the networks' answers

At the end, exceptions: pairs of contexts for which one fixed answer is better than the sums, over all places with this pair. Better: fewer errors,
no ruby counts a quarter; every pair has PRIOR more, answered as the networks do. How much each saves is written with it, to choose from."""

import os
import pickle
import sys
import time

gsub, ctx, counts, fitted, numbering, models, out, near, beyond, *rest = sys.argv[1:]
sys.path[:0] = [gsub + "/rule-ml", gsub + "/common", gsub + "/ml/common"]
import answers as A
import contexts as C
import numpy as np
import torch
from finish import WEIGHTS
from train import W, load

i = rest.index("--")
EPOCHS, specs = int(rest[0]) if i else 4, rest[i + 1 :]
CODES, SIZE = (int(near), int(beyond)), 64
DRAWN, PRIOR, SHRINK, RATE = (float(os.environ.get(k, v)) for k, v in (("DRAWN", 4), ("PRIOR", 3), ("SHRINK", 0.0003), ("RATE", 0.05)))
CUT = float(os.environ.get("CUT", 0.75))  # how sure a reading must be to be shown; the exceptions are chosen for it
PAIRS = float(os.environ.get("PAIRS", 3))
NEXT = os.environ.get("NEXT") == "1"  # codes for the next character also beside a known nearest one
POWER = float(os.environ.get("POWER", 0.5))  # a place met n times counts n ** POWER
torch.set_num_threads(int(os.environ.get("THREADS", 4)))
torch.manual_seed(0)
t0, rng = time.time(), np.random.default_rng(0)
say = lambda *x: print(f"{time.time() - t0:.0f}s:", *x, flush=True)  # noqa: E731
d, f = pickle.load(open(ctx, "rb")), np.load(fitted)
cand, top, kept = d["cand"], d["cand"].shape[1], os.environ["KEPT"]
os.makedirs(kept, exist_ok=True)
slots, first = f["slots"], [f["first0"], f["first1"]]
R, many = slots.shape[1], len(cand)
nets = [load(p, torch.from_numpy(cand).long()) for p in models.split(",")]
known = np.zeros(many, bool)
known[list(d["table"])] = True

# ---- places: kanji, nearest and next on both sides; reading, how often
if not os.path.exists(kept + "/places.npz"):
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
    np.savez(kept + "/places.npz", key=key[new], y=y[new], n=n)
z = np.load(kept + "/places.npz")
key, y, n = z["key"], z["y"], z["n"]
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
name = f"{kept}/said-{DRAWN:g}.npy"
if not os.path.exists(name):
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
    np.save(name, said)
said = np.load(name)
say("the networks' answers")

# ---- codes: each character -> coarse group, group of what is left, ...
codes = np.zeros((2, 2, max(1, *CODES), many), np.int64)
common = np.argsort(-np.bincount(x[:met, 0], minlength=many))[:24]
for s in (0, 1):
    use = np.flatnonzero(seen[s] > 0)
    use = use[use > 1]
    one = np.ones(len(use), np.int64)
    for pos in (0, 1):
        v = np.concatenate([C.vectors(nets, s, one * q, *((use, one) if pos == 0 else (one, use))) for q in common[:8]], 1).astype(np.float32)
        v -= v.mean(0)
        w = np.sqrt(seen[s][use].astype(np.float64))
        for c in range(CODES[pos]):
            m = v[rng.choice(len(v), SIZE - 2, False, w / w.sum())]
            for _ in range(20):
                to = ((m**2).sum(1)[None] - 2 * v @ m.T).argmin(1)
                for j in range(SIZE - 2):
                    if (to == j).any():
                        m[j] = np.average(v[to == j], 0, w[to == j])
            codes[s, pos, c, use], codes[s, pos, c, 1] = to + 2, 1
            v -= m[to]
say("codes")

# ---- contexts, and which characters they name
states, names = np.empty((len(x), 2), np.int32), [np.zeros((len(f[p]), 2), bool) for p in ("left", "right")]
for s in (0, 1):
    for k, v in d["table"].items():
        for a in v[s]["x1"].values():
            for b in np.atleast_1d(a):
                names[s][first[s][k] + b, 0] = True
        for a in v[s]["x2"].values():
            names[s][first[s][k] + a] = True
    for k, v in d["table"].items():  # what stands for "nothing beside it" names both
        names[s][first[s][k] + np.atleast_1d(v[s]["own"])[0]] = True
    if not NEXT:
        names[s][:, 1] |= names[s][:, 0]  # no codes for the next character if the nearest is known
    q = x[:, 0].astype(np.int64) << 26 | x[:, 1 + 2 * s].astype(np.int64) << 13 | x[:, 2 + 2 * s]
    q, of = np.unique(q, return_inverse=True)
    one = [first[s][k] + A.state(d["table"][k][s], d["groups"][s], a, b) for k, a, b in zip((q >> 26).tolist(), (q >> 13 & 8191).tolist(), (q & 8191).tolist())]
    states[:, s] = np.array(one, np.int32)[of]
    del q, of, one
say(f"contexts; the nearest character has none of its own in {[f'{(~names[s][states[:met, s], 0]).mean():.0%}' for s in (0, 1)]} of the places met")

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
every = np.bincount(of * (top + 1) + y, n, minlength=len(pair) * (top + 1)).reshape(-1, top + 1)[:, :top].astype(np.float32)  # not only the R
del key, n, k, y, one, of, j
mean, places = np.zeros((len(pair), R), np.float32), np.bincount(mine, minlength=len(pair)).astype(np.float32)
for j in range(R):
    mean[:, j] = np.bincount(mine, said[:, j].astype(np.float32), minlength=len(pair)) / np.maximum(places, 1)
clear = names[0][pair >> 32, 0] & names[1][pair & (1 << 32) - 1, 0]
share = np.where(clear, 1, np.minimum(1, PAIRS / np.maximum(all_of.sum(1), 1e-9)))[:, None]  # other pairs are too mixed to count for more
for i in range(0, len(x), 1 << 20):
    m = mine[i : i + (1 << 20)]
    t = all_of[m] * share[m] + PRIOR * said[i : i + (1 << 20)].astype(np.float32)
    said[i : i + (1 << 20)] = t / np.maximum(t.sum(1, keepdims=True), 1e-9)
say(f"{len(pair):,} pairs, {clear.mean():.0%} of them of named characters")

P = [torch.from_numpy(f[p].astype(np.float32)).requires_grad_() for p in ("left", "right")]
base = torch.from_numpy(f["base"].copy())
place = torch.from_numpy(np.cumsum(known) - 1)
T = {(s, pos, c): torch.zeros(int(known.sum()) * SIZE, R, requires_grad=True) for s in (0, 1) for pos in (0, 1) for c in range(CODES[pos])}
opt = torch.optim.Adam([{"params": P, "lr": RATE / 2, "top": RATE / 2}, {"params": list(T.values()), "lr": RATE, "top": RATE}], betas=(0.9, 0.99))
fixed = [torch.from_numpy(names[s_][:, 0]) for s_ in (0, 1)]  # contexts that name the nearest character do not learn
X, S, N, said, cd = torch.from_numpy(x), torch.from_numpy(states), torch.from_numpy(N), torch.from_numpy(said), torch.from_numpy(codes)
name, ok = [torch.from_numpy(v) for v in names], torch.from_numpy(have)


def scores(i):
    q = X[i].long()
    k, st = q[:, 0], S[i].long()
    s = P[0][st[:, 0]] + P[1][st[:, 1]] + base[k]
    size = sum(P[j][st[:, j]].square().sum(1) for j in (0, 1))
    for (e, pos, c), t in T.items():
        a = q[:, 1 + 2 * e + pos]
        y = t[place[k] * SIZE + cd[e, pos, c][a]] * (~name[e][st[:, e], pos] & (a > 0))[:, None]
        s, size = s + y, size + y.square().sum(1)
    return s.masked_fill(~ok[k], -1e9), size


BATCH = 65536
plain = names[0][pair >> 32, 1] & names[1][pair & (1 << 32) - 1, 1] & clear
learn = torch.from_numpy(np.flatnonzero(~plain[mine]))  # places where the codes speak
steps, done = EPOCHS * (len(learn) // BATCH + 1), 0
for e in range(EPOCHS):
    total = mass = floor = 0
    for i in learn[torch.randperm(len(learn))].split(BATCH):
        for g in opt.param_groups:
            g["lr"] = g["top"] * max(0.02, 1 - done / steps)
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
with torch.no_grad():
    n, says = [], []
    for i in torch.arange(met).split(1 << 18):
        p, j = torch.softmax(scores(i)[0], 1).max(1)
        says.append(torch.where((p > CUT) & (torch.from_numpy(slots)[X[i, 0].long(), j] < top), j, R))
    says = torch.cat(says).numpy()
N, of = N[:met].numpy(), mine[:met]
mass, count = N.sum(1), len(pair)
met_mass, total = np.bincount(of, mass, count), all_of.sum(1)
lost = np.where(says == R, mass / 4, mass - N[np.arange(met), np.minimum(says, R - 1)])
now = np.bincount(of, lost, count) / np.maximum(met_mass, 1e-9)  # by place
k = np.searchsorted(np.sort(first[0][known]), pair >> 32, side="right") - 1
k = np.flatnonzero(known)[np.argsort(first[0][known])][k]
mean = mean * (slots[k] < top)
for j in range(R):  # the networks count once for the pair, not at each of its places
    every[np.arange(count), np.minimum(slots[k, j], top - 1)] += PRIOR * mean[:, j]
cost = np.concatenate([1 - every / np.maximum(total + PRIOR, 1e-9)[:, None], np.full((count, 1), 0.25, np.float32)], 1)
with torch.no_grad():  # no codes here: the sum is the same at every place, met in x or not
    q = np.flatnonzero(plain)
    p, j = torch.softmax((P[0][pair[q] >> 32] + P[1][pair[q] & (1 << 32) - 1] + base[k[q]]).masked_fill(~ok[k[q]], -1e9), 1).max(1)
    g = np.where(p.numpy() > CUT, slots[k[q], j.numpy()], top)
now[q] = cost[q, g]
best = cost.argmin(1)
save = np.where((met_mass > 0) | plain, now - cost.min(1), 0) * total
use = save > 0.5
say(f"exceptions that save more than 1, 3, 10, 30: {[int((save > g).sum()) for g in (1, 3, 10, 30)]} of {len(pair):,} pairs")
np.savez(out, left=P[0].detach().numpy().astype(np.float16), right=P[1].detach().numpy().astype(np.float16), base=base.detach().numpy(), first0=first[0], first1=first[1],
         slots=slots, codes=codes, many=np.array(CODES), place=np.where(known, np.cumsum(known) - 1, -1), names0=names[0], names1=names[1],
         but=pair[use], say=best[use], save=save[use].astype(np.float32),
         **{f"t{s}{pos}{c}": t.detach().numpy().astype(np.float16) for (s, pos, c), t in T.items()})  # fmt: skip
