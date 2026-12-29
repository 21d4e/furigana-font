"""Which contexts share a state is learnt from how the texts read: contexts move between states until the table (left state, right state) -> reading
explains the counted readings best.

usage: fit.py contexts.pkl counts.npz states.npz        (the first two are made by states.py, which also uses the third)

This is vector quantization with readings for distances: a state stands for the contexts nearest to it, and near means that they are read alike.
The two sides take turns, ROUNDS times: with the states of the other side held, every context goes to the state under which its own readings are
likeliest. It starts from the states of ../count-transformer, cut into up to MOST a side. To the counted readings comes what the networks expect,
NET times: that speaks where the texts are silent. Every state also counts SMOOTH places read as the kanji is read on the whole, so a state
with little to say is given up; more = fewer states, a smaller font."""

import os
import pickle
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, HERE + "/../common"]
import contexts as C  # before numpy: it sets the number of threads
import numpy as np
from finish import WEIGHTS, A
from states import split_key

ROUNDS, MOST = 8, 120
NET, SMOOTH = (float(os.environ.get(k, v)) for k, v in (("NET", 3), ("SMOOTH", 20)))


def cut(states, often):
    """states of many contexts are cut: their heaviest context leaves, again and again, while there are fewer than MOST"""
    states, size, order = states.copy(), np.bincount(states), np.argsort(-often)
    top = np.full(len(size), -1)  # the heaviest context of each state stays
    for x in order[::-1]:
        top[states[x]] = x
    n = len(size)
    for x in order:
        if n >= MOST:
            break
        if top[states[x]] != x and size[states[x]] > 1 and often[x] > 3:
            size[states[x]] -= 1
            states[x], n = n, n + 1
            size, top = np.append(size, 1), np.append(top, x)
    return states


def fit(cells, p, states):
    """cells: (left context, right context, reading, how often); p: what the networks expect, (left, right, reading)
    -> the states, the log chance of all readings at the start and at the end"""
    st, before = list(states), None
    prior = np.bincount(cells[2], cells[3], p.shape[2]) + p.sum((0, 1)) + 1e-3
    prior = (prior / prior.sum() * SMOOTH).astype(np.float32)
    for _ in range(ROUNDS):
        moved = 0
        for s in (0, 1):
            other, rows = st[1 - s], np.arange(p.shape[s])
            on = np.zeros((int(other.max()) + 1, len(other)), np.float32)
            on[other, np.arange(len(other))] = 1
            mine = np.einsum("lry,tr->lty" if s == 0 else "rly,tr->lty", p, on, optimize=True)  # context, state of the other side, reading
            np.add.at(mine, (cells[s], other[cells[1 - s]], cells[2]), cells[3])
            table = np.zeros((int(st[s].max()) + 1, *mine.shape[1:]), np.float32)
            np.add.at(table, st[s], mine)
            table += prior
            log = np.log(table / table.sum(-1, keepdims=True)).reshape(len(table), -1)
            likely = mine.reshape(len(rows), -1) @ log.T
            now = likely[rows, st[s]]
            before = now.sum() if before is None else before
            best, after = likely.argmax(1), likely.max(1).sum()
            go = likely[rows, best] > now
            moved += go.sum()
            st[s] = np.unique(np.where(go, best, st[s]), return_inverse=True)[1].reshape(-1)
        if not moved:
            break
    return st, before, after


def main(path, counts, out):
    t0, d = time.time(), pickle.load(open(path, "rb"))
    c, weights = A.read_counts(counts, WEIGHTS)
    weights = {s: w for s, w in weights.items() if s + ".key" in c}
    n = np.concatenate([c[s + ".n"] * w for s, w in weights.items()])
    key, inv = np.unique(np.concatenate([c[s + ".key"] for s in weights]), return_inverse=True)
    n = np.bincount(inv, n).astype(np.float32)
    kanji, first = np.unique(split_key(key)[0], return_index=True)
    at = {int(k): slice(a, b) for k, a, b in zip(kanji, first, [*first[1:], len(key)])}
    del c, inv
    ctx = d["contexts"]
    order = sorted((k for k in ctx if k in at), key=lambda k: -len(ctx[k][0][0]) * len(ctx[k][0][1]))

    def one(k):
        _, vec, often, states = ctx[k]
        slots = np.flatnonzero(d["cand"][k] >= 0)
        _, _, left, right, y = split_key(key[at[k]])
        a, b = (v.astype(np.float32) for v in vec)
        m, bias = d["M"][d["cand"][k][slots]], d["bias"][d["cand"][k][slots]]
        p = np.empty((len(a), len(b), len(slots)), np.float32)
        for i in range(0, len(a), 64):
            p[i : i + 64] = np.exp(C.log_chance(m, bias, a[i : i + 64], b)) * (often[0][i : i + 64, None] * often[1][None])[..., None] * NET
        start = [cut(s, w * f) for s, w, f in zip(states, often, (1, often[0].sum()))]
        return fit((left, right, np.searchsorted(slots, y).clip(max=len(slots) - 1), n[at[k]]), p, start)

    PARTS = 128
    job = lambda i: [(k, one(k)) for k in order[i::PARTS]]  # noqa: E731
    done = [x for part in C.forked(job, PARTS) for x in part]
    np.savez(out, **{f"{k}.{s}": v[0][s].astype(np.int16) for k, v in done for s in (0, 1)})
    print(f"{time.time() - t0:.0f}s: log chance {sum(v[1] for _, v in done):,.0f} -> {sum(v[2] for _, v in done):,.0f}", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
