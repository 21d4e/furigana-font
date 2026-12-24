"""Can the two sides of fixnet.py's SPLIT network be written as tables, the way rules are?

usage: side_table.py lut-data.npz places.npz other.npz split.pt cache.npz [delta:least ...]
What a side says depends on the kanji and up to 4 characters. For every context met in teaching text (the web sentences of places.npz and
all of lut-data.npz) the network is asked once. A shorter context says the mean of the longer ones below it. From the kanji outwards, a longer
context gets a row of its own only if it was met `least` times and some reading's score differs from the row above by `delta` steps or more
(scores: 8 whole numbers). The longest context with a row speaks; the two sides are added, with the trust in the rule's reading.
Rows = contexts, both sides. Nothing else of the network is left.
"""

import os
import sys

import numpy as np
import torch
from torch.nn import functional as F

base, places, other, model, cache, *grid = sys.argv[1:]
torch.set_num_threads(3)
W, STEP, LV = 4, 1.5, 8
z0, z, zo = np.load(base), np.load(places), np.load(other)
cand = torch.from_numpy(z0["cand"]).long()
TOP = cand.shape[1]
d = torch.load(model)
net, trust = d["net"], d["trust"]["weight"][:, 0]
P = np.uint64(0x9E3779B97F4A7C15)
ORDER = (np.arange(W - 1, -1, -1), np.arange(W + 1, 2 * W + 1))  # nearest first


def side(k, own, near):
    """network, side k: kanji and its 4 neighbours, nearest first -> score of each reading below the favourite, at most 7 steps"""
    out = []
    with torch.no_grad():
        for a in range(0, len(own), 16384):
            c, e = cand[own[a : a + 16384]], net["emb.weight"][near[a : a + 16384]]
            h = torch.zeros(len(c), net[f"u.{k}.weight"].shape[0])
            for j in range(W - 1, -1, -1):
                x = e[:, j] @ net[f"w.{k}.weight"].T + net[f"w.{k}.bias"] + h @ net[f"u.{k}.weight"].T
                g = torch.sigmoid(x)
                h = (torch.sigmoid(net["zeta"][k]) * (1 - g) + torch.sigmoid(net["nu"][k])) * torch.tanh(x) + g * h
            f = F.relu(h @ net[f"mix.{k}.weight"].T + net[f"mix.{k}.bias"] + net["emb.weight"][own[a : a + 16384]] @ net[f"own.{k}.weight"].T + net[f"own.{k}.bias"])
            q = c.clamp(min=0)
            s = ((net[f"out.{k}.weight"][q] @ f[:, :, None])[..., 0] + net["bias.weight"][q][..., 0] / 2).masked_fill(c < 0, -1e9)
            out.append(((s - s.max(-1, keepdim=True).values) / STEP).clamp(min=1 - LV).half())
    return torch.cat(out).numpy()


def keys(own, near):  # one number for each context length 0..4
    k = [own.astype(np.uint64) * P + np.uint64(1)]
    for j in range(W):
        k.append((k[-1] ^ (near[:, j].astype(np.uint64) + np.uint64(7))) * P + (k[-1] >> np.uint64(31)))
    return k


if not os.path.exists(cache):
    res = {}
    win = np.concatenate([z["train.win"], z0["train.win"]])
    for k in (0, 1):
        rows, n = np.unique(np.concatenate([win[:, W : W + 1], win[:, ORDER[k]]], 1), axis=0, return_counts=True)
        ok = cand[torch.from_numpy(rows[:, 0]).long(), 0].numpy() >= 0
        rows, n = rows[ok], n[ok]
        r = torch.from_numpy(rows).long()
        res.update({f"rows{k}": rows, f"n{k}": n, f"v{k}": side(k, r[:, 0], r[:, 1:])})
        print(f"side {k}: {len(rows)} different contexts", flush=True)
    np.savez(cache, **res)
c0 = np.load(cache)
trees = []
for k in (0, 1):
    rows, n, v, tree = c0[f"rows{k}"], c0[f"n{k}"].astype(np.float32), c0[f"v{k}"].astype(np.float32), []
    ks = keys(rows[:, 0], rows[:, 1:])
    for dep in range(W + 1):
        order = np.argsort(ks[dep], kind="stable")
        at = np.flatnonzero(np.r_[True, np.diff(ks[dep][order]) != 0])
        w = np.sqrt(n)[order]
        mean = np.add.reduceat(v[order] * w[:, None], at) / np.add.reduceat(w, at)[:, None]
        up = None if not dep else np.searchsorted(tree[-1][0], ks[dep - 1][order[at]])
        tree.append((ks[dep][order[at]], np.round(mean).astype(np.int8), np.add.reduceat(n[order], at), up))
    trees.append(tree)
print("contexts by length 0-4:", [[len(t[0]) for t in tree] for tree in trees], flush=True)

sets = [(n, v) for n in ("web", "news", "novels") for v in (0, 1)]
data = {s: [z[f"{s[0]}.{x}"][z[s[0] + ".view"] == s[1]] for x in ("win", "y", "rule")] for s in sets}
line = lambda y, r: f"{np.mean(r == y):.2%} / {np.mean((r != y) & (r != TOP)):.2%} / {np.mean(r == TOP):.2%}"  # noqa: E731


def decide(total, win, rule, t):
    q = cand[torch.from_numpy(win[:, W]).long()]
    r = torch.from_numpy(rule).long()
    s = torch.from_numpy(total).float() * STEP
    s = s.masked_fill(q < 0, -1e9)
    s = s + F.one_hot(r.clamp(max=TOP - 1), TOP) * (trust[q.gather(1, r.clamp(max=TOP - 1)[:, None]).clamp(min=0)[:, 0]] * (r < TOP))[:, None]
    p, j = F.softmax(s, -1).max(-1)
    return np.where(p.numpy() > t, j.numpy(), rule)


for s, (win, y, rule) in data.items():
    x = torch.from_numpy(win).long()
    full = sum(np.round(side(k, x[:, W], x[:, ORDER[k]]).astype(np.float32)) for k in (0, 1))
    print(f"{s[0]}, {('whole line', 'Chromium')[s[1]]}: the font {line(y, rule)} | same text to the rules {line(y, zo[s[0] + '.rule'][zo[s[0] + '.view'] == s[1]])}"
          f" | the network > 0.9 {line(y, decide(full, win, rule, 0.9))}", flush=True)
for spec in grid:
    delta, least = map(int, spec.split(":"))
    kept, size = [], []
    for tree in trees:
        said, levels = tree[0][1], [(tree[0][0], tree[0][1])]
        for key, v, n, up in tree[1:]:
            above = said[up]
            own = (n >= least) & (np.abs(v - above).max(1) >= delta)
            said = np.where(own[:, None], v, above)
            levels.append((key[own], v[own]))
        kept.append(levels)
        size.append([len(k) for k, _ in levels])
    print(f"delta {delta}, met {least}+: {sum(map(sum, size))} rows, by length {size}")
    for s, (win, y, rule) in data.items():
        total = 0
        for k in (0, 1):
            v = np.zeros((len(win), TOP), np.int8)
            for key, (own, says) in zip(keys(win[:, W], win[:, ORDER[k]]), kept[k]):
                at = np.searchsorted(own, key).clip(max=max(0, len(own) - 1))
                hit = own[at] == key if len(own) else np.zeros(len(key), bool)
                v[hit] = says[at[hit]]
            total = total + v.astype(np.float32)
        print(f"   {s[0] + (', Chromium' if s[1] else ', whole line'):22}" + " | ".join(f"> {t} {line(y, decide(total, win, rule, t))}" for t in (0.8, 0.9, 0.95)), flush=True)
