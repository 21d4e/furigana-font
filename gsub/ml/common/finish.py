"""The finished table of a machine-learning font: the answers, from what the network says and from counting in the texts.

usage: finish.py table.pkl counts.npz[,counts.npz ...] out.json running=places.npz:name ... [test-name=places.npz:name ...]
table.pkl, counts.npz: made by ../../rule-ml/answers.py count and ../count-transformer/to_table.py, or both by ../vq/states.py table.
"running": plain sentences, to find the state each kanji is in most often

A pair of states met T times, N times with reading j, to which the network gives the chance p: shown if (N + PRIOR p) / (T + PRIOR) > SHOW.
A pair never met: shown if p > LONE. Every left state has a default, a reading or no ruby, and only pairs that differ from it are written.
Pairs expected fewer than CARE times get the default whatever the network says: that keeps the table small.
out.json is that of ../../rule-ml/answers.py, but right state -1 stands for all others (the default), and an answer may be to show no ruby."""

import os
import pickle
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE + "/../../rule-ml", HERE + "/../../common"]
import answers as A
import numpy as np

# how much a place of each set counts. The sets are made in networks.sh. Checked sentences count more than the many others ("more..."), as in answers.py
WEIGHTS = {"cc": 3, "wiki": 3, "novels": 3, "tatoeba": 3, "words": 5, "names": 1, "real": 0.5, "han": 5, "newcc": 3, "newwiki": 3}
PRIOR, SHOW, LONE, CARE = (float(os.environ.get(k, v)) for k, v in (("PRIOR", 3), ("SHOW", 0.75), ("LONE", 0.75), ("CARE", 0.3)))


def decide(d, c, weights):
    """-> pairs (kanji, slot of the rules, left, right as one number), what each shows (top = no ruby), how often it is expected"""
    top = d["cand"].shape[1]
    rows, sure, expected = d["said"]
    net = ((rows[:, 0].astype(np.int64) << 5 | top) << 7 | rows[:, 1]) << 7 | rows[:, 2]
    keys = np.concatenate([c[s + ".key"] for s in weights])
    n = np.concatenate([c[s + ".n"] * w for s, w in weights.items()])
    keys, inv = np.unique(keys, return_inverse=True)
    n, met = np.bincount(inv, n), np.unique(keys >> 5)
    N = np.zeros((len(met), top), np.float32)
    N[np.searchsorted(met, keys >> 5), keys & 31] = n
    T, often = N.sum(1), np.zeros(len(met), np.float32)
    at = np.searchsorted(met, net).clip(max=len(met) - 1)
    hit = met[at] == net
    N[at[hit], rows[hit, 3]] += PRIOR * sure[hit]
    often[at[hit]] = expected[hit]
    j = N.argmax(1)
    j = np.where(N[np.arange(len(j)), j] > SHOW * (T + PRIOR), j, top)
    keys = np.concatenate([met, net[~hit]])
    o = np.argsort(keys)
    return keys[o], np.concatenate([j, np.where(sure > LONE, rows[:, 3], top)[~hit]])[o], np.concatenate([np.maximum(often, T), expected[~hit]])[o]


def rows_of(d, keys, says, often):
    """-> kanji: [(slot of the rules, left, right or -1, slot)]"""
    top = d["cand"].shape[1]
    m = often >= CARE
    k, s = keys[m], says[m]
    left, of = np.unique(k >> 7, return_inverse=True)
    full = np.bincount(of * 32 + s, minlength=len(left) * 32).reshape(-1, 32).argmax(1)
    out = defaultdict(list)
    for x, j in zip(left[full != top].tolist(), full[full != top].tolist()):
        out[x >> 12].append((top, x & 127, -1, j))
    differ = s != full[of]
    for x, j in zip(k[differ].tolist(), s[differ].tolist()):
        out[x >> 19].append((top, x >> 7 & 127, x & 127, j))
    return {x: v for x, v in out.items() if any(r[3] != top for r in v)}


def tidy(v, groups):
    """answers.py's tidy, which does not know of defaults: states told apart by nothing become one"""
    sides, rows = [v[0], v[1]], v[2]
    for _ in range(3):
        for s in (0, 1):
            says = defaultdict(set)
            for x in rows:
                if x[1 + s] >= 0:
                    says[x[1 + s]].add((x[0], x[2 - s], x[3]))
            number, new = {frozenset(): 0}, {-1: -1}
            for a in sorted(says):
                new[a] = number.setdefault(frozenset(says[a]), len(number))
            to = lambda a: new.get(a, 0)  # noqa: B023, E731
            sides[s] = A.renumber(sides[s], to)
            rows = sorted({(x[0], to(x[1]), x[2], x[3]) if s == 0 else (x[0], x[1], to(x[2]), x[3]) for x in rows})
    return (*shorter(sides, groups), rows, *(max(1, 1 + max(x[1 + s] for x in rows)) for s in (0, 1)))


def shorter(sides, groups):
    """contexts that say what a shorter one says are dropped (the second half of answers.py's tidy)"""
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
    return out


def score(d, specs):
    top, says, total = d["cand"].shape[1], A.index(d["table"]), 0
    for name, spec in (x.split("=") for x in specs):
        win, y, _, view = A.read_places(spec)
        g = np.array([says[k].get((top, a, b), says[k].get((top, a, -1), top)) if k in says else top for k, (a, b) in zip(win[:, 4].tolist(), A.states(d, win).tolist())])
        for v, title in enumerate(("whole line", "Chromium")):
            m = view == v
            w, b = np.mean((g[m] != y[m]) & (g[m] != top)), np.mean(g[m] == top)
            total += (w + b / 4) / 2 / len(specs)
            print(f"{name}, {title}: wrong {w:.2%}, bare {b:.2%}", flush=True)
    print(f"wrong + bare / 4, mean: {total:.3%}")


if __name__ == "__main__":
    path, counts, out, *rest = sys.argv[1:]
    d = pickle.load(open(path, "rb"))
    rows = rows_of(d, *decide(d, *A.read_counts(counts, WEIGHTS)))
    del d["said"]
    d["table"] = {k: tidy((v[0], v[1], rows[k]), d["groups"]) for k, v in d["table"].items() if k in rows}
    A.quiet(d, [x.split("=")[1] for x in rest if x.startswith("running=")])
    print(f"{sum(len(v[2]) for v in d['table'].values()):,} rules, {sum(x[2] < 0 for v in d['table'].values() for x in v[2]):,} of them defaults")
    A.export(d, out)
    score(d, [x for x in rest if not x.startswith("running=")])
