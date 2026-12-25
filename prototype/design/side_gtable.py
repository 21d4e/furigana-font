"""side_groups.py's rows as a table for side_layer.py: states for each kanji, as side_rules.py makes them, but with groups of alike characters.

usage: side_gtable.py lut-data.npz net.pt cache.npz groups row-price mend,fill price places.npz out.pkl name=places.npz:prefix ... names=names.pkl
A side of a kanji: {"x2": {(nearest, next): state}, "g2": {(group, group): state}, "x1": {nearest: (state when nothing stands beyond, state)},
"g1": {group: the same}, "own": the same}. The first that fits speaks, in this order. price: as in side_rules.py.
"""

import os

os.environ["DEPTH"], os.environ["MIX"] = "2", "0"
import multiprocessing as mp
import pickle
import sys
import time
from concurrent.futures import ProcessPoolExecutor

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
import numpy as np
import side_groups as sg
import side_rules as sr
from sidenet import judge, load_net


def shape(at, st):
    """{level: {characters or groups: state}} -> the five parts, without rows that change nothing. at: group of a character"""
    own, g1, x1, g2, x2 = st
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
            g, h = int(at[x]), int(at[y])
            if v != first(out["g2"].get((g, h)), out["x1"].get(x, (0, None))[1], out["g1"].get(g, (0, None))[1], root):
                out["x2"][x, y] = v
    return out


def one(k):
    cand, kana, trust, sides, seen, t, tol, groups = sr.G
    rules = sr.known(k, cand, kana, seen, sr.LAST)
    if not rules or k not in sides[0] or k not in sides[1]:
        return k, None
    ns = [sides[0][k], sides[1][k]]
    found = sr.solve(k, [np.c_[n[1], np.zeros(len(n[1]), np.int8)] for n in ns], [np.maximum(n[2], 0.1) for n in ns], cand, kana, trust, rules, seen[k], t, tol)
    if found is None:
        return k, None
    parts = []
    for side in (0, 1):
        st = [{} for _ in range(5)]
        for (lv, c), x in zip(ns[side][0], found[side]):
            st[lv][c] = int(x)
        parts.append(shape(groups[side], st))
    return k, (*parts, *found[2:])


if __name__ == "__main__":
    base, model, sg.CACHE, many, row_price, t, tol, places, out, *tests = sys.argv[1:]
    t0 = time.time()
    sg.NET, z = load_net(base, model)
    sg.MANY, sg.PRICES = int(many), [float(row_price)]
    cand, kana = z["cand"], [str(x)[1:] for x in z["kana"]]
    trust = sg.NET.trust.weight[:, 0].detach().numpy()
    with ProcessPoolExecutor(2) as pool:
        made = list(pool.map(sg.fit, (0, 1)))
    c, sides, groups = np.load(sg.CACHE), [], [m[0] for m in made]
    for side, (g, res) in enumerate(made):
        rows, per = c[f"rows{side}"], {}
        for lv, (_, odds, where, weight) in enumerate(res[sg.PRICES[0]]):
            x = rows[where]
            depth, near = (lv + 1) // 2, x[:, 1:]
            near = g[near] if lv in (1, 3) else near
            for i, (k, ctx) in enumerate(zip(x[:, 0].tolist(), near[:, :depth].tolist())):
                per.setdefault(k, []).append(((lv, tuple(ctx)), odds[i], weight[i]))
        sides.append({k: ([a for a, _, _ in v], np.array([b for _, b, _ in v]), np.array([w for _, _, w in v])) for k, v in per.items()})
    seen = {}
    for a, b in zip(*np.unique(c["own"].astype(np.int64) * 64 + c["rule"], return_counts=True)):
        seen.setdefault(int(a) // 64, {})[int(a) % 64] = int(b)
    sr.LAST = top = cand.shape[1]
    sr.G = (cand, kana, trust, sides, seen, tuple(map(float, t.split(","))), float(tol), groups)
    order = sorted(set(sides[0]) & set(sides[1]), key=lambda k: -len(sides[0][k][0]) * len(sides[1][k][0]))
    print(f"{time.time() - t0:.0f}s, {sum(len(n[0]) for s in sides for n in s.values()):,} rows", flush=True)
    with mp.get_context("fork").Pool(4) as pool:
        table = {k: v for k, v in pool.imap_unordered(one, order, chunksize=1) if v}
    d = {"table": table, "cand": cand, "kana": kana, "chars": [str(x) for x in z["chars"]], "groups": groups}
    d["often"] = [np.bincount(groups[s][c[f"rows{s}"][:, 1]], c[f"n{s}"]) for s in (0, 1)]  # how often each group stands beside a kanji
    pickle.dump(d, open(out, "wb"))
    parts = {p: sum(len(v[s][p]) for v in table.values() for s in (0, 1)) for p in ("g1", "x1", "g2", "x2")}
    print(f"{time.time() - t0:.0f}s; groups {many}, row price {row_price}, t {t}, price {tol}: {len(table)} kanji, {sum(parts.values()):,} contexts {parts}, "
          f"{sum(len(v[2]) for v in table.values()):,} answers, at most {max(max(v[3], v[4]) for v in table.values())} states", flush=True)  # fmt: skip
    cells = []
    for name, spec in (x.split("=") for x in tests):
        if spec.endswith(".pkl"):
            y = pickle.load(open(spec, "rb"))
            win, rule = np.array([x for n in y for x in n[4]]), np.array([x for n in y for x in n[5]])
            cells.append("%s %.2f / %.2f" % (name, *(100 * q for q in judge(y, sr.play_groups(d, win, rule), kana, cand)[:2])))
            continue
        path, prefix = spec.split(":")
        f = np.load(path)
        for v, title in enumerate(("line", "Chromium")):
            i = np.flatnonzero((f[prefix + ".view"] == v) & (f[prefix + ".y"] >= 0))[:60000]
            y, g = f[prefix + ".y"][i], sr.play_groups(d, f[prefix + ".win"][i], f[prefix + ".rule"][i].astype(int))
            cells.append(f"{name} {title} {(g == y).mean():.2%} / {((g != y) & (g != top)).mean():.2%}")
    print("     " + "  ".join(cells), f"\n{time.time() - t0:.0f}s", flush=True)
