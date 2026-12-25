"""Which answers of a table of side_gtable.py earn their place?  Every answer (kanji, the rules' reading, left state, right state -> reading) is counted on places
whose reading is known; those that do not help are dropped, then whole kanji whose answers help too little for the time their two cells cost.

usage: side_prune.py count table.pkl out.npz name=places.npz:prefix[:most] ...
       side_prune.py try table.pkl counts.npz weights least,... per-kanji,... dev: name=places.npz:prefix ... names=names.pkl
       side_prune.py write table.pkl counts.npz weights least per-kanji out.pkl
weights: name=weight,... of the counted sets.  least: an answer must save more than this many errors (a missing ruby counts as a third of one); -: keep answers never met.
per-kanji: a kanji must save this many errors in 1,000 of its places in the sets named text (cc and wiki)."""

import pickle
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
import numpy as np
from side_rules import W, state

TEXT = ("cc", "wiki")


def index(d):
    return {k: {(r, a, b): j for r, a, b, j in v[2]} for k, v in d["table"].items()}


def states(d, win):
    """the two states at every place (-1: a kanji without a table)"""
    at, memo, out = d["groups"], {}, np.full((len(win), 2), -1, np.int16)
    for n, x in enumerate(win.tolist()):
        v = d["table"].get(x[W])
        if v is not None:
            for s, key in ((0, (x[W], x[W - 1], x[W - 2])), (1, (x[W], x[W + 1], x[W + 2]))):
                y = memo.get((s, key))
                if y is None:
                    y = memo[s, key] = state(v[s], at[s], *key[1:])
                out[n, s] = y
    return out


def cost(g, y, top):
    return np.where(g == y, 0, np.where(g == top, 1 / 3, 1.0))


def places(spec):
    path, prefix, *most = spec.split(":")
    f = np.load(path)
    i = np.flatnonzero(f[prefix + ".y"] >= 0)
    if most:
        i = i[np.random.default_rng(1).permutation(len(i))[: int(most[0])]]
    return f[prefix + ".win"][i], f[prefix + ".rule"][i].astype(int), f[prefix + ".y"][i].astype(int), f[prefix + ".view"][i]


def count(job):
    path, spec = job
    d = pickle.load(open(path, "rb"))
    top, says, saved, met, seen = d["cand"].shape[1], index(d), defaultdict(float), defaultdict(int), defaultdict(int)
    win, rule, y, _ = places(spec)
    st = states(d, win)
    k = win[:, W]
    new = np.array([says[a].get((r, *s), r) if a in says else r for a, r, s in zip(k.tolist(), rule.tolist(), st.tolist())])
    gain = cost(rule, y, top) - cost(new, y, top)
    for n in np.flatnonzero(new != rule):
        key = (int(k[n]), int(rule[n]), *st[n].tolist())
        saved[key] += gain[n]
        met[key] += 1
    for a, b in zip(*np.unique(k, return_counts=True)):
        seen[int(a)] = int(b)
    keys = list(met)
    return np.array(keys).reshape(-1, 4), np.array([saved[x] for x in keys]), np.array([met[x] for x in keys]), np.array(list(seen.items()))


def choose(d, c, weights, least, per_kanji):
    G, seen = defaultdict(float), defaultdict(float)
    for s, w in weights.items():
        for key, g in zip(map(tuple, c[s + ".key"].tolist()), c[s + ".saved"]):
            G[key] += w * g
        if s in TEXT:
            for k, n in c[s + ".seen"].tolist():
                seen[k] += n
    keep_unmet, least = least.endswith("-"), float(least.rstrip("-"))
    table = {}
    for k, v in d["table"].items():
        rows = [x for x in v[2] if (G[k, *x[:3]] > least if (k, *x[:3]) in G else keep_unmet)]
        if rows and sum(max(0, G.get((k, *x[:3]), 0)) for x in rows) >= per_kanji / 1000 * seen.get(k, 0):
            table[k] = (v[0], v[1], rows, *v[3:])
    return table, seen


def tidy(v, groups):
    """states no answer tells apart become one, those in no answer 0; contexts that then say what a shorter one says are dropped"""
    sides, rows = [v[0], v[1]], v[2]
    for _ in range(3):  # merging on one side can make states alike on the other
        for s in (0, 1):
            says = defaultdict(set)
            for x in rows:
                says[x[1 + s]].add((x[0], x[2 - s], x[3]))
            number, new = {frozenset(): 0}, {}
            for a in sorted(says):
                new[a] = number.setdefault(frozenset(says[a]), len(number))
            to = lambda a: new.get(a, 0)  # noqa: B023, E731
            sides[s] = {p: tuple(map(to, t)) if p == "own" else {c: tuple(map(to, x)) if isinstance(x, tuple) else to(x) for c, x in t.items()} for p, t in sides[s].items()}
            rows = sorted({(x[0], to(x[1]), x[2], x[3]) if s == 0 else (x[0], x[1], to(x[2]), x[3]) for x in rows})
    out = []
    for t, at in zip(sides, groups):
        root = (t["own"][1],) * 2
        g1 = {g: x for g, x in t["g1"].items() if x != root}
        x1 = {c: x for c, x in t["x1"].items() if x != g1.get(int(at[c]), root)}
        under = defaultdict(set)
        for c, x in x1.items():
            under[int(at[c])].add(x[1])
        g2 = {c: x for c, x in t["g2"].items() if under[c[0]] | {g1.get(c[0], root)[1]} != {x}}
        x2 = {c: x for c, x in t["x2"].items() if x != g2.get((int(at[c[0]]), int(at[c[1]])), x1.get(c[0], g1.get(int(at[c[0]]), root))[1])}
        out.append({"own": t["own"], "g1": g1, "x1": x1, "g2": g2, "x2": x2})
    return (*out, rows, *(1 + max(x[1 + s] for x in rows) for s in (0, 1)))


if __name__ == "__main__":
    what, path, *rest = sys.argv[1:]
    d = pickle.load(open(path, "rb"))
    if what == "count":
        out, *specs = rest
        names, res = [x.split("=")[0] for x in specs], {}
        with ProcessPoolExecutor(4) as pool:
            for n, (key, saved, met, seen) in zip(names, pool.map(count, [(path, x.split("=")[1]) for x in specs])):
                res |= {n + ".key": key, n + ".saved": saved, n + ".met": met, n + ".seen": seen}
                print(f"{n}: {len(key)} answers met, {met.sum()} readings changed, {saved.sum():.0f} errors saved ({saved[saved > 0].sum():.0f} - {-saved[saved < 0].sum():.0f}) in {seen[:, 1].sum()} places", flush=True)
        np.savez(out, **res)
        sys.exit()
    c = np.load(rest[0])
    c = {k: c[k] for k in c.files}
    weights = {k: float(v) for k, v in (x.split("=") for x in rest[1].split(","))}
    if what == "write":
        d["table"], _ = choose(d, c, weights, rest[2], float(rest[3]))
        d["table"] = {k: tidy(v, d["groups"]) for k, v in d["table"].items()}
        pickle.dump(d, open(rest[4], "wb"))
        parts = sum(len(v[s][p]) for v in d["table"].values() for s in (0, 1) for p in ("g1", "x1", "g2", "x2"))
        print(f"{len(d['table'])} kanji, {parts} contexts, {sum(len(v[2]) for v in d['table'].values())} answers")
        sys.exit()
    from sidenet import judge

    top, dev = d["cand"].shape[1], []
    for name, spec in (x.split("=") for x in rest[4:]):
        if spec.endswith(".pkl"):
            y = pickle.load(open(spec, "rb"))
            win, rule = np.array([x for n in y for x in n[4]]), np.array([x for n in y for x in n[5]])
            dev.append((name, y, win, rule, None, states(d, win)))
        else:
            win, rule, y, view = places(spec)
            dev.append((name, y, win, rule, view, states(d, win)))

    def show(title, table, seen):
        says, line, total = index({"table": table}), [], []
        for name, y, win, rule, view, st in dev:
            new = np.array([says[k].get((r, *s), r) if k in says else r for k, r, s in zip(win[:, W].tolist(), rule.tolist(), st.tolist())])
            if view is None:
                a, b, _ = judge(y, new, d["kana"], d["cand"])
                line.append(f"{name} {a:.2%}/{b:.2%}")
                continue
            for v in (0, 1):
                g, t = new[view == v], y[view == v]
                line.append(f"{name}{'-' if v == 0 else '|'} {((g != t) & (g != top)).mean():.2%}/{((g != t) & (g == top)).mean():.2%}")
                total.append(cost(g, t, top).mean())
        share = sum(n for k, n in seen.items() if k in table) / max(1, sum(seen.values()))
        print(f"{title:14} {len(table):5} kanji ({share:4.0%} of text) {sum(len(v[2]) for v in table.values()):6} answers  cost {100 * np.mean(total):.3f}  " + "  ".join(line), flush=True)

    _, seen = choose(d, c, weights, "0", 0)
    show("rules alone", {}, seen)
    show("the whole table", d["table"], seen)
    for a in rest[2].split(","):
        for b in rest[3].split(","):
            show(f"{a} {b}", choose(d, c, weights, a, float(b))[0], seen)

