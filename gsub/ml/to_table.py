"""The networks of train.py as tables a font can hold: for each kanji, what stands on its left -> a state, what stands on its right -> a state.

usage: to_table.py numbering.npz net.pt[,net.pt ...] out.pkl places.npz:name ...

The scores of several networks are averaged. That is the same as one network with the numbers of all of them side by side, so nothing below
has to know how many there are.

A network turns each side of a kanji into numbers, and adds the two. The two sides cannot be scored apart, so a context is judged together with
the OTHERS contexts that most often stand on the other side. Contexts of a side, from the least to the most special: nothing known; the group of
the nearest character; that character; the groups of the two nearest; both characters. A context is kept if it says enough more than a shorter
one, and contexts that lead to the same readings share a state (merge.py). The places beyond the two characters count as unknown characters.

out.pkl: {"table": {kanji: (left, right, [], number of left states, number of right states)}, sides as in merge.py; "cand", "kana", "chars"
(numbering.py); "groups": for each side character -> group (0 = nothing there, 1 = unknown); "often": how often each group stands beside a kanji;
"said": how sure the networks are of their best reading for each pair of states (rows of kanji, left, right, slot of the reading; the chance; how
many places are expected)}. The answers are made from it by finish.py for this font, and by ../rule-ml/answers.py for the mixed font."""

import os

os.environ["OMP_NUM_THREADS"] = os.environ["OPENBLAS_NUM_THREADS"] = "1"  # more would hang the forked processes
import pickle
import sys
import time

import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE + "/../rule-ml", HERE + "/../common"]
import merge as T
from forked import forked
from train import W, load

GROUPS, OTHERS = 64, 12  # groups of characters after which the networks' numbers are alike; contexts of the other side
ROW = float(os.environ.get("ROW", 1))  # nats a context must bring the table nearer to the networks; more = fewer contexts, a smaller table
SURE, FAIR = 0.75, 0.5  # contexts share a state if the network is alike in: reading, and sure, fairly sure or not sure of it


def side_rows(wins, k):
    """-> (kanji, nearest, next) met on side k, how often"""
    a, b = (W - 1, W - 2) if k == 0 else (W + 1, W + 2)
    key = np.concatenate([(w[:, W].astype(np.int64) << 32) | (w[:, a].astype(np.int64) << 16) | w[:, b] for w in wins])
    key, n = np.unique(key, return_counts=True)
    return np.stack([key >> 32, key >> 16 & 65535, key & 65535], 1).astype(np.int32), n


def vectors(nets, k, own, a, b):
    """the numbers of side k of each kanji own, if a stands next to it and b beyond a"""
    out = []
    with torch.no_grad():
        for i in range(0, len(own), 16384):
            x, y, z = (torch.from_numpy(np.asarray(v[i : i + 16384], np.int64)) for v in (own, a, b))
            far = (z > 0).long()  # beyond the second character: unknown, or nothing there
            near = torch.stack([y, z, far, far], 1)
            out.append(torch.cat([net.side(k, x, near) for net in nets], 1).numpy())
    return np.concatenate(out)


def group(nets, k, seen, common):
    """character -> group, by the numbers it gives as the nearest and as the next character, beside common kanji (the mean);
    0 (nothing there) and 1 (unknown) stay alone"""
    use = np.flatnonzero(seen > 0)
    use = use[use > 1]
    x, one = 0, np.ones(len(use), np.int64)
    for q in common:
        x = x + np.concatenate([vectors(nets, k, one * q, use, one), vectors(nets, k, one * q, one, use)], 1) / len(common)
    w, rng = np.sqrt(seen[use].astype(np.float64)), np.random.default_rng(0)
    c = x[rng.choice(len(x), GROUPS, False, w / w.sum())]
    for _ in range(25):
        d = (x**2).sum(1)[:, None] + (c**2).sum(1)[None] - 2 * x @ c.T
        to = d.argmin(1)
        for j in range(GROUPS):
            m = to == j
            c[j] = np.average(x[m], 0, w[m]) if m.any() else x[(d.min(1) * w).argmax()]
    out = np.ones(len(seen), np.int64)
    out[0], out[use] = 0, to + 2
    return out


def log_chance(M, bias, V, O):
    """rows of V on one side with rows of O on the other -> log chance of each reading, (rows of V, rows of O, readings)"""
    s = np.maximum(V[:, None] + O[None], 0) @ M.T + bias
    s -= s.max(-1, keepdims=True)
    return s - np.log(np.exp(s).sum(-1, keepdims=True))


def keep_rows(M, bias, rows, n, V, O, share, g):
    """contexts of one kanji on one side -> [(level, context)], their numbers, how often each speaks"""
    w = np.sqrt(n.astype(np.float32))
    p = np.exp(log_chance(M, bias, V, O)) * share[None, :, None] * w[:, None, None]
    p = p.reshape(len(rows), -1)
    now = np.zeros_like(p)  # log chance the table gives so far
    a, b = rows[:, 1].astype(np.int64), rows[:, 2].astype(np.int64)
    keys = [a * 0, g[a], a, g[a] << 16 | g[b], a << 16 | b]
    speaks, level, held = np.zeros(len(rows), np.int64), np.zeros(len(rows), np.int64), []
    for lv, key in enumerate(keys):
        u, first, of = np.unique(key, return_index=True, return_inverse=True)
        mass = np.bincount(of, w)
        mean = np.stack([np.bincount(of, w * V[:, j]) for j in range(V.shape[1])], 1) / mass[:, None]
        q = log_chance(M, bias, mean.astype(np.float32), O).reshape(len(u), -1)
        gain = np.bincount(of, ((q[of] - now) * p).sum(1))
        keep = np.ones(len(u), bool) if lv == 0 else gain > ROW
        num = np.cumsum(keep) - 1
        held.append((mean[keep], first[keep]))
        m = keep[of]
        now[m], level[m], speaks[m] = q[of[m]], lv, num[of[m]]
    ctx, vec, often = [], [], []
    for lv, (mean, first) in enumerate(held):
        m = level == lv
        often.append(np.bincount(speaks[m], n[m], minlength=len(mean)))
        vec.append(mean)
        near = (g[rows[first, 1:]] if lv in (1, 3) else rows[first, 1:])[:, : (lv + 1) // 2]
        ctx += [(lv, tuple(x)) for x in near.tolist()]
    return ctx, np.concatenate(vec).astype(np.float32), np.concatenate(often).astype(np.float32)


def main(numbering, models, out, *specs):
    t0, z = time.time(), np.load(numbering)
    torch.set_num_threads(int(os.environ.get("THREADS", 4)))
    cand, kana = z["cand"], [str(x)[1:] for x in z["kana"]]
    nets = [load(p, torch.from_numpy(cand).long()) for p in models.split(",")]
    M = np.concatenate([n.out.weight.detach().numpy() for n in nets], 1) / len(nets)
    bias = sum(n.bias.weight.detach().numpy()[:, 0] for n in nets) / len(nets)
    wins = []
    for s in specs:
        path, name = s.rsplit(":", 1)
        w = np.load(path)[name + ".win"]
        wins.append(w[cand[w[:, W], 0] >= 0])
    sides = [side_rows(wins, k) for k in (0, 1)]
    del wins
    count = lambda x, n: np.bincount(x, n, minlength=len(cand))  # noqa: E731
    common = np.argsort(-count(sides[0][0][:, 0], sides[0][1]))[:24]
    groups = [group(nets, k, count(r[:, 1], n) + count(r[:, 2], n), common) for k, (r, n) in enumerate(sides)]
    torch.set_num_threads(1)  # for the forked processes
    at = [dict(zip(*(x.tolist() for x in np.unique(r[:, 0], return_index=True)))) for r, _ in sides]
    end = [dict(zip(a, [*list(a.values())[1:], len(r)])) for a, (r, _) in zip(at, sides)]
    order = sorted(set(at[0]) & set(at[1]), key=lambda k: -(end[0][k] - at[0][k]) * (end[1][k] - at[1][k]))
    print(f"{time.time() - t0:.0f}s, {[len(r) for r, _ in sides]} contexts met", flush=True)

    def one(k):
        slots = np.flatnonzero(cand[k] >= 0)
        m, b = M[cand[k][slots]], bias[cand[k][slots]]
        rows, n, V = [], [], []
        for s, (r, c) in enumerate(sides):
            x = slice(at[s][k], end[s][k])
            rows.append(r[x]), n.append(c[x]), V.append(vectors(nets, s, *r[x].T))
        kept = []
        for s in (0, 1):
            o = np.argsort(-n[1 - s], kind="stable")[:OTHERS]
            share = np.sqrt(n[1 - s][o].astype(np.float32))
            kept.append(keep_rows(m, b, rows[s], n[s], V[s], V[1 - s][o], share / share.sum(), groups[s]))
        (cl, A, wl), (cr, B, wr) = kept
        D = np.empty((len(A), len(B)), np.int8)  # what the network decides for every pair of contexts
        for a in range(0, len(A), 64):
            for c in range(0, len(B), 1024):
                p = log_chance(m, b, A[a : a + 64], B[c : c + 1024])
                j, v = p.argmax(-1), p.max(-1)
                D[a : a + 64, c : c + 1024] = np.where(v > np.log(SURE), slots[j], np.where(v > np.log(FAIR), slots[j] + 32, T.KEEP))
        if (D == T.KEEP).all():
            return None
        often = n[0].sum()
        wl, wr = np.maximum(wl, 0.1), np.maximum(wr, 0.1)
        wl, wr = wl / wl.sum() * often, wr / wr.sum()
        left, stand = T.merge(D, wl, wr)
        D = D[stand]
        right, stand = T.merge(D.T, wr * often, np.bincount(left, wl) / often)
        D = D[:, stand]
        gone = [(D == T.KEEP).all(1), (D == T.KEEP).all(0)]
        num = [np.cumsum(~g) for g in gone]
        left, right = (np.where(g[x], 0, u[x]) for g, u, x in zip(gone, num, (left, right)))
        size = int(num[0][-1]) + 1, int(num[1][-1]) + 1
        # what the network says for a pair of states: the mean over the contexts behind them
        chance, weight = np.zeros((*size, len(slots)), np.float32), np.outer(np.bincount(left, wl, size[0]), np.bincount(right, wr, size[1]))
        to = np.zeros((len(B), size[1]), np.float32)
        to[np.arange(len(B)), right] = wr
        for a in range(0, len(A), 64):
            p = np.exp(log_chance(m, b, A[a : a + 64], B))
            np.add.at(chance, left[a : a + 64], np.einsum("acs,cr->ars", p, to, optimize=True) * wl[a : a + 64, None, None])
        chance /= np.maximum(weight, 1e-9)[:, :, None]
        j, v = chance.argmax(-1), chance.max(-1)
        x, y = np.nonzero((v > FAIR) & (weight > 0) | (weight > 0.1))
        said = np.stack([np.full(len(x), k), x, y, slots[j[x, y]]], 1).astype(np.int32), v[x, y], weight[x, y]
        both = []
        for ctx, states, g in zip((cl, cr), (left, right), groups):
            levels = [{} for _ in range(5)]
            for (lv, c), x in zip(ctx, states):
                levels[lv][c] = int(x)
            both.append(T.shape(g, levels))
        return (*both, [], *size), said

    PARTS = 64
    job = lambda n: [(k, v) for k in order[n::PARTS] if (v := one(k))]  # noqa: E731
    done = sorted((x for part in forked(job, PARTS) for x in part), key=lambda x: x[0])
    table = {k: v for k, (v, _) in done}
    d = {"table": table, "cand": cand, "kana": kana, "chars": [str(x) for x in z["chars"]], "groups": groups,
         "said": [np.concatenate([said[i] for _, (_, said) in done]) for i in range(3)],
         "often": [np.bincount(g[r[:, 1]], n) for g, (r, n) in zip(groups, sides)]}  # fmt: skip
    pickle.dump(d, open(out, "wb"))
    print(f"{time.time() - t0:.0f}s: {len(table)} kanji, {sum(len(v[s][p]) for v in table.values() for s in (0, 1) for p in ('g1', 'x1', 'g2', 'x2')):,} contexts, "
          f"{len(d['said'][0]):,} pairs of states, at most {max(max(v[3:]) for v in table.values())} states on a side")  # fmt: skip


if __name__ == "__main__":
    main(*sys.argv[1:])
