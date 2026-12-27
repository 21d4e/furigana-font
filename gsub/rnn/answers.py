"""The answers of a table, counted from places whose reading is known, and the finished table as the font builder reads it.

usage: answers.py count table.pkl out.npz name=places.npz:name ...
       answers.py write table.pkl counts.npz out.json running=places.npz:name ... [test-name=places.npz:name ...]

The network's states (what stands on the left, what stands on the right) stay. What a pair of states reads as comes from counting: the
network's own answer weighs only as much as PRIOR places. An answer may also be to hide the ruby. An answer is kept if it saves errors,
and by more than chance; a missing ruby costs BARE of a wrong one. "running": plain sentences, to find the state each kanji is in most often.
On the other sets it prints how the readings change. ALONE=1: for the font without rules (../rnn-only).

out.json: {"groups": for left and right {character: group}, "unknown": the group of all others, "often": how often each group stands there,
"table": {kanji: {"left": side, "right": side, "states": [left, right], "answers": [[reading of the rules, left state, right state, reading], ...]}}}
A side is as in table.py, with characters for their numbers: "x2": {"nearest next": state} (two characters, no space), "g2": {"3,17": state}.
"""

import json
import os
import pickle
import sys
from collections import Counter, defaultdict

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../common"))
from forked import forked
from places import W, read_places
from rules import BARE as NO_RUBY

# how much a place of each set counts. The sets are made in make_table.sh
WEIGHTS = {"cc": 1, "wiki": 1, "words": 5, "names": 2, "tatoeba": 1, "novels": 1, "newwords": 0.5, "newnames": 0.3, "han": 5}
RUNNING = ("cc", "wiki")  # sets of plain sentences
PRIOR = 3
BARE = 0.25  # so a reading is shown if it is right 75% of the time, as in learn.py
DOUBT, HIDE_DOUBT = 1, 3  # standard errors by which an answer must save errors; the same for one that hides a reading
UNMET = None  # least number of places expected of a pair of states never met in the texts for the network's own answer to be kept; None: never
PER_KANJI = 10  # errors a kanji must save in 1,000 of its places, or it loses its table: looking it up takes time
if os.environ.get("ALONE"):  # the sets of ../rnn-only/make_table.sh. Without the table a kanji has no ruby at all, so every kanji and every gain counts
    WEIGHTS = {"cc": 1, "wiki": 1, "novels": 1, "tatoeba": 1, "words": 5, "names": 1, "real": 0.5, "han": 5, "newcc": 1, "newwiki": 1}
    RUNNING, DOUBT, PER_KANJI, UNMET = ("newcc", "newwiki"), 0, 0, 1
BASE = np.array([1 << 13, 1 << 5, 1 << 7, 1 << 7, 1 << 5], np.int64)  # room for: kanji, slot of the rules, left, right, right slot


def state(side, at, a, b):
    """a, b: the numbers of the nearest and the next character"""
    if a == 0:
        return side["own"][0]
    if b:
        v = side["x2"].get((a, b), side["g2"].get((int(at[a]), int(at[b]))))
        if v is not None:
            return v
    v = side["x1"].get(a, side["g1"].get(int(at[a])))
    return side["own"][1] if v is None else v[b != 0]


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


def index(table):
    return {k: {(r, a, b): j for r, a, b, j in v[2]} for k, v in table.items()}


def count(d, out, specs):
    parts, save = 4, {}
    for name, spec in (x.split("=") for x in specs):
        win, y, rule, _ = read_places(spec)

        def job(n):
            w, r, t = win[n::parts], rule[n::parts], y[n::parts]  # noqa: B023
            st = states(d, w)
            ok, key = st[:, 0] >= 0, 0
            for col, room in zip((w[:, W], r, st[:, 0], st[:, 1], t), BASE):
                key = key * room + col[ok].astype(np.int64)
            return np.unique(key, return_counts=True)

        got = list(forked(job, parts))
        key, inv = np.unique(np.concatenate([k for k, _ in got]), return_inverse=True)
        save |= {name + ".key": key, name + ".n": np.bincount(inv, np.concatenate([m for _, m in got]))}
        print(f"{name}: {len(key)} cells, {save[name + '.n'].sum():.0f} places", flush=True)
    np.savez(out, **save)


def choose(d, c):
    """-> the table with new answers, without kanji that are not worth it"""
    top = d["cand"].shape[1]
    keys = np.concatenate([c[s + ".key"] for s in WEIGHTS])
    n = np.concatenate([c[s + ".n"] * w for s, w in WEIGHTS.items()])
    raw = np.concatenate([c[s + ".n"] * w * w for s, w in WEIGHTS.items()])
    keys, inv = np.unique(keys, return_inverse=True)
    n, raw = np.bincount(inv, n), np.bincount(inv, raw)
    y = (keys & 31).astype(int)
    cells, inv = np.unique(keys >> 5, return_inverse=True)
    N, V = np.zeros((len(cells), top)), np.zeros((len(cells), top))
    N[inv, y], V[inv, y] = n, raw
    T, r = N.sum(1), ((cells >> 14) & 31).astype(int)
    k, a, b = cells >> 19, (cells >> 7) & 127, cells & 127
    right = np.where(r < top, N[np.arange(len(r)), np.minimum(r, top - 1)], 0)
    now = np.where(r == top, T * BARE, T - right)  # what the rules' reading costs
    says = index(d["table"])
    net = np.array([says.get(x, {}).get((y, u, v), y) for x, y, u, v in zip(k.tolist(), r.tolist(), a.tolist(), b.tolist())])
    C = np.where(np.eye(top + 1, top, dtype=bool), 0, 1.0)  # cost of showing (row) where a reading is right (column)
    C[top] = BARE
    C = np.vstack([C, np.ones(top)])  # a reading without a slot
    save = now[:, None] - np.c_[T[:, None] - N, T * BARE]
    # where the network keeps a bare kanji bare, any reading must first earn PRIOR * BARE
    sure = net < top
    save[sure] += PRIOR * (C[r[sure], net[sure]][:, None] - np.c_[1 - np.eye(top)[net[sure]], np.full(sure.sum(), BARE)])
    save[~sure, :top] -= PRIOR * BARE
    j = save.argmax(1)
    gain = save[np.arange(len(j)), j]
    err = np.sqrt((V * (C[r] - C[j]) ** 2).sum(1))
    keep = (r <= top) & (j != r) & (gain > 0) & (gain - np.where(j == top, HIDE_DOUBT, DOUBT) * err > 0)
    rows, saved, seen = defaultdict(list), defaultdict(float), defaultdict(float)
    for x, b, g in zip(cells[keep].tolist(), j[keep].tolist(), gain[keep].tolist()):
        rows[x >> 19].append((x >> 14 & 31, x >> 7 & 127, x & 127, b))
        saved[x >> 19] += g
    if UNMET is not None:
        left, near, every = defaultdict(float), defaultdict(float), defaultdict(float)  # how often a kanji is in a state of one side; how often it is met
        for x, m in zip(cells.tolist(), T.tolist()):
            left[x >> 19, x >> 7 & 127] += m
            near[x >> 19, x & 127] += m
            every[x >> 19] += m
        met, added = set(cells.tolist()), 0
        for x, answers in says.items():
            for (y, u, v), slot in answers.items():
                if left[x, u] * near[x, v] >= UNMET * every[x] and ((x << 5 | y) << 7 | u) << 7 | v not in met and every[x]:
                    rows[x].append((y, u, v, slot))
                    added += 1
        print(f"{added} answers of the network for pairs of states never met")
    for s in RUNNING:
        for x, m in zip((c[s + ".key"] >> 24).tolist(), c[s + ".n"].tolist()):
            seen[x] += m
    return {k: (v[0], v[1], rows[k], *v[3:]) for k, v in d["table"].items() if k in rows and saved[k] >= PER_KANJI / 1000 * seen[k]}


def renumber(side, to):
    return {p: tuple(map(to, t)) if p == "own" else {c: tuple(map(to, x)) if isinstance(x, tuple) else to(x) for c, x in t.items()} for p, t in side.items()}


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
            sides[s] = renumber(sides[s], to)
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


def quiet(d, specs):
    """a cell in the font starts as state 0: let that be the state a kanji is in most often, so that little is written"""
    often = defaultdict(Counter)
    for spec in specs:
        win = read_places(spec)[0]
        for k, (a, b) in zip(win[:, W].tolist(), states(d, win).tolist()):
            if a >= 0:
                often[k, 0][a] += 1
                often[k, 1][b] += 1
    for k, v in d["table"].items():
        first = [often[k, s].most_common(1)[0][0] if often[k, s] else 0 for s in (0, 1)]
        to = [lambda a, f=f: 0 if a == f else f if a == 0 else a for f in first]
        d["table"][k] = (*(renumber(v[s], to[s]) for s in (0, 1)), sorted((r, to[0](a), to[1](b), j) for r, a, b, j in v[2]), *v[3:])


def export(d, out):
    chars, kana, cand = d["chars"], d["kana"], d["cand"]
    top, ch = cand.shape[1], lambda i: chars[i - 2]
    read = lambda k, r: NO_RUBY if r == top else kana[cand[k][r]]  # noqa: E731

    def side(t):
        return {"own": t["own"], "x2": {ch(a) + ch(b): v for (a, b), v in t["x2"].items()}, "g2": {f"{a},{b}": v for (a, b), v in t["g2"].items()},
                "x1": {ch(a): v for a, v in t["x1"].items()}, "g1": t["g1"]}  # fmt: skip

    table = {ch(k): {"left": side(v[0]), "right": side(v[1]), "states": v[3:], "answers": [(read(k, r), a, b, read(k, j)) for r, a, b, j in v[2]]} for k, v in d["table"].items()}
    groups = [{c: int(at[i + 2]) for i, c in enumerate(chars)} for at in d["groups"]]
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"groups": groups, "unknown": [int(at[1]) for at in d["groups"]], "often": [[int(n) for n in x] for x in d["often"]], "table": table}, f, ensure_ascii=False)
    print(f"{len(table)} kanji, {sum(len(v[s][p]) for v in d['table'].values() for s in (0, 1) for p in ('g1', 'x1', 'g2', 'x2'))} contexts, {sum(len(v[2]) for v in d['table'].values())} answers")


def score(d, specs):
    top, says = d["cand"].shape[1], index(d["table"])
    for name, spec in (x.split("=") for x in specs):
        win, y, rule, view = read_places(spec)
        new = np.array([says[k].get((r, *s), r) if k in says else r for k, r, s in zip(win[:, W].tolist(), rule.tolist(), states(d, win).tolist())])
        for v, title in enumerate(("whole line", "Chromium")):
            m = view == v
            cells = [f"wrong {np.mean((g != y[m]) & (g != top)):.2%}, bare {np.mean((g != y[m]) & (g == top)):.2%}" for g in (rule[m], new[m])]
            print(f"{name}, {title}: {cells[0]} -> {cells[1]}", flush=True)


if __name__ == "__main__":
    what, path, *rest = sys.argv[1:]
    d = pickle.load(open(path, "rb"))
    if what == "count":
        count(d, rest[0], rest[1:])
    elif what == "write":
        with np.load(rest[0]) as c:
            d["table"] = choose(d, {k: c[k] for k in c.files})
        d["table"] = {k: tidy(v, d["groups"]) for k, v in d["table"].items()}
        quiet(d, [x.split("=")[1] for x in rest[2:] if x.startswith("running=")])
        export(d, rest[1])
        score(d, [x for x in rest[2:] if not x.startswith("running=")])
