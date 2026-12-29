"""The answers of a table, counted from places whose reading is known, and the finished table as the font builder reads it.

usage: answers.py count states.pkl out.npz name=places.npz:name|squeezed.npz ...
       answers.py write states.pkl counts.npz[,counts.npz ...] out.json running=places.npz:name ... [test-name=places.npz:name ...]

states.pkl: of ../ml/count-transformer/to_table.py, which turns what stands on the left and what stands on the right into a state each. What a
pair of states reads as comes from counting: the networks' own answer weighs only as much as PRIOR places. An answer may also be to hide the ruby. An answer
is kept if it saves errors, and by more than chance; a missing ruby costs BARE of a wrong one. A pair never met gets the networks' answer if
they are sure enough. "running": plain sentences, to find the state each kanji is in most often. On the other sets it prints how the readings
change. squeezed.npz: of squeeze.py. With ALONE=1 (places.py) no reading of the rules is counted, for ../ml/common/finish.py.

out.json: {"groups": for left and right {character: group}, "unknown": the group of all others, "often": how often each group stands there,
"table": {kanji: {"left": side, "right": side, "states": [left, right], "answers": [[reading of the rules, left state, right state, reading], ...]}}}
A side is as in ../ml/common/merge.py, with characters for their numbers: "x2": {"nearest next": state} (two characters, no space), "g2":
{"3,17": state}.
"""

import json
import os
import pickle
import sys
from collections import Counter, defaultdict

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../common"))
from places import W, read_places
from rules import BARE as NO_RUBY
from squeeze import read_squeezed

# how much a place of each set counts. The sets are made in make_table.sh. Sentences whose readings a person has checked count more than the
# many others ("more..."), so that where they differ the checked ones win
WEIGHTS = {"cc": 5, "wiki": 5, "words": 20, "names": 2, "tatoeba": 5, "novels": 10, "newwords": 2, "newnames": 0.3, "han": 20}
MORE = 1
RUNNING = ("cc", "wiki")  # sets of plain sentences
PRIOR = 3
BARE = 0.25  # so a reading is shown if it is right 75% of the time, as in learn.py
DOUBT, HIDE_DOUBT = 1, 2  # standard errors by which an answer must save errors; the same for one that hides a reading
MEND, FILL = 0.85, 0.75  # how sure the networks must be for their answer to count where the rules show a reading / none
OVER, GIVE, CARE = 0.92, 0.75, 0.1  # the same for pairs never met, and in how many places such an answer must be expected to matter
PER_KANJI = 10  # errors a kanji must save in 1,000 of its places, or it loses its table: looking it up takes time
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
    """every pair of characters beside a kanji is looked up once, not at every place"""
    save = {}
    for name, spec in (x.split("=") for x in specs):
        if spec.endswith(".npz"):
            kanji, sides, rule, y, n = read_squeezed(spec)
        else:
            win, y, rule, _ = read_places(spec)
            win, n = win.astype(np.int64), None
            kanji, sides = win[:, W], ((win[:, W - 1], win[:, W - 2]), (win[:, W + 1], win[:, W + 2]))
        if os.environ.get("ALONE"):
            rule = np.full(len(y), d["cand"].shape[1])
        st = []
        for s, (near, far) in enumerate(sides):
            key, inv = np.unique(kanji << 32 | near << 16 | far, return_inverse=True)
            v = [d["table"].get(k) for k in (key >> 32).tolist()]
            one = [-1 if t is None else state(t[s], d["groups"][s], a, b) for t, a, b in zip(v, (key >> 16 & 65535).tolist(), (key & 65535).tolist())]
            st.append(np.array(one)[inv])
        ok, key = st[0] >= 0, 0
        for col, room in zip((kanji, rule, *st, y), BASE):
            key = key * room + col[ok].astype(np.int64)
        key, inv = np.unique(key, return_inverse=True)
        save |= {name + ".key": key, name + ".n": np.bincount(inv, None if n is None else n[ok])}
        print(f"{name}: {len(key)} cells, {save[name + '.n'].sum():.0f} places", flush=True)
    np.savez(out, **save)


def read_counts(paths, weights):
    """-> the counts, the weight of each set"""
    c = {}
    for p in paths.split(","):
        with np.load(p) as f:
            c |= {k: f[k] for k in f.files}
    names = [k[:-4] for k in c if k.endswith(".key")]
    return c, {**weights, **{k: MORE for k in names if k.startswith("more")}}


class Says:
    """what the networks answer for a pair of states"""

    def __init__(self, d):
        rows, sure, often = d["said"]
        self.top = d["cand"].shape[1]
        kana = np.array([str(x) for x in d["kana"]] + ["~"], object)
        one = np.array([x != "~" and "/" not in x for x in kana])  # readings of one kanji
        ok = one[d["cand"][rows[:, 0], rows[:, 3]]]
        rows, sure, often = rows[ok].astype(np.int64), sure[ok], often[ok]
        key = rows[:, 0] << 14 | rows[:, 1] << 7 | rows[:, 2]
        o = np.argsort(key)
        self.key, self.rows, self.sure, self.often = key[o], rows[o], sure[o], often[o]

    def ask(self, k, r, a, b):
        """kanji, slot the rules show, states -> the slot to show"""
        key = k << 14 | a << 7 | b
        at = np.searchsorted(self.key, key).clip(max=len(self.key) - 1)
        hit = (self.key[at] == key) & (self.sure[at] > np.where(r == self.top, FILL, MEND))
        return np.where(hit, self.rows[at, 3], r)


def choose(d, c, weights, says):
    """-> kanji: answers, without kanji that are not worth it; the cells met"""
    top = d["cand"].shape[1]
    keys = np.concatenate([c[s + ".key"] for s in weights])
    n = np.concatenate([c[s + ".n"] * w for s, w in weights.items()])
    raw = np.concatenate([c[s + ".n"] * w * w for s, w in weights.items()])
    keys, inv = np.unique(keys, return_inverse=True)
    n, raw = np.bincount(inv, n), np.bincount(inv, raw)
    y = (keys & 31).astype(int)
    cells, inv = np.unique(keys >> 5, return_inverse=True)
    N, V = np.zeros((len(cells), top)), np.zeros((len(cells), top))
    N[inv, y], V[inv, y] = n, raw
    T, r = N.sum(1), ((cells >> 14) & 31).astype(int)
    right = np.where(r < top, N[np.arange(len(r)), np.minimum(r, top - 1)], 0)
    now = np.where(r == top, T * BARE, T - right)  # what the rules' reading costs
    net = says.ask(cells >> 19, r, cells >> 7 & 127, cells & 127)
    C = np.where(np.eye(top + 1, top, dtype=bool), 0, 1.0)  # cost of showing (row) where a reading is right (column)
    C[top] = BARE
    C = np.vstack([C, np.ones(top)])  # a reading without a slot
    save = now[:, None] - np.c_[T[:, None] - N, T * BARE]
    # where the networks keep a bare kanji bare, any reading must first earn PRIOR * BARE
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
    for s in RUNNING:
        for x, m in zip((c[s + ".key"] >> 24).tolist(), c[s + ".n"].tolist()):
            seen[x] += m
    return {k: v for k, v in rows.items() if saved[k] >= PER_KANJI / 1000 * seen[k]}, cells


def unmet(c, weights, says, cells):
    """answers for pairs of states never met. How often one matters: how often the pair is expected, times how often the rules show this
    reading where the kanji has the one the networks give"""
    keys = np.concatenate([c[s + ".key"] for s in weights])
    n = np.concatenate([c[s + ".n"] * min(w, 1) for s, w in weights.items()])
    krj, inv = np.unique((keys >> 24) << 10 | (keys >> 19 & 31) << 5 | keys & 31, return_inverse=True)
    m = np.bincount(inv, n)
    k, r, j = krj >> 10, krj >> 5 & 31, krj & 31
    _, inv = np.unique(k << 5 | j, return_inverse=True)
    share = m / np.bincount(inv, m)[inv]
    out, top, mine = defaultdict(list), says.top, says.rows[:, 0] << 5 | says.rows[:, 3]
    for r0 in range(top + 1):  # one reading of the rules at a time
        w = (r == r0) & (j != r0)
        if not w.any():
            continue
        have, part = (k[w] << 5 | j[w]), share[w]
        o = np.argsort(have)
        have, part = have[o], part[o]
        at = np.searchsorted(have, mine).clip(max=len(have) - 1)
        rows = says.rows[(have[at] == mine) & (says.sure > (GIVE if r0 == top else OVER)) & (says.often * part[at] >= CARE)]
        rows = rows[~np.isin(((rows[:, 0] << 5 | r0) << 7 | rows[:, 1]) << 7 | rows[:, 2], cells)]
        for x, u, v, y in rows.tolist():
            out[x].append((r0, u, v, y))
    return out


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
        c, weights = read_counts(rest[0], WEIGHTS)
        says = Says(d)
        rows, cells = choose(d, c, weights, says)
        for k, more in unmet(c, weights, says, cells).items():
            rows[k] = rows.get(k, []) + more
        del d["said"]
        d["table"] = {k: tidy((v[0], v[1], rows[k]), d["groups"]) for k, v in d["table"].items() if k in rows}
        quiet(d, [x.split("=")[1] for x in rest[2:] if x.startswith("running=")])
        export(d, rest[1])
        score(d, [x for x in rest[2:] if not x.startswith("running=")])
