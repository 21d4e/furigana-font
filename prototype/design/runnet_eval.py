"""Rules, and rules with runnet.py's tables where the rules show nothing and a kanji stands beside.

usage: runnet_eval.py rules.pkl names.json tables.npz[,tables.npz...] name=texts.jsonl[:start:end] ...
names.json: [[name, [readings], ...], ...] from a dictionary nobody learned from; a name is right when the whole of its ruby is one of them.
"""

import json
import pickle
import sys

import numpy as np

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from chromium_view import chromium_runs
from distill import is_han, load, predict
from kana import canon
from runnet import Tables

BARE = "?"
rules_path, names_path, tables, *sets = sys.argv[1:]
idx = {k: (rs[0][3], {(t, a, b): r for t, a, b, r in rs[1:]}) for k, rs in pickle.load(open(rules_path, "rb")).items()}
nets = {p.rsplit("/", 1)[-1][:-4]: Tables(p) for p in tables.split(",")}
kana_of = lambda r: "" if r in (None, "~", BARE) else r.split("/")[0]  # noqa: E731


def runs(t):
    a = 0
    for i in range(len(t) + 1):
        if i == len(t) or not is_han(t[i]):
            if i - a > 1:
                yield a, i
            a = i + 1


def fill(net, t, base):  # what the network would put where the rules show nothing: place -> (reading, how sure)
    out = {}
    for a, b in runs(t):
        if any(base[i] == BARE for i in range(a, b)):
            for i in range(a, b):
                if base[i] == BARE:
                    out[i] = net.read(t[a:b], i - a)
    return out


def paired(t, got):  # two kanji, one without a reading: none is shown (PAIR in build_combined.py)
    for a, b in runs(t):
        if b - a == 2 and BARE in got[a:b]:
            got[a:b] = [BARE, BARE]
    return got


def table(title, texts, judge):
    base = [(t, [(predict(idx, t, i, "any") or BARE) if is_han(c) else None for i, c in enumerate(t)], g) for t, g in texts]
    rows = [("rules", [list(b) for _, b, _ in base])]
    for name, net in nets.items():
        fills = [fill(net, t, b) for t, b, _ in base]
        for th in (0.7, 0.8, 0.9):
            rows.append((f"+ {name} > {th}", [[f[i][0] if i in f and f[i][1] > th and f[i][0] else r for i, r in enumerate(b)] for (_, b, _), f in zip(base, fills)]))
    print(title)
    for name, got in rows:
        c = np.zeros(3, int)
        for (t, _, g), r in zip(base, got):
            c += judge(t, paired(t, r), g)
        print(f"   {name:22} {c[0] / c.sum():7.2%} right {c[1] / c.sum():7.2%} wrong {c[2] / c.sum():7.2%} bare   of {c.sum()}", flush=True)


def by_kanji(t, got, lab):
    c = [0, 0, 0]
    for g, r in zip(got, lab):
        if r:
            c[2 if g == BARE else int(g != r)] += 1
    return c


def by_name(t, got, readings):
    if BARE in got:
        return [0, 0, 1]
    ok = canon("".join(map(kana_of, got))) in {canon(r) for r in readings}
    return [int(ok), int(not ok), 0]


names = [x for x in json.load(open(names_path)) if all(c in idx for c in x[0])]
if names:
    table("names of another dictionary, whole names", [x[:2] for x in names], by_name)
    for kind in ("place", "station", "surname", "person", "fem", "masc"):
        table(f"  of them {kind}", [x[:2] for x in names if kind in x[2]], by_name)
for s in sets:
    title, spec = s.split("=")
    path, *cut = spec.split(":")
    texts = load(path)
    texts = texts[int(cut[0]) : int(cut[1])] if cut else texts
    table(f"{title}, whole line, by kanji", texts, by_kanji)
    if not title.startswith("unseen"):
        table(f"{title}, Chromium, by kanji", [(t[a:b], l[a:b]) for t, l in texts for a, b in chromium_runs(t)], by_kanji)
