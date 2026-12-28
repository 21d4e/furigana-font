"""The states themselves are learnt from how the texts read: contexts move between states so that the table (left state, right state) -> reading
explains the counted readings best. usage: fit.py ctx.pkl counts.npz out.npz        (both of lab.py; out.npz: for lab.py table)

Two sides in turn, ROUNDS times: with the states of the other side held, every context goes to the state under which its own counts are likeliest
(k-means with log chances for distances). To the counts comes what the networks expect, NET times: that speaks where the texts are silent.
START: now (today's states) | more (up to MOST states: the heaviest contexts of the largest states get their own). STAY: nats a move must gain."""

import os

os.environ["OMP_NUM_THREADS"] = os.environ["OPENBLAS_NUM_THREADS"] = "1"
import pickle
import sys
import time

import numpy as np

G = os.environ["GSUB"]
sys.path[:0] = [G + "/ml", G + "/rule-ml", G + "/common"]
import answers as A
import finish as F
from forked import forked
from lab import BITS
from to_table import log_chance

E = lambda k, v: float(os.environ.get(k, v))  # noqa: E731
ROUNDS, NET, STAY, MOST, SMOOTH = int(E("ROUNDS", 8)), E("NET", 0.1), E("STAY", 0), int(E("MOST", 120)), E("SMOOTH", 1)
START = os.environ.get("START", "now")
# how much a context's readings are trusted: counts are of words seen again and again, so many alike count less than they are
POWER = E("POWER", 1)


def split(st, w, most):
    """states of many contexts are cut: their heaviest context leaves, again and again"""
    st = st.copy()
    size, mass = np.bincount(st), np.bincount(st, w)
    order = np.argsort(-w)
    top = np.full(len(size), -1)
    for x in order[::-1]:
        top[st[x]] = x
    n = len(size)
    for x in order:
        if n >= most:
            break
        if top[st[x]] != x and size[st[x]] > 1 and w[x] > 3:
            size[st[x]] -= 1
            st[x], n = n, n + 1
            size, top = np.append(size, 1), np.append(top, x)
    return st


def fit(counts, p, st, many):
    """counts: (left context, right context, reading (after those under other readings of the rules), how often); many: readings;
    p: what the networks expect, (left, right, the same)"""
    st = [x.copy() for x in st]
    prior = np.bincount(counts[2], counts[3], p.shape[2]) + p.sum((0, 1)) + 1e-3
    prior = prior / prior.sum() * SMOOTH
    before = None
    for _ in range(ROUNDS):
        moved = 0
        for s in (0, 1):
            other, size = st[1 - s], (int(st[s].max()) + 1, int(st[1 - s].max()) + 1)
            rows = p.shape[s]
            on = np.zeros((size[1], p.shape[1 - s]), np.float32)
            on[other, np.arange(len(other))] = 1
            mine = np.einsum("lry,tr->lty" if s == 0 else "rly,tr->lty", p, on, optimize=True)
            np.add.at(mine, (counts[s], other[counts[1 - s]], counts[2]), counts[3])
            C = np.zeros((size[0], *mine.shape[1:]), np.float32)
            np.add.at(C, st[s], mine)
            C += prior.astype(np.float32)
            C = C.reshape(*C.shape[:2], -1, many)  # chances under each reading of the rules
            Q = np.log(C / C.sum(-1, keepdims=True)).reshape(size[0], -1)
            likely = mine.reshape(rows, -1) @ Q.T
            if before is None:
                before = likely[np.arange(rows), st[s]].sum()
            best = likely.argmax(1)
            go = likely[np.arange(rows), best] > likely[np.arange(rows), st[s]] + STAY
            moved += go.sum()
            st[s] = np.unique(np.where(go, best, st[s]), return_inverse=True)[1].reshape(-1)
            after = likely.max(1).sum()
        if not moved:
            break
    return st, before, after


def main(ctx, counts, out):
    t0, d = time.time(), pickle.load(open(ctx, "rb"))
    c, weights = A.read_counts(counts, F.WEIGHTS)
    weights |= {k: float(v) for k, v in (x.split("=") for x in os.environ.get("WEIGH", "").split(",") if x)}
    weights = {s: w for s, w in weights.items() if s + ".key" in c}
    key = np.concatenate([c[s + ".key"] for s in weights])
    n = np.concatenate([c[s + ".n"] * w for s, w in weights.items()])
    room, (key, inv) = (1 << BITS) - 1, np.unique(key, return_inverse=True)
    n = np.bincount(inv, n).astype(np.float32)
    kanji = key >> (10 + 2 * BITS)
    at = {int(k): (int(a), int(b)) for k, a, b in zip(*(lambda u, i: (u, i, np.append(i[1:], len(kanji))))(*np.unique(kanji, return_index=True)))}
    del c, inv
    order = sorted((k for k in d["ctx"] if k in at), key=lambda k: -len(d["ctx"][k][0][0]) * len(d["ctx"][k][0][1]))

    def one(k):
        _, vec, w, st = d["ctx"][k]
        slots = np.flatnonzero(d["cand"][k] >= 0)
        x, m = slice(*at[k]), d["M"][d["cand"][k][slots]]
        y = np.searchsorted(slots, key[x] & 31).clip(max=len(slots) - 1)
        rule, y2 = np.unique(key[x] >> (5 + 2 * BITS) & 31, return_inverse=True)  # what the rules read; all the same where there are none
        cells = key[x] >> (5 + BITS) & room, key[x] >> 5 & room, y2 * len(slots) + y, n[x] ** POWER
        a, b = (v.astype(np.float32) for v in vec)
        p = np.empty((len(a), len(b), len(slots)), np.float32)
        for i in range(0, len(a), 64):
            p[i : i + 64] = np.exp(log_chance(m, d["bias"][d["cand"][k][slots]], a[i : i + 64], b)) * (w[0][i : i + 64, None] * w[1][None])[..., None] * NET
        if len(rule) > 1:  # the networks do not see what the rules say: their guess counts for each as often as it is met
            p = (p[:, :, None] * (np.bincount(y2, n[x]) / n[x].sum()).astype(np.float32)[:, None]).reshape(*p.shape[:2], -1)
        if START == "more":
            st = [split(s, v * f, MOST) for s, v, f in zip(st, w, (1, w[0].sum()))]
        return fit(cells, p, st, len(slots))

    PARTS = 128
    job = lambda i: [(k, one(k)) for k in order[i::PARTS]]  # noqa: E731
    done = [x for part in forked(job, PARTS) for x in part]
    np.savez(out, **{f"{k}.{s}": v[0][s].astype(np.int16) for k, v in done for s in (0, 1)})
    print(f"{time.time() - t0:.0f}s: log chance {sum(v[1] for _, v in done):,.0f} -> {sum(v[2] for _, v in done):,.0f}", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
