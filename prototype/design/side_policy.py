"""Which of the network's changes are worth writing? Plays side_rules.py's tables over a font's own readings, without building a font.
usage: side_policy.py font.ttf names.json:start:end table.pkl[,table.pkl] name=texts.jsonl[:start:end] ...
Policies: all; mend (change a reading the rules show); fill (show one where they show none); none
PAIR (a word half shown is hidden) is not played, so real fonts show a little less."""

import json
import pickle
import sys

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
import numpy as np
from chromium_view import chromium_runs
from distill import is_han, load
from kana import canon
from other_text import reader

font, names, tables, *specs = sys.argv[1:]
sys.argv = sys.argv[:1]
from side_rules import W, play  # noqa: E402

one = reader(font)[0]
D = [(p, pickle.load(open(p, "rb"))) for p in tables.split(",")]
d = D[0][1]
cand, kana, chars = d["cand"], d["kana"], {c: i + 2 for i, c in enumerate(d["chars"])}
TOP = cand.shape[1]
slot = {(c, kana[p]): j for c, i in chars.items() for j, p in enumerate(cand[i]) if p >= 0}
cut = lambda s: (s.split(":")[0], slice(*[int(x) if x else None for x in s.split(":")[1:]] or [None]))  # noqa: E731


def places(units):  # [(text, wanted readings or None)] -> window, wanted, the font's, unit
    win, y, r, u = [], [], [], []
    for n, (t, want) in enumerate(units):
        got = one(t)
        for i, ch in enumerate(t):
            if is_han(ch) and (want is None or want[i]):
                win.append([chars.get(t[j], 1) if 0 <= j < len(t) else 0 for j in range(i - W, i + W + 1)])
                y.append(want and slot.get((ch, want[i]), TOP + 1))
                r.append(TOP if got[i] in (None, "?") else slot.get((ch, got[i]), TOP + 2)), u.append((n, got[i]))
    return np.array(win), y, np.array(r), u


POLICIES = {
    "all": lambda r, g: g,
    "mend": lambda r, g: np.where(r == TOP, r, g),
    "fill": lambda r, g: np.where(r == TOP, g, r),
    "none": lambda r, g: r,
}
path, sl = cut(names)
people = json.load(open(path))[sl]
nwin, _, nrule, nunit = places([(n, None) for n, *_ in people])
texts = []
for spec in specs:
    name, p = spec.split("=")
    p, sl = cut(p)
    data = load(p)[sl]
    texts.append((name + " line", places(data)))
    texts.append((name + " Chromium", places([(t[a:b], r[a:b]) for t, r in data for a, b in chromium_runs(t)])))
print("right / wrong, %" + " " * 22 + "names    " + "  ".join(f"{n:>18}" for n, _ in texts))
for path, d in D:
    table = d["table"]
    ng, tg = play(table, nwin, nrule), [play(table, w, r) for _, (w, _, r, _) in texts]
    for pol, f in POLICIES.items():
        said = {}
        for x, k, g, r in zip(nunit, nwin[:, W], f(nrule, ng), nrule):
            said.setdefault(x[0], []).append((x[1] or "?") if g == r else kana[cand[k][g]])
        c = [0, 0, 0]
        for n, got in said.items():
            shown = "".join(x.split("/")[0] for x in got if x != "~")
            c[2 if "?" in got or not shown else int(canon(shown) not in {canon(x) for x in people[n][1]})] += 1
        cells = []
        for (_, (_, y, r, _)), g in zip(texts, tg):
            y, g = np.array(y), f(r, g)
            cells.append(f"{(g == y).mean():8.2%} / {((g != y) & (g != TOP)).mean():6.2%}")
        print(f"{path.rsplit('/', 1)[-1]:12} {pol:5} {c[0] / sum(c):14.1%} / {c[1] / sum(c):.1%}  " + "  ".join(f"{x:>18}" for x in cells), flush=True)
