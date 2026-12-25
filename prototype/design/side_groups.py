"""Do groups of alike characters make the tables of a sidenet.py network smaller, or better where a context was never met? Tables only, no font.

usage: side_groups.py lut-data.npz net.pt cache.npz groups price[,price...] mend,fill name=places.npz:prefix ... names=names.pkl
cache.npz: side_cache.py. groups: how many (0 = none). A side's context can be, from the least to the most special, for 1 to 4 characters:
all as groups; the nearest as itself and the others as groups; all as themselves. The most special row that fits speaks (longer first).
Groups: characters after which the network's state is alike (k-means, each side its own).
A row is kept if it brings the table nearer to the network by more than `price` (nats, summed over the contexts below it, each weighing the
square root of how often it was met; environment NAMES: names count for more). Nothing is merged afterwards, so a font would need somewhat fewer rows.
"""

import os
import pickle
import sys
import time
from concurrent.futures import ProcessPoolExecutor

os.environ["OMP_NUM_THREADS"] = "1"  # more would hang the forked processes
import numpy as np
import torch

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from sidenet import LEVELS, STEP, W, change, judge, load_net

torch.set_num_threads(1)

DEPTH, MIX = int(os.environ.get("DEPTH", W)), os.environ.get("MIX", "1") == "1"  # characters on each side; whether to have the middle kind
P = np.uint64(0x9E3779B97F4A7C15)
ORDER = (np.arange(W - 1, -1, -1), np.arange(W + 1, 2 * W + 1))  # nearest first


def groups_of(net, k, many, seen):
    """character -> group; 0 (nothing there) and 1 (unknown) stay alone"""
    with torch.no_grad():
        e = net.emb.weight
        a = net.w[k](e)
        g = torch.sigmoid(a)
        h = (torch.sigmoid(net.zeta[k]) * (1 - g) + torch.sigmoid(net.nu[k])) * torch.tanh(a)
        x = (h @ net.mix[k].weight.T).numpy()
    w = np.sqrt(seen.astype(np.float64))
    use = np.flatnonzero(seen > 0)
    use = use[use > 1]
    x, w, rng = x[use], w[use], np.random.default_rng(0)
    c = x[rng.choice(len(x), many, False, w / w.sum())]
    for _ in range(25):
        d = (x**2).sum(1)[:, None] + (c**2).sum(1)[None] - 2 * x @ c.T
        to = d.argmin(1)
        for j in range(many):
            m = to == j
            c[j] = np.average(x[m], 0, w[m]) if m.any() else x[(d.min(1) * w).argmax()]
    out = np.ones(len(seen), np.int64)
    out[0], out[use] = 0, to + 2
    return out


def levels(own, near, g):
    """keys of one context at every level, from the least special on"""
    def key(cols, tag):
        k = own.astype(np.uint64) * P + np.uint64(tag)
        for c in cols:
            k = (k ^ (c.astype(np.uint64) + np.uint64(7))) * P + (k >> np.uint64(31))
        return k

    x = [near[:, j] for j in range(W)]
    out = [key([], 0)]
    for d in range(1, DEPTH + 1):
        if g is not None:
            q = [g[c] for c in x[:d]]
            out.append(key(q, 10 + d))
            if d > 1 and MIX:
                out.append(key([x[0], *q[1:]], 20 + d))
        out.append(key(x[:d], 30 + d))
    return out


def fit(k):
    c = np.load(CACHE)
    rows, n, v = c[f"rows{k}"], c[f"n{k}"], c[f"v{k}"][:, :-1]
    seen = np.bincount(rows[:, 1], n, minlength=len(NET.cand)) + np.bincount(rows[:, 2], n, minlength=len(NET.cand))
    g = groups_of(NET, k, MANY, seen) if MANY else None
    w = np.sqrt(n.astype(np.float32))
    if os.environ.get("NAMES"):  # weight,places.npz:prefix,...: contexts met in names count for more
        times, *files = os.environ["NAMES"].split(",")
        met = [np.load(f.split(":")[0])[f.split(":")[1] + ".win"][:, [W, *ORDER[k]]] for f in files]
        whole = lambda r: ((r[:, 0].astype(np.uint64) << np.uint64(13) | r[:, 1].astype(np.uint64)) * P ^ (r[:, 2].astype(np.uint64) << np.uint64(26) | r[:, 3].astype(np.uint64) << np.uint64(13) | r[:, 4].astype(np.uint64))) * P  # noqa: E731
        w[np.isin(whole(rows), np.unique(whole(np.concatenate(met))))] *= float(times)
    p = np.exp(v.astype(np.float32) * (STEP / 16))
    p[NET.cand[rows[:, 0]].numpy() < 0] = 0
    p /= p.sum(1, keepdims=True)
    ks, res = levels(rows[:, 0], rows[:, 1:], g), {}
    sorts = []
    for key in ks:
        o = np.argsort(key, kind="stable")
        at = np.flatnonzero(np.r_[True, np.diff(key[o]) != 0])
        sorts.append((o, at, key[o[at]]))
    for price in PRICES:
        held, cur = [], np.zeros_like(p)  # cur: log chance the table gives now
        level, place = np.zeros(len(p), np.int8), np.zeros(len(p), np.int64)  # which row speaks for a context
        for lv, (o, at, name) in enumerate(sorts):
            wo = w[o]
            mass = np.add.reduceat(p[o] * wo[:, None], at)
            total = np.add.reduceat(wo, at)[:, None]
            odds = np.log(np.maximum(mass / total, 1e-9)) / STEP
            odds = np.maximum(odds - odds.max(1, keepdims=True), 1 - LEVELS).round()
            q = odds * STEP
            q -= np.log(np.exp(q).sum(1, keepdims=True))
            now = np.add.reduceat((p[o] * cur[o]).sum(1) * wo, at)
            gain = (mass * q).sum(1) - now
            keep = np.ones(len(at), bool) if lv == 0 else gain > price
            held.append([name[keep], odds[keep].astype(np.int8), o[at[keep]]])  # the last: a context it stands for
            size = np.diff(np.r_[at, len(o)])
            m = np.repeat(keep, size)
            cur[o[m]] = np.repeat(q[keep], size[keep], axis=0)
            level[o[m]], place[o[m]] = lv, np.repeat(np.arange(keep.sum()), size[keep])
        for lv, h in enumerate(held):
            m = level == lv
            h.append(np.bincount(place[m], n[m], minlength=len(h[0])).astype(np.float32))
        res[price] = held
    return g, res


def say(k, g, held, win):
    ks = levels(win[:, W], win[:, ORDER[k]], g)
    out, how = np.zeros((len(win), NET.cand.shape[1]), np.float32), np.zeros(len(win), int)
    for lv, (key, (names, odds, *_)) in enumerate(zip(ks, held)):
        o = np.argsort(names)
        at = np.minimum(np.searchsorted(names, key, sorter=o), max(0, len(names) - 1))
        hit = names[o[at]] == key if len(names) else np.zeros(len(key), bool)
        out[hit], how[hit] = odds[o[at[hit]]], lv
    return out, how


if __name__ == "__main__":
    base, model, CACHE, MANY, PRICES, ts, *tests = sys.argv[1:]
    MANY, PRICES, ts, t0 = int(MANY), [float(x) for x in PRICES.split(",")], tuple(map(float, ts.split(","))), time.time()
    NET, z = load_net(base, model)
    cand, kana, top = z["cand"], [str(x)[1:] for x in z["kana"]], z["cand"].shape[1]
    trust = NET.trust.weight[:, 0].detach().numpy()
    with ProcessPoolExecutor(2) as pool:
        made = list(pool.map(fit, (0, 1)))
    names = []
    for t in tests:
        name, spec = t.split("=")
        if spec.endswith(".pkl"):
            d = pickle.load(open(spec, "rb"))
            names.append((name, np.array([x for n in d for x in n[4]]), np.array([x for n in d for x in n[5]]), d))
        else:
            path, prefix = spec.split(":")
            f = np.load(path)
            for v, title in enumerate(("line", "Chromium")):
                at = np.flatnonzero((f[prefix + ".view"] == v) & (f[prefix + ".y"] >= 0))[:60000]
                names.append((f"{name} {title}", f[prefix + ".win"][at], f[prefix + ".rule"][at].astype(int), f[prefix + ".y"][at]))
    for price in PRICES:
        rows = [sum(len(h[0]) for h in m[1][price][1:]) for m in made]
        cells = []
        for name, win, rule, y in names:
            s = sum(say(k, made[k][0], made[k][1][price], win)[0] for k in (0, 1)) * STEP
            c = cand[win[:, W]]
            r = np.minimum(rule, top - 1)
            s[np.arange(len(s)), r] += np.where(rule < top, trust[np.maximum(c[np.arange(len(c)), r], 0)], 0)
            s[c < 0] = -1e9
            s = np.exp(s - s.max(1, keepdims=True))
            g = change(rule, s.argmax(1), s.max(1) / s.sum(1), ts, top)
            q = judge(y, g, kana, cand) if isinstance(y, list) else [(g == y).mean(), ((g != y) & (g != top)).mean()]
            cells.append(f"{name} {q[0]:.2%} / {q[1]:.2%}")
        by = [sum(len(m[1][price][lv][0]) for m in made) for lv in range(len(made[0][1][price]))]
        print(f"groups {MANY}, price {price:g}: {sum(rows):,} rows {by}\n     " + "  ".join(cells), flush=True)
    print(f"{time.time() - t0:.0f}s")
