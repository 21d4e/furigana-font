"""How small can the finished rule table get? The same table, thinned in ways a font can hold, scored on the same places.

usage: zoo_small.py data.npz rules.pkl float.pt
drop k   leave out rules that decide fewer than k places of the training text (the control: no model at all)
class k  only counted, not scored: how many rules are left if rules of one kanji, one template and one reading are joined where their
         neighbours fall into the same of k classes
"""

import pickle
import sys
from collections import Counter, defaultdict

import numpy as np

from zoo_nets import SETS, W, places

path, rules_path, picture = sys.argv[1:]
z = dict(np.load(path))
chars = ["", "\ufffd", *z["chars"]]
kana = list(z["kana"])
pair = {k: i for i, k in enumerate(kana)}
HAN = np.array([bool(c) and ("一" <= c <= "鿿" or "㐀" <= c <= "䶿" or c == "々") for c in chars])
table = pickle.load(open(rules_path, "rb"))
from distill import ANY, TEMPLATES  # noqa: E402


def used(win, idx):
    """for every place the key of the rule that decides it (None: the kanji's usual reading)"""
    out = []
    for w in win:
        k, best = chars[w[W]], None
        if k in idx:
            rs = idx[k]
            for t in range(len(TEMPLATES) - 1, -1, -1):
                kind, l, r = TEMPLATES[t]
                near = w[W - l : W], w[W + 1 : W + 1 + r]
                if (near[0] == 0).any() or (near[1] == 0).any():
                    continue
                if kind == "c":
                    key = (t, ANY * l, ANY * r) if HAN[near[0]].all() and HAN[near[1]].all() else None
                else:
                    key = (t, "".join(chars[c] for c in near[0]), "".join(chars[c] for c in near[1]))
                if key in rs:
                    best = key
                    break
        out.append(best)
    return out


idx = {k: {(t, a, b): r for t, a, b, r in rs[1:]} for k, rs in table.items()}
usual = {k: rs[0][3] for k, rs in table.items()}


def score(name, idx, size):
    cells = []
    for s, v in SETS:
        win, y = tests[s, v]
        got = [idx[chars[w[W]]].get(u, usual[chars[w[W]]]) if chars[w[W]] in idx else "?" for w, u in zip(win, used(win, idx))]
        a = np.array([-1 if g in (None, "?") else pair.get(chars[w[W]] + g, -2) for w, g in zip(win, got)])
        yy = np.where(y < 0, -9, y)
        cells.append(f"{100 * np.mean(a == yy):.2f} {100 * np.mean((a != yy) & (a != -1)):.2f}")
    print(f"{name:32}" + "".join(f"{c:>18}" for c in cells) + f"  {size} rules", flush=True)


rng = np.random.default_rng(0)
tests = {}
for s, v in SETS:
    at = np.flatnonzero(z[f"{s}.view"] == v)
    at = rng.permutation(at)[:30000]
    tests[s, v] = z[f"{s}.win"][at], z[f"{s}.y"][at]
print(f"{'right wrong, % (30,000 places each)':32}" + "".join(f"{n + (' Chromium' if v else ''):>18}" for n, v in SETS))
score("the table", idx, sum(map(len, idx.values())))
win, y, n = places(z)
use = Counter()
for w, u, m in zip(win, used(win, idx), n):
    if u:
        use[chars[w[W]], u] += int(m)
for k in (1, 2, 3, 5, 10):
    small = {c: {u: r for u, r in rs.items() if use[c, u] >= k} for c, rs in idx.items()}
    score(f"drop {k}", small, sum(map(len, small.values())))

import torch  # noqa: E402
from scipy.cluster.hierarchy import fcluster, linkage  # noqa: E402

e = torch.load(picture)["net"]["emb.weight"].numpy()[2:]
tree = linkage(e / np.linalg.norm(e, axis=1, keepdims=True), "ward")
for classes in (256, 1024):
    cls = dict(zip(z["chars"], fcluster(tree, classes, "maxclust")))
    count = 0
    for c, rs in idx.items():
        groups = defaultdict(lambda: defaultdict(set))
        for (t, a, b), r in rs.items():
            groups[t, tuple(cls.get(x, x) for x in a), tuple(cls.get(x, x) for x in b)][r].add((a, b))
        count += sum(1 for g in groups.values() for r in g)
    print(f"class {classes}: rules of one kanji with the same reading and like neighbours joined: {count} of {sum(map(len, idx.values()))}", flush=True)
alone = {(c, t, r) for c, rs in idx.items() for (t, a, b), r in rs.items()}
print(f"sets of any shape, each rule its own: {len(alone)}")
