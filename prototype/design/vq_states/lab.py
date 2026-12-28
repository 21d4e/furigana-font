"""A bench for one question: which contexts should share a state? Everything else is as in gsub/ml (claude/gsub-rules, 254ed1a).

usage: lab.py contexts numbering.npz net.pt[,net.pt] ctx.pkl places.npz:name ...    the contexts to_table.py keeps, with the networks' numbers and today's states
       lab.py count ctx.pkl out.npz name=places.npz:name|squeezed.npz ...           how each pair of contexts reads (answers.py count, a state for every context)
       lab.py table ctx.pkl counts.npz states.npz|now|alone out                     -> out.pkl, out.npz for finish.py. alone: every context its own state (at most 127)
GSUB: the folder gsub of that branch."""

import os

os.environ["OMP_NUM_THREADS"] = os.environ["OPENBLAS_NUM_THREADS"] = "1"
import pickle
import sys
import time

import numpy as np

G = os.environ["GSUB"]
sys.path[:0] = [G + "/ml", G + "/rule-ml", G + "/common"]
import answers as A
import merge as T

BITS = 12  # of a context's number


def start(numbering, models, specs):
    import to_table as X

    X.ROW = float(os.environ.get("ROW", X.ROW))
    import torch

    z = np.load(numbering)
    cand = z["cand"]
    torch.set_num_threads(4)
    nets = [X.load(p, torch.from_numpy(cand).long()) for p in models.split(",")]
    M = np.concatenate([n.out.weight.detach().numpy() for n in nets], 1) / len(nets)
    bias = sum(n.bias.weight.detach().numpy()[:, 0] for n in nets) / len(nets)
    wins = []
    for s in specs:
        path, name = s.rsplit(":", 1)
        w = np.load(path)[name + ".win"]
        wins.append(w[cand[w[:, X.W], 0] >= 0])
    sides = [X.side_rows(wins, k) for k in (0, 1)]
    return X, z, cand, nets, M, bias, sides


def contexts(numbering, models, out, *specs):
    import torch
    from forked import forked

    t0 = time.time()
    X, z, cand, nets, M, bias, sides = start(numbering, models, specs)
    count = lambda x, n: np.bincount(x, n, minlength=len(cand))  # noqa: E731
    common = np.argsort(-count(sides[0][0][:, 0], sides[0][1]))[:24]
    groups = [X.group(nets, k, count(r[:, 1], n) + count(r[:, 2], n), common) for k, (r, n) in enumerate(sides)]
    torch.set_num_threads(1)
    at = [dict(zip(*(x.tolist() for x in np.unique(r[:, 0], return_index=True)))) for r, _ in sides]
    end = [dict(zip(a, [*list(a.values())[1:], len(r)])) for a, (r, _) in zip(at, sides)]
    order = sorted(set(at[0]) & set(at[1]), key=lambda k: -(end[0][k] - at[0][k]) * (end[1][k] - at[1][k]))

    def one(k):
        slots = np.flatnonzero(cand[k] >= 0)
        m, b = M[cand[k][slots]], bias[cand[k][slots]]
        rows, n, V = [], [], []
        for s, (r, c) in enumerate(sides):
            x = slice(at[s][k], end[s][k])
            rows.append(r[x]), n.append(c[x]), V.append(X.vectors(nets, s, *r[x].T))
        kept = []
        for s in (0, 1):
            o = np.argsort(-n[1 - s], kind="stable")[: X.OTHERS]
            share = np.sqrt(n[1 - s][o].astype(np.float32))
            kept.append(X.keep_rows(m, b, rows[s], n[s], V[s], V[1 - s][o], share / share.sum(), groups[s]))
        (cl, a, wl), (cr, c, wr) = kept
        D = np.empty((len(a), len(c)), np.int8)
        for i in range(0, len(a), 64):
            for e in range(0, len(c), 1024):
                p = X.log_chance(m, b, a[i : i + 64], c[e : e + 1024])
                j, v = p.argmax(-1), p.max(-1)
                D[i : i + 64, e : e + 1024] = np.where(v > np.log(X.SURE), slots[j], np.where(v > np.log(X.FAIR), slots[j] + 32, T.KEEP))
        if (D == T.KEEP).all():
            return None
        often = n[0].sum()
        wl, wr = np.maximum(wl, 0.1), np.maximum(wr, 0.1)
        wl, wr = wl / wl.sum() * often, wr / wr.sum()
        left, stand = T.merge(D, wl, wr)
        right, _ = T.merge(D[stand].T, wr * often, np.bincount(left, wl) / often)
        return (cl, cr), (a.astype(np.float16), c.astype(np.float16)), (wl, wr), (left, right)

    job = lambda n: [(k, v) for k in order[n::64] if (v := one(k))]  # noqa: E731
    done = dict(sorted((x for part in forked(job, 64) for x in part), key=lambda x: x[0]))
    pickle.dump({"ctx": done, "M": M, "bias": bias, "cand": cand, "kana": [str(x)[1:] for x in z["kana"]], "chars": [str(x) for x in z["chars"]], "groups": groups,
                 "often": [np.bincount(g[r[:, 1]], n) for g, (r, n) in zip(groups, sides)]}, open(out, "wb"))  # fmt: skip
    size = [np.array([len(v[0][s]) for v in done.values()]) for s in (0, 1)]
    print(f"{time.time() - t0:.0f}s: {len(done)} kanji, contexts {[int(x.sum()) for x in size]}, most {[int(x.max()) for x in size]}; "
          f"states {[sum(int(v[3][s].max()) + 1 for v in done.values()) for s in (0, 1)]}", flush=True)  # fmt: skip


def sides_of(groups, ctx, states):
    levels = [{} for _ in range(5)]
    for (lv, c), x in zip(ctx, states):
        levels[lv][c] = int(x)
    return T.shape(groups, levels)


def count(path, out, *specs):
    d = pickle.load(open(path, "rb"))
    A.BASE = np.array([1 << 13, 1 << 5, 1 << BITS, 1 << BITS, 1 << 5], np.int64)
    os.environ.setdefault("ALONE", "1")  # ALONE= (empty): the rules' reading is counted too, for the mixed font
    d["table"] = {k: tuple(sides_of(g, c, range(len(c))) for g, c in zip(d["groups"], v[0])) for k, v in d["ctx"].items()}
    A.count(d, out, list(specs))


def table(path, counts, states, out):
    """the states given -> what to_table.py and answers.py count would have written for them"""
    import to_table as X
    from forked import forked

    t0, d = time.time(), pickle.load(open(path, "rb"))
    given = None if states in ("now", "alone") else dict(np.load(states).items())  # all at once: forked processes cannot share an open file
    M, bias, cand = d["M"], d["bias"], d["cand"]
    order = sorted(d["ctx"], key=lambda k: -len(d["ctx"][k][0][0]) * len(d["ctx"][k][0][1]))

    def one(k):
        ctx, vec, (wl, wr), now = d["ctx"][k]
        a, c = (v.astype(np.float32) for v in vec)
        if states == "alone":
            now = [np.minimum(np.argsort(np.argsort(-w)), 126) for w in (wl, wr)]
        elif given is not None and f"{k}.0" in given:
            now = [given[f"{k}.{s}"] for s in (0, 1)]
        left, right = (np.unique(x, return_inverse=True)[1].reshape(-1) for x in now)
        slots = np.flatnonzero(cand[k] >= 0)
        m, b = M[cand[k][slots]], bias[cand[k][slots]]
        size = int(left.max()) + 1, int(right.max()) + 1
        assert max(size) <= 127
        chance, weight = np.zeros((*size, len(slots)), np.float32), np.outer(np.bincount(left, wl), np.bincount(right, wr))
        to = np.zeros((len(c), size[1]), np.float32)
        to[np.arange(len(c)), right] = wr
        for i in range(0, len(a), 64):
            np.add.at(chance, left[i : i + 64], np.einsum("acs,cr->ars", np.exp(X.log_chance(m, b, a[i : i + 64], c)), to, optimize=True) * wl[i : i + 64, None, None])
        chance /= np.maximum(weight, 1e-9)[:, :, None]
        j, v = chance.argmax(-1), chance.max(-1)
        x, y = np.nonzero((v > X.FAIR) & (weight > 0) | (weight > 0.1))
        said = np.stack([np.full(len(x), k), x, y, slots[j[x, y]]], 1).astype(np.int32), v[x, y], weight[x, y]
        return (left, right), size, said

    job = lambda n: [(k, one(k)) for k in order[n::64]]  # noqa: E731
    done = dict(sorted((x for part in forked(job, 64) for x in part), key=lambda x: x[0]))
    to = np.zeros((2, len(cand), 1 << BITS), np.int64)
    for k, (st, _, _) in done.items():
        for s in (0, 1):
            to[s, k, : len(st[s])] = st[s]
    save, z = {}, np.load(counts)
    room = (1 << BITS) - 1
    for name in {x.rsplit(".", 1)[0]: 0 for x in z.files}:
        key, n = z[name + ".key"], z[name + ".n"]
        k, rule, a, c, y = key >> (10 + 2 * BITS), key >> (5 + 2 * BITS) & 31, key >> (5 + BITS) & room, key >> 5 & room, key & 31
        new, inv = np.unique((((k << 5 | rule) << 7 | to[0, k, a]) << 7 | to[1, k, c]) << 5 | y, return_inverse=True)
        save |= {name + ".key": new, name + ".n": np.bincount(inv, n)}
    np.savez(out + ".npz", **save)
    d["table"] = {k: (*(sides_of(g, c, x) for g, c, x in zip(d["groups"], d["ctx"][k][0], st)), [], *size) for k, (st, size, _) in done.items()}
    d["said"] = [np.concatenate([v[2][i] for v in done.values()]) for i in range(3)]
    for x in ("ctx", "M", "bias"):
        del d[x]
    pickle.dump(d, open(out + ".pkl", "wb"))
    print(f"{time.time() - t0:.0f}s: states {[sum(v[1][s] for v in done.values()) for s in (0, 1)]}, {len(d['said'][0]):,} pairs", flush=True)


if __name__ == "__main__":
    {"contexts": contexts, "count": count, "table": table}[sys.argv[1]](*sys.argv[2:])
