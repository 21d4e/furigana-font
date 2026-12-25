"""The two sides of fixnet.py's SPLIT network as rules for a font (side_layer.py writes them).

usage: side_rules.py lut-data.npz places.npz split.pt cache.npz out.pkl delta:least mend,fill price [procs]      cache.npz: side_cache.py
mend, fill: how sure the network must be to change a reading the rules show, and to give one where they show none
For each kanji: contexts on its left -> a state, contexts on its right -> a state, and (reading the rules gave, left state, right state) ->
new reading, only where the network would change it. States belong to the kanji: two contexts share one if they lead to
the same decisions whatever stands on the other side. The adding is done here, so nothing is added in the font. Kanji the network never
changes drop out, and so does a context whose state is that of the shorter context.
price: a state is given up if that changes fewer than this many decisions in the training places (as if left and right were independent);
an answer expected fewer than RARE * price times is left out.
A context may also be "nothing there": known for the kanji itself and for one character beside it.
"""

import multiprocessing as mp
import os

os.environ["OMP_NUM_THREADS"] = "1"
import pickle
import sys
import time

import numpy as np

W, STEP, LV, MAXS = 4, 1.5, 8, int(os.environ.get("MAXS", 64))
COLUMNS, RARE = 3000, float(os.environ.get("RARE", 0.05))  # an answer expected fewer than RARE * price times is left out
KEEP = -1


def load_all(base, places, model, cache, spec):
    import torch

    z0, c = np.load(base), np.load(cache)
    d = torch.load(model)
    trust = d["trust.weight"][:, 0].numpy()  # a file of sidenet.py
    cand, kana = z0["cand"], [str(x)[1:] for x in z0["kana"]]
    delta, least = map(int, spec.split(":"))
    sides = []
    for k in (0, 1):
        rows, n, v = c[f"rows{k}"], c[f"n{k}"].astype(np.float32), c[f"v{k}"].astype(np.float32) / 16  # rows are sorted: kanji, nearest, ...
        w, per = np.sqrt(n), {}
        v[:, :-1] = np.exp(v[:, :-1] * STEP)  # chances are averaged, not scores: a context that stands for many that disagree must sound unsure
        v[:, :-1] /= v[:, :-1].sum(1, keepdims=True)
        v *= w[:, None]
        prev_id, prev_said = None, None
        for dep in range(W + 1):
            new = np.r_[True, (np.diff(rows[:, : dep + 1], axis=0) != 0).any(1)]
            at = np.flatnonzero(new)
            ident = np.cumsum(new) - 1
            mean = np.add.reduceat(v, at) / np.add.reduceat(w, at)[:, None]
            odds = np.log(np.maximum(mean[:, :-1], 1e-9)) / STEP
            mean = np.c_[np.maximum(odds - odds.max(1, keepdims=True), 1 - LV), mean[:, -1]].round().astype(np.int8)
            count = np.add.reduceat(n, at)
            ctx = rows[at, 1 : dep + 1]
            if dep == 0:
                said, own = mean, np.ones(len(at), bool)
            else:
                above = prev_said[prev_id[at]]
                edge = (ctx[:, -1] == 0) & (dep <= 2) & ((ctx[:, :-1] != 0).all(1))
                own = (count >= least) & (np.abs(mean - above).max(1) >= delta) & (ctx > 1).all(1) | edge
                said = np.where(own[:, None], mean, above)
            for j in np.flatnonzero(own):
                per.setdefault(int(rows[at[j], 0]), []).append((tuple(int(x) for x in ctx[j]), mean[j], float(count[j])))
            prev_id, prev_said = ident, said
        sides.append(per)
    own, rule = c["own"], c["rule"]
    seen = {}
    key, m = np.unique(own.astype(np.int64) * 64 + rule, return_counts=True)
    for a, b in zip(key, m):
        seen.setdefault(int(a) // 64, {})[int(a) % 64] = int(b)
    return cand, kana, trust, sides, seen


def merge(D, w, other, price):
    """rows of D that decide alike get one state; then the nearly alike, the lightest first. w: weight of a row; other: of a column"""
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
            cost = max(0.0, float(differ[i, j])) * size[i]
            if cost > price and alive.sum() <= MAXS:
                continue  # a heavier one may still be cheap to move
            alive[i], to[i] = False, j
            size[j] += size[i]
        while (to[to] != to).any():
            to = to[to]
    ids = {int(j): n for n, j in enumerate(np.flatnonzero(alive))}
    return np.array([ids[int(to[x])] for x in of]), np.flatnonzero(alive), first


def solve(k, vectors, w, cand, kana, trust, rules, seen, t, tol):
    """vectors: for each side the contexts' scores (a row: the slots of cand[k], then the trust); w: how often each speaks.
    -> the state of each context, left and right; the answers; how many states"""
    q = cand[k]
    slots = np.flatnonzero(q >= 0)
    fine = np.array([kana[q[s]] not in ("~", "?") and "/" not in kana[q[s]] for s in slots])
    vec, back, wide, tops = [], [], [], []
    for v, n in zip(vectors, w):
        u, inv = np.unique(v[:, [*slots, -1]], axis=0, return_inverse=True)
        tops.append((v[:, slots] == 0).any(0)), vec.append(u), back.append(inv.reshape(-1))
        wide.append(np.bincount(back[-1], n, len(u)))
    w = wide
    A, B = vec
    use = tops[0] | tops[1]  # readings that are some context's favourite
    for r in rules:
        if r < LAST:
            use[slots == r] = True
    sl_of = slots[use]
    fine = fine[use]
    (A, ta), (B, tb) = ((x[:, :-1][:, use].astype(np.float32) * STEP, x[:, -1].astype(np.float32) * STEP) for x in (A, B))
    D = np.empty((len(A), len(B), len(rules)), np.int8)
    for a in range(0, len(A), 200):
        for n, r in enumerate(rules):
            s = A[a : a + 200, None] + B[None]
            if r < LAST:
                s[..., sl_of == r] += (trust[q[r]] + ta[a : a + 200, None] + tb[None])[..., None]
            s -= s.max(-1, keepdims=True)
            j = s.argmax(-1)
            sure = 1 / np.exp(s).sum(-1)
            D[a : a + 200, :, n] = np.where((sure > t[r == LAST]) & fine[j] & (sl_of[j] != r), sl_of[j], KEEP)
    if (D == KEEP).all():
        return None
    share = np.array([seen[r] for r in rules], np.float32)
    share /= share.sum()
    wl, wr = w[0] / w[0].sum() * sum(seen.values()), w[1] / w[1].sum()  # in training places
    sl, keepl, firstl = merge(D.reshape(len(A), -1), wl, np.outer(wr, share).reshape(-1), tol)
    D2 = D[firstl[keepl]]
    sr, keepr, firstr = merge(D2.transpose(1, 0, 2).reshape(len(B), -1), wr, np.outer(np.bincount(sl, wl), share).reshape(-1), tol)
    D3 = D2[:, firstr[keepr]]
    D3 = np.where(np.einsum("a,b,r->abr", np.bincount(sl, wl), np.bincount(sr, wr), share) < RARE * tol, KEEP, D3)
    if (D3 == KEEP).all():
        return None
    gone = [(D3 == KEEP).all((1, 2)), (D3 == KEEP).all((0, 2))]
    sl, sr = (np.where(g[x], 0, np.cumsum(~g)[x]) for g, x in zip(gone, (sl, sr)))  # 0: a state without answers
    num = [np.cumsum(~g) for g in gone]
    answers = [(rules[r], int(num[0][a]), int(num[1][b]), int(D3[a, b, r])) for a, b, r in zip(*np.nonzero(D3 != KEEP))]
    return sl[back[0]], sr[back[1]], answers, int(num[0][-1]) + 1, int(num[1][-1]) + 1


def known(k, cand, kana, seen, last):
    """what the rules give this kanji and a font can tell apart"""
    ok = lambda r: kana[cand[k][r]] not in ("~", "?") and "/" not in kana[cand[k][r]]  # noqa: E731
    return [r for r in seen.get(k, {}) if r <= last and (r == last or (cand[k][r] >= 0 and ok(r)))]


def one(k):
    cand, kana, trust, sides, seen, t, tol = G
    rules = known(k, cand, kana, seen, LAST)
    if not rules or k not in sides[0] or k not in sides[1]:
        return k, None
    nodes, w = [sides[0][k], sides[1][k]], []
    for ns in nodes:
        # a context's weight is what is left after the longer ones took theirs
        left = {c: n for c, _, n in ns}
        for c, _, n in sorted(ns, key=lambda x: -len(x[0])):
            for d in range(len(c) - 1, -1, -1):
                if c[:d] in left:
                    left[c[:d]] -= n
                    break
        w.append([max(left[c], 0.1) for c, _, _ in ns])
    found = solve(k, [np.array([v for _, v, _ in ns]) for ns in nodes], w, cand, kana, trust, rules, seen[k], t, tol)
    if found is None:
        return k, None
    contexts = []
    for ns, state in zip(nodes, found):
        st = {c: int(x) for (c, _, _), x in zip(ns, state)}
        out = []  # (context, state when nothing stands beyond it, state otherwise)
        for c in sorted(st, key=len):
            if 0 in c:
                continue
            more = st[c]
            exact = st.get(c + (0,), more) if len(c) <= 1 else more
            if c:
                up = next(m for d in range(len(c) - 1, -1, -1) for x, _, m in [held.get(c[:d], (0, 0, None))] if m is not None)
                if exact == more == up:
                    continue
            else:
                held = {}
            held[c] = (c, exact, more)
            out.append((c, exact, more))
        contexts.append(out)
    return k, (*contexts, *found[2:])


def play(table, win, rule):
    """what the table says, place by place"""
    out = rule.copy()
    look = {k: ({c: (e, m) for c, e, m in v[0]}, {c: (e, m) for c, e, m in v[1]}, {(r, a, b): j for r, a, b, j in v[2]}) for k, v in table.items()}
    for n, (x, r) in enumerate(zip(win.tolist(), rule.tolist())):
        v = look.get(x[W])
        if v is None:
            continue
        st = []
        for side, near in ((0, x[W - 1 :: -1]), (1, x[W + 1 :])):
            near = tuple(near)
            d = next(d for d in range(W, -1, -1) if near[:d] in v[side] and 0 not in near[:d])
            e, m = v[side][near[:d]]
            st.append(e if d < W and near[d] == 0 else m)
        out[n] = v[2].get((r, *st), r)
    return out


def state(side, at, a, b):
    g, h = int(at[a]), int(at[b])
    if a == 0:
        return side["own"][0]
    if b:
        v = side["x2"].get((a, b), side["g2"].get((g, h)))
        if v is not None:
            return v
    v = side["x1"].get(a, side["g1"].get(g))
    return side["own"][1] if v is None else v[b != 0]


def play_groups(d, win, rule):
    """the same for a table of side_gtable.py"""
    out, table, at = rule.copy(), d["table"], d["groups"]
    says = {k: {(r, a, b): j for r, a, b, j in v[2]} for k, v in table.items()}
    for n, (x, r) in enumerate(zip(win.tolist(), rule.tolist())):
        v = table.get(x[W])
        if v is not None:
            out[n] = says[x[W]].get((r, state(v[0], at[0], x[W - 1], x[W - 2]), state(v[1], at[1], x[W + 1], x[W + 2])), r)
    return out


if __name__ == "__main__":
    base, places, model, cache, out, spec, t, tol, *more = sys.argv[1:]
    kept = f"{cache}.{spec.replace(':', '-')}.{os.path.basename(model)}.pkl"
    if not os.path.exists(kept):
        pickle.dump(load_all(base, places, model, cache, spec), open(kept, "wb"))
    cand, kana, trust, sides, seen = pickle.load(open(kept, "rb"))
    LAST = cand.shape[1]
    t0 = time.time()
    G = (cand, kana, trust, sides, seen, tuple(map(float, t.split(","))), float(tol))
    order = sorted(set(sides[0]) & set(sides[1]), key=lambda k: -len(sides[0][k]) * len(sides[1][k]))
    table = {}
    with mp.get_context("fork").Pool(int(more[0]) if more else 4) as pool:
        for n, (k, v) in enumerate(pool.imap_unordered(one, order, chunksize=1)):
            if v:
                table[k] = v
            if n in (50, 300, 1000):
                print(f"{n} kanji, {time.time() - t0:.0f}s", flush=True)
    chars = [str(c) for c in np.load(base)["chars"]]
    print(f"{time.time() - t0:.0f}s")
    rows = [sum(len(v[s]) for v in table.values()) for s in (0, 1)]
    states = [max(v[3 + s] for v in table.values()) for s in (0, 1)]
    print(f"{spec}, t {t}, price {tol}: {len(table)} kanji; {rows[0]} + {rows[1]} contexts, {sum(len(v[2]) for v in table.values())} answers; at most {states} states, "
          f"mean {np.mean([v[3] for v in table.values()]):.0f} and {np.mean([v[4] for v in table.values()]):.0f}", flush=True)  # fmt: skip
    pickle.dump({"table": table, "cand": cand, "kana": kana, "chars": chars}, open(out, "wb"))
    z = np.load(places)
    TOP = LAST
    for n in ("web", "news", "novels"):
        cells = []
        for v in (0, 1):
            at = np.flatnonzero(z[n + ".view"] == v)[:60000]
            y, r = z[n + ".y"][at], z[n + ".rule"][at]
            g = play(table, z[n + ".win"][at], r)
            cells.append(f"{np.mean(r == y):.2%} / {np.mean((r != y) & (r != TOP)):.2%} -> {np.mean(g == y):.2%} / {np.mean((g != y) & (g != TOP)):.2%}")
        print(f"   {n:7} right / wrong: whole line {cells[0]}; Chromium {cells[1]}", flush=True)
