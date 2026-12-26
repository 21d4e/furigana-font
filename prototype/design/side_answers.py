"""The answers of a table of side_gtable.py, counted anew: its states (left and right of each kanji) stay, but what a pair of states reads as comes from
places whose reading is known, not from the network's scores. An answer may also be to hide the ruby.

usage: side_answers.py count table.pkl out.npz name=places.npz:prefix ...
       side_answers.py try table.pkl counts.npz weights least,... doubt,... dev: name=places.npz:prefix ... names=names.pkl
       side_answers.py write table.pkl counts.npz weights least doubt out.pkl
least: an answer must save more than this many errors (a missing ruby counts as a third of one).
doubt: errors saved, less this many times their standard error, must still be above 0.
HIDE=0: never hide.  PRIOR: the answer the network gave counts as so many places more (2).  BARE: what a missing ruby costs when answers are chosen (1/3; a reading is then
shown from 1 - BARE on, so 0.25 agrees with the rules' HIDE=0.75). The printed cost always takes 1/3.
HIDE_DOUBT, HIDE_LEAST: doubt and least for answers that hide a reading, if stricter.
PER_KANJI: a kanji must save this many errors in 1,000 of its places in the sets cc and wiki.
NET=0, NET=lone: what the same counting gives without the network's states (see states)."""

import os
import pickle
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
import numpy as np
from side_prune import cost, index, places, tidy
from side_prune import states as both_states
from side_rules import W

HIDE = os.environ.get("HIDE", "1") == "1"
BARE = float(os.environ.get("BARE", 1 / 3))
HIDE_DOUBT, HIDE_LEAST = float(os.environ.get("HIDE_DOUBT", 0)), float(os.environ.get("HIDE_LEAST", 0))
PER_KANJI = float(os.environ.get("PER_KANJI", 0))
PRIOR = float(os.environ.get("PRIOR", 2))
BASE = np.array([1 << 13, 1 << 5, 1 << 7, 1 << 7, 1 << 5], np.int64)  # kanji, the rules' reading, left, right, the right reading


NET = os.environ.get("NET", "1")


def states(d, win):
    """NET=0: every state is 0, so only the kanji and the rules' reading decide; NET=lone: only whether nothing stands on either side"""
    st = both_states(d, win)
    if NET == "1":
        return st
    lone = (win[:, W - 1] == 0) & (win[:, W + 1] == 0) if NET == "lone" else np.zeros(len(win), bool)
    return np.where(st >= 0, np.stack([lone, lone], 1).astype(st.dtype), st)


def pack(*cols):
    out = np.zeros(len(cols[0]), np.int64)
    for c, b in zip(cols, BASE[-len(cols) :] if len(cols) == 5 else BASE[: len(cols)]):
        out = out * b + c
    return out


def count(job):
    path, spec, part, parts = job
    d = pickle.load(open(path, "rb"))
    win, rule, y, _ = places(spec)
    at = slice(part, None, parts)
    win, rule, y = win[at], rule[at], y[at]
    st = states(d, win)
    ok = st[:, 0] >= 0
    return np.unique(pack(win[ok, W].astype(np.int64), rule[ok], st[ok, 0], st[ok, 1], y[ok]), return_counts=True)


def choose(d, c, weights, least, doubt):
    top = d["cand"].shape[1]
    keys = np.concatenate([c[s + ".key"] for s in weights])
    n = np.concatenate([c[s + ".n"] * w for s, w in weights.items()])
    raw = np.concatenate([c[s + ".n"] * w * w for s, w in weights.items()])
    keys, inv = np.unique(keys, return_inverse=True)
    n, raw = np.bincount(inv, n), np.bincount(inv, raw)
    cell, y = keys >> 5, (keys & 31).astype(int)
    cells, inv = np.unique(cell, return_inverse=True)
    N, V = np.zeros((len(cells), top)), np.zeros((len(cells), top))
    N[inv, y], V[inv, y] = n, raw
    T, r = N.sum(1), ((cells >> 14) & 31).astype(int)
    right = np.where(r < top, N[np.arange(len(r)), np.minimum(r, top - 1)], 0)
    own = np.where(r == top, T * BARE, T - right)
    k, a, b = cells >> 19, (cells >> 7) & 127, cells & 127
    says = index(d) if NET == "1" else {}
    net = np.array([says.get(x, {}).get((y, u, v), y) for x, y, u, v in zip(k.tolist(), r.tolist(), a.tolist(), b.tolist())])
    C = np.where(np.eye(top + 1, top, dtype=bool), 0, 1.0)  # cost of showing (row) where a reading is right (column)
    C[top] = BARE
    C = np.vstack([C, np.ones(top)])  # a reading not among the kanji's own
    save = own[:, None] - np.c_[T[:, None] - N, T * BARE]
    # the network's word counts as PRIOR places; where it keeps a bare kanji bare, any change must first earn PRIOR * BARE
    sure = net < top
    save[sure] += PRIOR * (C[r[sure], net[sure]][:, None] - np.c_[1 - np.eye(top)[net[sure]], np.full(sure.sum(), BARE)])
    save[~sure, :top] -= PRIOR * BARE
    if not HIDE:
        save[:, top] = -1e9
    j = save.argmax(1)
    gain = save[np.arange(len(j)), j]
    err = np.sqrt((V * (C[r] - C[j]) ** 2).sum(1))
    keep = (r <= top) & (j != r) & (gain > least) & (gain - np.where(j == top, max(doubt, HIDE_DOUBT), doubt) * err > 0) & ((j < top) | (gain > HIDE_LEAST))
    rows = defaultdict(list)
    for x, b in zip(cells[keep].tolist(), j[keep].tolist()):
        rows[x >> 19].append((x >> 14 & 31, x >> 7 & 127, x & 127, b))
    if PER_KANJI:  # what a kanji's answers save must pay for the time its two cells cost wherever it stands
        saved, seen = defaultdict(float), defaultdict(float)
        for x, g in zip(k[keep].tolist(), gain[keep].tolist()):
            saved[x] += g
        for s in ("cc", "wiki"):
            for x, m in zip((c[s + ".key"] >> 24).tolist(), c[s + ".n"].tolist()):
                seen[x] += m
        rows = {x: v for x, v in rows.items() if saved[x] >= PER_KANJI / 1000 * seen[x]}
    return {k: (v[0], v[1], rows[k], *v[3:]) for k, v in d["table"].items() if k in rows}


if __name__ == "__main__":
    what, path, *rest = sys.argv[1:]
    if what == "count":
        out, *specs = rest
        P, res = 4, defaultdict(list)
        jobs = [(path, x.split("=")[1], i, P) for x in specs for i in range(P)]
        with ProcessPoolExecutor(int(os.environ.get("PROCS", 4))) as pool:
            for (n, _), got in zip([(x.split("=")[0], i) for x in specs for i in range(P)], pool.map(count, jobs)):
                res[n].append(got)
        save = {}
        for n, parts in res.items():
            key, inv = np.unique(np.concatenate([k for k, _ in parts]), return_inverse=True)
            save |= {n + ".key": key, n + ".n": np.bincount(inv, np.concatenate([m for _, m in parts]))}
            print(f"{n}: {len(key)} cells, {save[n + '.n'].sum():.0f} places", flush=True)
        np.savez(out, **save)
        sys.exit()
    d = pickle.load(open(path, "rb"))
    c = np.load(rest[0])
    c = {k: c[k] for k in c.files}
    weights = {k: float(v) for k, v in (x.split("=") for x in rest[1].split(","))}
    if what == "write":
        d["table"] = {k: tidy(v, d["groups"]) for k, v in choose(d, c, weights, float(rest[2]), float(rest[3])).items()}
        pickle.dump(d, open(rest[4], "wb"))
        parts = sum(len(v[s][p]) for v in d["table"].values() for s in (0, 1) for p in ("g1", "x1", "g2", "x2"))
        print(f"{len(d['table'])} kanji, {parts} contexts, {sum(len(v[2]) for v in d['table'].values())} answers")
        sys.exit()
    from sidenet import judge

    top, dev = d["cand"].shape[1], []
    for name, spec in (x.split("=") for x in rest[4:]):
        if spec.endswith(".pkl"):
            y = pickle.load(open(spec, "rb"))
            win, rule, view = np.array([x for n in y for x in n[4]]), np.array([x for n in y for x in n[5]]), None
        else:
            win, rule, y, view = places(spec)
        dev.append((name, y, win, rule, view, states(d, win)))

    def show(title, table):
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
        hides = sum(x[3] == top for v in table.values() for x in v[2])
        print(f"{title:10} {len(table):5} kanji ({sum((np.isin(x[2][:, W], list(table))).sum() for x in dev if x[4] is not None) / sum(len(x[2]) for x in dev if x[4] is not None):.0%} of places) {sum(len(v[2]) for v in table.values()):6} answers ({hides} hide)  cost {100 * np.mean(total):.3f}  " + "  ".join(line), flush=True)

    show("rules", {})
    for a in rest[2].split(","):
        for b in rest[3].split(","):
            show(f"{a} {b}", choose(d, c, weights, float(a), float(b)))
