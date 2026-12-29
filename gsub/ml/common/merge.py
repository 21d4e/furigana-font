"""Two steps on the way from the networks to a table (contexts.py): contexts that decide alike share a state, and the states are
written down with as few contexts as possible.

A side of the table: {"x2": {(nearest, next): state}, "g2": {(group, group): state}, "x1": {nearest: (state when nothing stands beyond, state)},
"g1": {group: the same}, "own": (state when nothing stands on this side, state when no row fits)}. The most special row that fits speaks."""

import numpy as np

PRICE = 0.2  # a state is given up if that changes fewer decisions than this in the texts
MAXS = 120  # states of a side
COLUMNS = 3000  # of the other side that are looked at when states are compared
KEEP = -1  # no decision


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
