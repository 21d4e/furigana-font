"""The counting network (shapes.py, KIND=count or join) as the tables of the network-only font: what gsub/rnn/table.py does for the present network.

usage: count_table.py numbering.npz net.pt[+net2.pt] out.pkl places.npz:name ...       (in a checkout of main; out.pkl goes to gsub/rnn/answers.py)

What stands on the left of a kanji is K numbers (count: the same for every kanji; join: worked out by the Transformer for this kanji); so is
what stands on the right. Reading = weights of the kanji's
readings x max(0, left + right). Here the two sides cannot be scored apart, so a context is judged together with the contexts that most often
stand on the other side. The rest is as in table.py: a context is kept if it says enough more than a shorter one, and contexts that lead to
the same readings share a state. ROW PRICE RARE GROUPS MAXS: how fine the table is, as in table.py. The font holds (left state, right state) -> reading, and does no adding."""

import os
import pickle
import sys
import time

os.environ["ALONE"] = "1"
os.environ["OMP_NUM_THREADS"] = os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np
import torch

sys.path[:0] = ["gsub/rnn", "gsub/common"]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import table as T
from shapes import Net
from forked import forked

T.PRICE, T.GROUPS = float(os.environ.get("PRICE", T.PRICE)), int(os.environ.get("GROUPS", T.GROUPS))
T.MAXS, T.RARE = int(os.environ.get("MAXS", T.MAXS)), float(os.environ.get("RARE", T.RARE))
SURE, FAIR = 0.75, 0.5
OTHERS = 12  # contexts of the other side a context is judged with
ROW = float(os.environ.get("ROW", 1.0))
W = 4


def side_rows(wins, k):
    """-> (kanji, nearest, next) met on side k, how often"""
    a, b = (W - 1, W - 2) if k == 0 else (W + 1, W + 2)
    key = np.concatenate([(w[:, W].astype(np.int64) << 32) | (w[:, a].astype(np.int64) << 16) | w[:, b] for w in wins])
    key, n = np.unique(key, return_counts=True)
    return np.stack([key >> 32, key >> 16 & 65535, key & 65535], 1).astype(np.int32), n


def vectors(E, k, a, b):
    """K numbers for the two characters of a side; E: (place, character, K), places from the far left to the far right"""
    x1, x2, x3, x4 = (E[W - 1], E[W - 2], E[W - 3], E[W - 4]) if k == 0 else (E[W], E[W + 1], E[W + 2], E[W + 3])
    far = (b > 0).astype(int)  # beyond the second character: unknown, or nothing there
    return x1[a] + x2[b] + x3[far] + x4[far]


def by_network(net, k, own, a, b):
    """join: the K numbers of side k of each kanji with these two characters"""
    out = np.empty((len(own), net.o["K"]), np.float32)
    with torch.no_grad():
        for i in range(0, len(own), 16384):
            x, y, z = (torch.from_numpy(np.asarray(v[i : i + 16384])).long() for v in (own, a, b))
            far = (z > 0).long()  # beyond the second character: unknown, or nothing there
            out[i : i + 16384] = net.side(k, x, torch.stack([y, z, far, far], 1)).numpy()
    return out


def adds(net, k, seen, kanji):
    """join: what a character adds beside common kanji, as the nearest and as the next one"""
    use, x = np.flatnonzero(seen > 0), np.zeros((len(seen), 2 * net.o["K"]), np.float32)
    for q in kanji:
        own, one = np.full(len(use), q), np.ones(len(use), np.int64)
        x[use] += np.concatenate([by_network(net, k, own, use, one), by_network(net, k, own, one, use)], 1) / len(kanji)
    return x


def group(x, seen):
    """character -> group; as in table.py, but by what a character adds in either place"""
    w = np.sqrt(seen.astype(np.float64))
    use = np.flatnonzero(seen > 0)
    use = use[use > 1]
    x, w, rng = x[use], w[use], np.random.default_rng(0)
    c = x[rng.choice(len(x), T.GROUPS, False, w / w.sum())]
    for _ in range(25):
        d = (x**2).sum(1)[:, None] + (c**2).sum(1)[None] - 2 * x @ c.T
        to = d.argmin(1)
        for j in range(T.GROUPS):
            m = to == j
            c[j] = np.average(x[m], 0, w[m]) if m.any() else x[(d.min(1) * w).argmax()]
    out = np.ones(len(seen), np.int64)
    out[0], out[use] = 0, to + 2
    return out


def log_chance(M, bias, V, O):
    """rows of V with columns of O -> log chance of each reading, (rows, columns, readings)"""
    s = np.maximum(V[:, None] + O[None], 0) @ M.T + bias
    s -= s.max(-1, keepdims=True)
    return s - np.log(np.exp(s).sum(-1, keepdims=True))


def keep_rows(M, bias, rows, n, V, O, share, g):
    """contexts of one kanji on one side -> [(level, context)], their vectors, how often each speaks"""
    w = np.sqrt(n.astype(np.float32))
    p = np.exp(log_chance(M, bias, V, O)) * share[None, :, None] * w[:, None, None]
    p = p.reshape(len(rows), -1)
    now = np.zeros_like(p)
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


def main(numbering, model, out, *specs):
    t0, z = time.time(), np.load(numbering)
    torch.set_num_threads(1)
    cand, kana = z["cand"], [str(x)[1:] for x in z["kana"]]
    # several networks: scores averaged, which is one network with all their numbers side by side
    kept = [torch.load(m, weights_only=True) for m in model.split("+")]
    M = np.concatenate([x["net"]["out.weight"].numpy() for x in kept], 1) / len(kept)
    bias = sum(x["net"]["bias.weight"].numpy()[:, 0] for x in kept) / len(kept)
    torch.set_num_threads(int(os.environ.get("PROCS") or 4))
    nets = []
    for x in kept:
        if x["o"]["KIND"] == "join":
            net = Net(torch.from_numpy(cand).long(), x["o"])
            net.load_state_dict(x["net"])
            nets.append(net.eval())
        else:
            nets.append(x["net"]["near"].numpy())
    del kept
    wins = []
    for s in specs:
        path, name = s.rsplit(":", 1)
        w = np.load(path)[name + ".win"]
        wins.append(w[cand[w[:, W], 0] >= 0])
    sides = [side_rows(wins, k) for k in (0, 1)]
    del wins
    count = lambda x, n: np.bincount(x, n, minlength=len(cand))  # noqa: E731
    seen = [count(r[:, 1], n) + count(r[:, 2], n) for r, n in sides]
    common = np.argsort(-count(sides[0][0][:, 0], sides[0][1]))[:24]

    def parts(E, k):
        if isinstance(E, Net):
            return adds(E, k, seen[k], common)
        return np.concatenate([E[W - 1], E[W - 2]] if k == 0 else [E[W], E[W + 1]], 1)

    def numbers(k, own, a, b):
        return np.concatenate([by_network(E, k, own, a, b) if isinstance(E, Net) else vectors(E, k, a, b) for E in nets], 1)

    groups = [group(np.concatenate([parts(E, k) for E in nets], 1), seen[k]) for k in (0, 1)]
    torch.set_num_threads(1)
    at = [dict(zip(*(x.tolist() for x in np.unique(r[:, 0], return_index=True)))) for r, _ in sides]
    end = [dict(zip(a, [*list(a.values())[1:], len(r)])) for a, (r, _) in zip(at, sides)]
    order = sorted(set(at[0]) & set(at[1]), key=lambda k: -(end[0][k] - at[0][k]) * (end[1][k] - at[1][k]))
    print(f"{time.time() - t0:.0f}s, {[len(r) for r, _ in sides]} contexts met", flush=True)

    def one(k):
        q = cand[k]
        slots = np.flatnonzero(q >= 0)
        m, b = M[q[slots]], bias[q[slots]]
        rows, n, V = [], [], []
        for s, (r, c) in enumerate(sides):
            x = slice(at[s][k], end[s][k])
            rows.append(r[x]), n.append(c[x]), V.append(numbers(s, *r[x].T))
        kept = []
        for s in (0, 1):
            o = np.argsort(-n[1 - s], kind="stable")[:OTHERS]
            share = np.sqrt(n[1 - s][o].astype(np.float32))
            kept.append(keep_rows(m, b, rows[s], n[s], V[s], V[1 - s][o], share / share.sum(), groups[s]))
        (cl, A, wl), (cr, B, wr) = kept
        D = np.empty((len(A), len(B)), np.int8)
        for a in range(0, len(A), 64):
            for c in range(0, len(B), 1024):
                p = log_chance(m, b, A[a : a + 64], B[c : c + 1024])
                j, v = p.argmax(-1), p.max(-1)
                # sure and less sure of the same reading are not alike: finish.py uses how sure the network is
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
        D = np.where(np.outer(np.bincount(left, wl), np.bincount(right, wr)) < T.RARE * T.PRICE, T.KEEP, D)
        if (D == T.KEEP).all():
            return None
        gone = [(D == T.KEEP).all(1), (D == T.KEEP).all(0)]
        num = [np.cumsum(~g) for g in gone]
        left, right = (np.where(g[x], 0, u[x]) for g, u, x in zip(gone, num, (left, right)))
        top, size = cand.shape[1], (int(num[0][-1]) + 1, int(num[1][-1]) + 1)
        # what the network says for a pair of states: the mean over the contexts behind them
        chance, weight = np.zeros((*size, len(slots)), np.float32), np.outer(np.bincount(left, wl, size[0]), np.bincount(right, wr, size[1]))
        to = np.zeros((len(B), size[1]), np.float32)
        to[np.arange(len(B)), right] = wr
        for a in range(0, len(A), 64):
            p = np.exp(log_chance(m, b, A[a : a + 64], B))
            np.add.at(chance, left[a : a + 64], np.einsum("acs,cr->ars", p, to, optimize=True) * wl[a : a + 64, None, None])
        chance /= np.maximum(weight, 1e-9)[:, :, None]
        j, v = chance.argmax(-1), chance.max(-1)
        x, y = np.nonzero((v > FAIR) & (weight > T.RARE * T.PRICE) | (weight > 0.1))
        said = np.stack([np.full(len(x), k), x, y, slots[j[x, y]]], 1).astype(np.int32), v[x, y], weight[x, y]
        answers = [(top, a, c, d) for a, c, d in said[0][said[1] > T.FILL][:, 1:].tolist()]
        both = []
        for ctx, states, g in zip((cl, cr), (left, right), groups):
            levels = [{} for _ in range(5)]
            for (lv, c), x in zip(ctx, states):
                levels[lv][c] = int(x)
            both.append(T.shape(g, levels))
        return (*both, answers, *size), said

    PARTS = 64
    job = lambda n: [(k, v) for k in order[n::PARTS] if (v := one(k))]  # noqa: E731
    done = sorted((x for part in forked(job, PARTS) for x in part), key=lambda x: x[0])
    table = {k: v for k, (v, _) in done}
    d = {"table": table, "cand": cand, "kana": kana, "chars": [str(x) for x in z["chars"]], "groups": groups}
    d["said"] = [np.concatenate([said[i] for _, (_, said) in done]) for i in range(3)]  # (kanji, left, right, slot), how sure, places expected
    d["often"] = [np.bincount(g[r[:, 1]], n) for g, (r, n) in zip(groups, sides)]
    pickle.dump(d, open(out, "wb"))
    print(f"{time.time() - t0:.0f}s: {len(table)} kanji, {sum(len(v[s][p]) for v in table.values() for s in (0, 1) for p in ('g1', 'x1', 'g2', 'x2')):,} contexts, "
          f"{sum(len(v[2]) for v in table.values()):,} answers, at most {max(max(v[3:]) for v in table.values())} states")  # fmt: skip


if __name__ == "__main__":
    main(*sys.argv[1:])
