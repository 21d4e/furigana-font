"""Drop the context rows of a pruned table (side_prune.py) that do not earn their place: at every counted place, what would the table say without this row?

usage: side_trim.py in.pkl out.pkl weights least rounds name=places.npz:prefix ...      weights, least: as in side_prune.py
A row stays if the errors it saves over the next row that fits are more than least.  Rows never met go."""

import pickle
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
import numpy as np
from side_prune import index, places, tidy
from side_rules import W


def chain(t, at, a, b):
    """[(part, context, state)] of the rows that fit, the first that speaks in front"""
    out = []
    if a == 0:
        return [("own", None, t["own"][0])]
    g, h = int(at[a]), int(at[b])
    if b:
        if (a, b) in t["x2"]:
            out.append(("x2", (a, b), t["x2"][a, b]))
        if (g, h) in t["g2"]:
            out.append(("g2", (g, h), t["g2"][g, h]))
    if a in t["x1"]:
        out.append(("x1", a, t["x1"][a][b != 0]))
    if g in t["g1"]:
        out.append(("g1", g, t["g1"][g][b != 0]))
    return [*out, ("own", None, t["own"][1])]


def worth(job):
    path, spec = job
    d = pickle.load(open(path, "rb"))
    top, table, at, says = d["cand"].shape[1], d["table"], d["groups"], index(d)
    win, rule, y, _ = places(spec)
    cost = lambda g, t: 0 if g == t else 1 / 3 if g == top else 1.0  # noqa: E731
    saved, memo = defaultdict(float), {}
    for x, r, t in zip(win.tolist(), rule.tolist(), y.tolist()):
        k = x[W]
        if k not in table:
            continue
        two = []
        for s, key in ((0, (k, x[W - 1], x[W - 2])), (1, (k, x[W + 1], x[W + 2]))):
            c = memo.get((s, key))
            if c is None:
                c = memo[s, key] = chain(table[k][s], at[s], *key[1:])
            two.append(c)
        a, b = two[0][0][2], two[1][0][2]
        now = says[k].get((r, a, b), r)
        for s in (0, 1):
            c = two[s]
            if len(c) > 1:
                other = says[k].get((r, c[1][2], b) if s == 0 else (r, a, c[1][2]), r)
                if other != now:
                    saved[k, s, c[0][0], c[0][1]] += cost(other, t) - cost(now, t)
    return dict(saved)


if __name__ == "__main__":
    src, out, weights, least, rounds, *specs = sys.argv[1:]
    weights = {k: float(v) for k, v in (x.split("=") for x in weights.split(","))}
    for _ in range(int(rounds)):
        G = defaultdict(float)
        with ProcessPoolExecutor(4) as pool:
            for w, one in zip([weights[x.split("=")[0]] for x in specs], pool.map(worth, [(src, x.split("=")[1]) for x in specs])):
                for key, g in one.items():
                    G[key] += w * g
        d = pickle.load(open(src, "rb"))
        before = sum(len(v[s][p]) for v in d["table"].values() for s in (0, 1) for p in ("g1", "x1", "g2", "x2"))
        for k, v in list(d["table"].items()):
            two = [{p: x if p == "own" else {c: z for c, z in x.items() if G.get((k, s, p, c), 0) > float(least)} for p, x in v[s].items()} for s in (0, 1)]
            met = [{0, *two[s]["own"], *two[s]["x2"].values(), *two[s]["g2"].values(), *(z for p in ("x1", "g1") for t in two[s][p].values() for z in t)} for s in (0, 1)]
            rows = [x for x in v[2] if x[1] in met[0] and x[2] in met[1]]
            if rows:
                d["table"][k] = tidy((*two, rows, 0, 0), d["groups"])
            else:
                del d["table"][k]
        pickle.dump(d, open(out, "wb"))
        src = out
        after = sum(len(v[s][p]) for v in d["table"].values() for s in (0, 1) for p in ("g1", "x1", "g2", "x2"))
        print(f"{len(d['table'])} kanji, contexts {before} -> {after}, {sum(len(v[2]) for v in d['table'].values())} answers", flush=True)
