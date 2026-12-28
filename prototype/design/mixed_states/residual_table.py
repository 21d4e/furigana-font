"""The networks of residual.py as states and answers: gsub/ml/to_table.py, but every decision also depends on what the rules read.

usage: residual_table.py numbering.npz a.pt,b.pt out.pkl name=places.npz:name ...      ROW: as in to_table.py. PROCS: processes
context=places.npz:name: only for the characters around a kanji, where it is not known what the rules read
The number a network adds for a reading of the rules is one more column of its last weights, switched on by a context of the other side. So a
context is judged beside the commonest pairs of (other context, reading of the rules). out.pkl: "said" has the rows kanji, reading of the rules,
left, right, slot; "expected" counts places with that reading of the rules."""

import os

os.environ["OMP_NUM_THREADS"] = os.environ["OPENBLAS_NUM_THREADS"] = "1"
import pickle
import sys
import time

import numpy as np
import torch

G = os.environ.get("GSUB", "gsub")
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), G + "/ml", G + "/rule-ml", G + "/common"]
import table as T
import to_table as B
from forked import forked
from residual import load

T.MAXS, ROW, MOST, B.OTHERS = 120, float(os.environ.get("ROW", 1)), 3, 8  # MOST: readings of the rules looked at for one kanji
B.ROW = ROW


def main(numbering, models, out, *specs):
    t0, z = time.time(), np.load(numbering)
    torch.set_num_threads(4)
    cand, kana = z["cand"], [str(x)[1:] for x in z["kana"]]
    top, both = cand.shape[1], [load(p, torch.from_numpy(cand).long()) for p in models.split(",")]
    nets = [x.net for x in both]
    M = np.concatenate([n.out.weight.detach().numpy() for n in nets], 1) / len(nets)
    bias = sum(n.bias.weight.detach().numpy()[:, 0] for n in nets) / len(nets)
    told = sum(x.told.weight.detach().numpy() for x in both) / len(both)
    wins, shown = [], np.zeros((len(cand), top + 2))
    for s in specs:
        path, name = s.split("=")[1].rsplit(":", 1)
        f = np.load(path)
        w, r = f[name + ".win"], f[name + ".rule"]
        ok = cand[w[:, 4], 0] >= 0
        wins.append(w[ok])
        if not s.startswith("context="):
            np.add.at(shown, (w[ok][:, 4], r[ok]), 1)
    sides = [B.side_rows(wins, k) for k in (0, 1)]
    del wins
    count = lambda x, n: np.bincount(x, n, minlength=len(cand))  # noqa: E731
    common = np.argsort(-count(sides[0][0][:, 0], sides[0][1]))[:24]
    groups = [B.group(nets, k, count(r[:, 1], n) + count(r[:, 2], n), common) for k, (r, n) in enumerate(sides)]
    torch.set_num_threads(1)
    at = [dict(zip(*(x.tolist() for x in np.unique(r[:, 0], return_index=True)))) for r, _ in sides]
    end = [dict(zip(a, [*list(a.values())[1:], len(r)])) for a, (r, _) in zip(at, sides)]
    order = sorted(set(at[0]) & set(at[1]), key=lambda k: -(end[0][k] - at[0][k]) * (end[1][k] - at[1][k]))
    print(f"{time.time() - t0:.0f}s, {[len(r) for r, _ in sides]} contexts met", flush=True)

    def one(k):
        slots, P = np.flatnonzero(cand[k] >= 0), shown[k] / max(1, shown[k].sum())
        R = np.argsort(-P, kind="stable")[:MOST]
        R = R[P[R] > 0.01]
        if not len(R):
            return None
        P, nr = np.sqrt(P[R]) / np.sqrt(P[R]).sum(), len(R)  # square roots: the readings the rules rarely show are the ones to correct
        q = cand[k][slots]
        m, b, add = np.concatenate([M[q], told[q][:, R]], 1), bias[q], told[q][:, R]
        zero, eye = lambda v: np.concatenate([v, np.zeros((len(v), nr), np.float32)], 1), np.eye(nr, dtype=np.float32)  # noqa: E731
        rows, n, V = [], [], []
        for s, (r, c) in enumerate(sides):
            x = slice(at[s][k], end[s][k])
            rows.append(r[x]), n.append(c[x]), V.append(zero(B.vectors(nets, s, *r[x].T)))
        kept = []
        for s in (0, 1):
            o = np.argsort(-n[1 - s], kind="stable")[: B.OTHERS]
            share, O = np.sqrt(n[1 - s][o].astype(np.float32)), np.repeat(V[1 - s][o], nr, 0)
            O[:, -nr:] = np.tile(eye, (len(o), 1))
            kept.append(B.keep_rows(m, b, rows[s], n[s], V[s], O, np.outer(share / share.sum(), P).ravel().astype(np.float32), groups[s]))
        (cl, Al, wl), (cr, Ar, wr) = kept

        def scores(a, c):
            return np.maximum(Al[a : a + 64, None, :-nr] + Ar[None, c : c + 1024, :-nr], 0) @ m[:, :-nr].T + b

        def chance_of(s, r):
            s = s + add[:, r]
            s = np.exp(s - s.max(-1, keepdims=True))
            return s / s.sum(-1, keepdims=True)

        D = np.empty((nr, len(Al), len(Ar)), np.int8)
        for a in range(0, len(Al), 64):
            for c in range(0, len(Ar), 1024):
                s = scores(a, c)
                for r in range(nr):
                    p = chance_of(s, r)
                    j, v = p.argmax(-1), p.max(-1)
                    D[r, a : a + 64, c : c + 1024] = np.where(v > B.SURE, slots[j], np.where(v > B.FAIR, slots[j] + 32, T.KEEP))
        if (D == T.KEEP).all():
            return None
        often = n[0].sum()
        wl, wr = np.maximum(wl, 0.1), np.maximum(wr, 0.1)
        wl, wr = wl / wl.sum() * often, wr / wr.sum()
        flat = lambda x: x.transpose(1, 0, 2).reshape(x.shape[1], -1)  # noqa: E731
        left, stand = T.merge(flat(D), wl, np.outer(P, wr).ravel())
        D = D[:, stand]
        right, stand = T.merge(flat(D.transpose(0, 2, 1)), wr * often, np.outer(P, np.bincount(left, wl) / often).ravel())
        D = D[:, :, stand]
        gone = [(D == T.KEEP).all((0, 2)), (D == T.KEEP).all((0, 1))]
        num = [np.cumsum(~g) for g in gone]
        left, right = (np.where(g[x], 0, u[x]) for g, u, x in zip(gone, num, (left, right)))
        size = int(num[0][-1]) + 1, int(num[1][-1]) + 1
        chance, weight = np.zeros((nr, *size, len(slots)), np.float32), np.outer(np.bincount(left, wl, size[0]), np.bincount(right, wr, size[1]))
        to = np.zeros((len(Ar), size[1]), np.float32)
        to[np.arange(len(Ar)), right] = wr
        for a in range(0, len(Al), 64):
            s = np.concatenate([scores(a, c) for c in range(0, len(Ar), 1024)], 1)
            for r in range(nr):
                np.add.at(chance[r], left[a : a + 64], np.einsum("acs,cr->ars", chance_of(s, r), to, optimize=True) * wl[a : a + 64, None, None])
        chance /= np.maximum(weight, 1e-9)[None, :, :, None]
        j, v = chance.argmax(-1), chance.max(-1)
        r, x, y = np.nonzero((v > B.FAIR) & (weight > 0.03))
        said = np.stack([np.full(len(x), k), R[r], x, y, slots[j[r, x, y]]], 1).astype(np.int32), v[r, x, y], weight[x, y].astype(np.float32)
        out2 = []
        for ctx, states, g in zip((cl, cr), (left, right), groups):
            levels = [{} for _ in range(5)]
            for (lv, c), x in zip(ctx, states):
                levels[lv][c] = int(x)
            out2.append(T.shape(g, levels))
        return (*out2, [], *size), said

    PARTS = 64
    job = lambda n: [(k, v) for k in order[n::PARTS] if (v := one(k))]  # noqa: E731
    done = sorted((x for part in forked(job, PARTS) for x in part), key=lambda x: x[0])
    table = {k: v for k, (v, _) in done}
    d = {"table": table, "cand": cand, "kana": kana, "chars": [str(x) for x in z["chars"]], "groups": groups, "told": True,
         "said": [np.concatenate([said[i] for _, (_, said) in done]) for i in range(3)],
         "often": [np.bincount(g[r[:, 1]], n) for g, (r, n) in zip(groups, sides)]}  # fmt: skip
    pickle.dump(d, open(out, "wb"))
    print(f"{time.time() - t0:.0f}s: {len(table)} kanji, {sum(len(v[s][p]) for v in table.values() for s in (0, 1) for p in ('g1', 'x1', 'g2', 'x2')):,} contexts, "
          f"{len(d['said'][0]):,} answers, at most {max(max(v[3:]) for v in table.values())} states on a side")  # fmt: skip


if __name__ == "__main__":
    main(*sys.argv[1:])
