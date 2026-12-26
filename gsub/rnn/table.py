"""The network as tables a font can hold: for each kanji, what stands on its left -> a state, what stands on its right -> a state, and
(reading of the rules, left state, right state) -> another reading. The adding of the two sides is done here, so the font adds nothing.

usage: table.py numbering.npz net.pt contexts.npz out.pkl        ALONE=1: for the font without rules (../rnn-only), a larger table

1. Context of a side, from the least to the most special: nothing known; the group of the nearest character; that character; the groups of
   the two nearest; both characters. The most special row that fits speaks. Groups: characters after which the network's state is alike
   (k-means, each side its own). A row is kept if it brings the table nearer to the network by more than ROW nats, summed over the
   contexts it speaks for, each weighing the square root of how often it was met.
2. Two rows of a kanji share a state if they lead to the same decisions whatever stands on the other side, or to nearly the same: a state
   is given up if that changes fewer than PRICE decisions in the texts.

out.pkl: {"table": {kanji: (left, right, answers, number of left states, number of right states)}, "cand", "kana", "chars" (numbering.py),
"groups": for each side character -> group (0 = nothing there, 1 = unknown), "often": how often each group stands beside a kanji}
A side: {"x2": {(nearest, next): state}, "g2": {(group, group): state}, "x1": {nearest: (state when nothing stands beyond, state)},
"g1": {group: the same}, "own": (state when nothing stands on this side, state when no row fits)}. answers.py chooses the answers anew.
"""

import os

os.environ["OMP_NUM_THREADS"] = os.environ["OPENBLAS_NUM_THREADS"] = "1"  # more would hang the forked processes
import pickle
import sys
import time

import numpy as np
import torch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../common"))
from forked import forked
from network import FILL, LEVELS, MEND, STEP, load_net

GROUPS, ROW, PRICE = 64, 3.0, 0.2
RARE = 0.5  # an answer expected fewer than RARE * PRICE times is left out
MAXS = 64  # states of a side
ALONE = bool(os.environ.get("ALONE"))
if ALONE:  # the table has to give every reading, those of whole words too, and answers.py counts whether to show it
    FILL, ROW, MAXS = 0.6, 1.0, 120
COLUMNS = 3000  # of the other side that are looked at when states are compared
KEEP = -1  # an answer that changes nothing
P = np.uint64(0x9E3779B97F4A7C15)


# ---- step 1
def groups_of(net, k, seen):
    """character -> group; 0 (nothing there) and 1 (unknown) stay alone"""
    with torch.no_grad():
        x = (net.cell(k, net.emb.weight, None) @ net.mix[k].weight.T).numpy()
    w = np.sqrt(seen.astype(np.float64))
    use = np.flatnonzero(seen > 0)
    use = use[use > 1]
    x, w, rng = x[use], w[use], np.random.default_rng(0)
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


def levels(rows, g):
    """one number for the context of every row, at each level"""

    def key(cols, tag):
        k = rows[:, 0].astype(np.uint64) * P + np.uint64(tag)
        for c in cols:
            k = (k ^ (c.astype(np.uint64) + np.uint64(7))) * P + (k >> np.uint64(31))
        return k

    a, b = rows[:, 1], rows[:, 2]
    return [key([], 0), key([g[a]], 11), key([a], 31), key([g[a], g[b]], 12), key([a, b], 32)]


def rows_of(net, contexts, k):
    """-> groups; kanji -> [(level, context)], their scores, how often each speaks"""
    c = np.load(contexts)
    rows, n, v = c[f"rows{k}"], c[f"n{k}"], c[f"v{k}"]
    seen = np.bincount(rows[:, 1], n, minlength=len(net.cand)) + np.bincount(rows[:, 2], n, minlength=len(net.cand))
    g = groups_of(net, k, seen)
    w = np.sqrt(n.astype(np.float32))
    p = np.exp(v.astype(np.float32) * (STEP / 16))
    p[net.cand[rows[:, 0]].numpy() < 0] = 0
    p /= p.sum(1, keepdims=True)
    held, now = [], np.zeros_like(p)  # now: log chance the table gives so far
    level, place = np.zeros(len(p), np.int8), np.zeros(len(p), np.int64)  # the row that speaks for each context
    for lv, key in enumerate(levels(rows, g)):
        o = np.argsort(key, kind="stable")
        at = np.flatnonzero(np.r_[True, np.diff(key[o]) != 0])
        wo = w[o]
        mass = np.add.reduceat(p[o] * wo[:, None], at)
        odds = np.log(np.maximum(mass / np.add.reduceat(wo, at)[:, None], 1e-9)) / STEP
        odds = np.maximum(odds - odds.max(1, keepdims=True), 1 - LEVELS).round()
        q = odds * STEP
        q -= np.log(np.exp(q).sum(1, keepdims=True))
        gain = (mass * q).sum(1) - np.add.reduceat((p[o] * now[o]).sum(1) * wo, at)
        keep = np.ones(len(at), bool) if lv == 0 else gain > ROW
        held.append((odds[keep].astype(np.int8), o[at[keep]]))  # the second: a context the row stands for
        size = np.diff(np.r_[at, len(o)])
        m = np.repeat(keep, size)
        now[o[m]] = np.repeat(q[keep], size[keep], axis=0)
        level[o[m]], place[o[m]] = lv, np.repeat(np.arange(keep.sum()), size[keep])
    per = {}
    for lv, (odds, where) in enumerate(held):
        m = level == lv
        weight = np.bincount(place[m], n[m], minlength=len(odds)).astype(np.float32)
        x = rows[where]
        near = (g[x[:, 1:]] if lv in (1, 3) else x[:, 1:])[:, : (lv + 1) // 2]
        for i, (kanji, ctx) in enumerate(zip(x[:, 0].tolist(), near.tolist())):
            per.setdefault(kanji, []).append(((lv, tuple(ctx)), odds[i], weight[i]))
    return g, {kanji: ([a for a, _, _ in v], np.array([b for _, b, _ in v]), np.array([w for _, _, w in v])) for kanji, v in per.items()}


# ---- step 2
def merge(D, w, other):
    """rows of D that decide alike get one state; then the nearly alike, the lightest first. w: weight of a row; other: of a column
    -> state of each row, the row that stands for each state"""
    heavy = np.argsort(-other)  # what hardly ever stands on the other side is left out of the comparing
    heavy = np.sort(heavy[: min(COLUMNS, 1 + np.searchsorted(np.cumsum(other[heavy]), 0.98 * other.sum()))])
    D, other = D[:, heavy], other[heavy]
    _, first, of = np.unique(D, axis=0, return_index=True, return_inverse=True)
    of = of.reshape(-1)
    size, X = np.bincount(of, w), D[first]
    _, cf, cof = np.unique(X, axis=1, return_index=True, return_inverse=True)  # columns alike count as one
    X, col = X[:, cf], np.bincount(cof.reshape(-1), other).astype(np.float32)
    alive, to = np.ones(len(X), bool), np.arange(len(X))
    if len(X) > 1:
        same = np.zeros((len(X), len(X)), np.float32)
        for v in np.unique(X):
            a = (X == v).astype(np.float32)
            same += (a * col) @ a.T
        differ = col.sum() - same
        np.fill_diagonal(differ, np.inf)
        for i in np.argsort(size):
            if alive.sum() == 1:
                break
            j = int(np.where(alive, differ[i], np.inf).argmin())
            if max(0.0, float(differ[i, j])) * size[i] > PRICE and alive.sum() <= MAXS:
                continue  # a heavier one may still be cheap to move
            alive[i], to[i] = False, j
            size[j] += size[i]
        while (to[to] != to).any():
            to = to[to]
    ids = {int(j): n for n, j in enumerate(np.flatnonzero(alive))}
    return np.array([ids[int(to[x])] for x in of]), first[np.flatnonzero(alive)]


def solve(k, vectors, weights, cand, kana, trust, seen):
    """vectors: for each side the scores of its contexts; weights: how often each speaks; seen: {slot the rules show: how often}
    -> the state of each context, left and right; the answers; how many states"""
    q, top = cand[k], cand.shape[1]
    fits = lambda s: ALONE or (kana[q[s]] != "~" and "/" not in kana[q[s]])  # a reading of one kanji  # noqa: E731
    rules = [r for r in seen if r == top or (r < top and q[r] >= 0 and fits(r))]
    if not rules:
        return None
    slots = np.flatnonzero(q >= 0)
    vec, back, w = [], [], []
    use = np.isin(slots, rules)  # readings that are some context's favourite, or the rules'
    for v, n in zip(vectors, weights):
        u, inv = np.unique(v[:, slots], axis=0, return_inverse=True)
        use |= (v[:, slots] == 0).any(0)
        vec.append(u), back.append(inv.reshape(-1))
        w.append(np.bincount(back[-1], np.maximum(n, 0.1), len(u)))
    slots = slots[use]
    fine = np.array([fits(s) for s in slots])
    A, B = (u[:, use].astype(np.float32) * STEP for u in vec)
    D = np.empty((len(A), len(B), len(rules)), np.int8)
    for a in range(0, len(A), 200):
        for n, r in enumerate(rules):
            s = A[a : a + 200, None] + B[None]
            if r < top:
                s[..., slots == r] += trust[q[r]]
            s -= s.max(-1, keepdims=True)
            j = s.argmax(-1)
            sure = 1 / np.exp(s).sum(-1)
            D[a : a + 200, :, n] = np.where((sure > (FILL if r == top else MEND)) & fine[j] & (slots[j] != r), slots[j], KEEP)
    if (D == KEEP).all():
        return None
    share = np.array([seen[r] for r in rules], np.float32)
    share /= share.sum()
    wl, wr = w[0] / w[0].sum() * sum(seen.values()), w[1] / w[1].sum()  # in places of the texts
    left, stand = merge(D.reshape(len(A), -1), wl, np.outer(wr, share).reshape(-1))
    D = D[stand]
    right, stand = merge(D.transpose(1, 0, 2).reshape(len(B), -1), wr, np.outer(np.bincount(left, wl), share).reshape(-1))
    D = D[:, stand]
    D = np.where(np.einsum("a,b,r->abr", np.bincount(left, wl), np.bincount(right, wr), share) < RARE * PRICE, KEEP, D)
    if (D == KEEP).all():
        return None
    gone = [(D == KEEP).all((1, 2)), (D == KEEP).all((0, 2))]  # states without answers become state 0
    num = [np.cumsum(~g) for g in gone]
    left, right = (np.where(g[x], 0, m[x]) for g, m, x in zip(gone, num, (left, right)))
    answers = [(rules[r], int(num[0][a]), int(num[1][b]), int(D[a, b, r])) for a, b, r in zip(*np.nonzero(D != KEEP))]
    return left[back[0]], right[back[1]], answers, int(num[0][-1]) + 1, int(num[1][-1]) + 1


def shape(at, states):
    """[{context: state}] of the five levels -> a side, without rows that change nothing. at: group of a character"""
    own, g1, x1, g2, x2 = states
    root = own[()]
    first = lambda *xs: next(x for x in xs if x is not None)  # noqa: E731
    out = {"own": (first(x2.get((0, 0)), g2.get((0, 0)), x1.get((0,)), g1.get((0,)), root), root), "g1": {}, "x1": {}, "g2": {}, "x2": {}}
    for g in {c[0] for c in g1} | {c[0] for c in g2 if c[1] == 0}:
        if g:
            more = first(g1.get((g,)), root)
            v = (first(g2.get((g, 0)), more), more)
            if v != (root, root):
                out["g1"][g] = v
    by_group = {}
    for x in {c[0] for c in x1} | {c[0] for c in x2 if c[1] == 0}:
        if x > 1:
            up = out["g1"].get(int(at[x]), (root, root))
            more = first(x1.get((x,)), up[1])
            exact = first(x2.get((x, 0)), g2.get((int(at[x]), 0)), more)
            if (exact, more) != up:
                out["x1"][x] = exact, more
                by_group.setdefault(int(at[x]), set()).add(more)
    for (g, h), v in g2.items():
        if g and h and by_group.get(g, set()) | {out["g1"].get(g, (root, root))[1]} != {v}:
            out["g2"][g, h] = v
    for (x, y), v in x2.items():
        if x > 1 and y > 1:
            g = int(at[x])
            if v != first(out["g2"].get((g, int(at[y]))), out["x1"].get(x, (0, None))[1], out["g1"].get(g, (0, None))[1], root):
                out["x2"][x, y] = v
    return out


def main(numbering, model, contexts, out):
    t0 = time.time()
    torch.set_num_threads(1)
    net, z = load_net(numbering, model)
    cand, kana = z["cand"], [str(x)[1:] for x in z["kana"]]
    trust = net.trust.weight[:, 0].detach().numpy()
    groups, sides = zip(*forked(lambda k: rows_of(net, contexts, k), 2, 2))
    c, seen = np.load(contexts), {}
    for a, m in zip(*np.unique(c["own"].astype(np.int64) * 64 + c["rule"], return_counts=True)):
        seen.setdefault(int(a) // 64, {})[int(a) % 64] = int(m)
    order = sorted((set(sides[0]) & set(sides[1])).intersection(seen), key=lambda k: (-len(sides[0][k][0]) * len(sides[1][k][0]), k))
    print(f"{time.time() - t0:.0f}s, {sum(len(v[0]) for s in sides for v in s.values()):,} rows", flush=True)

    def part(n):
        done = []
        for k in order[n::PARTS]:
            found = solve(k, [s[k][1] for s in sides], [s[k][2] for s in sides], cand, kana, trust, seen[k])
            if found:
                both = []
                for side, at, states in zip(sides, groups, found):
                    levels = [{} for _ in range(5)]
                    for (lv, ctx), x in zip(side[k][0], states):
                        levels[lv][ctx] = int(x)
                    both.append(shape(at, levels))
                done.append((k, (*both, *found[2:])))
        return done

    PARTS = 64
    table = dict(sorted(x for done in forked(part, PARTS) for x in done))
    d = {"table": table, "cand": cand, "kana": kana, "chars": [str(x) for x in z["chars"]], "groups": list(groups)}
    d["often"] = [np.bincount(groups[s][c[f"rows{s}"][:, 1]], c[f"n{s}"]) for s in (0, 1)]
    pickle.dump(d, open(out, "wb"))
    print(f"{time.time() - t0:.0f}s: {len(table)} kanji, {sum(len(v[s][p]) for v in table.values() for s in (0, 1) for p in ('g1', 'x1', 'g2', 'x2')):,} contexts, "
          f"{sum(len(v[2]) for v in table.values()):,} answers, at most {max(max(v[3:]) for v in table.values())} states")  # fmt: skip


if __name__ == "__main__":
    main(*sys.argv[1:])
