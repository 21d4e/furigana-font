"""Fonts on the final test, with the width of the error.  usage: final_score.py gold.json read.json name=font.ttf ...      (from prototype/)

wrong / bare over words with kanji; 95 % widths by drawing sentences again 2,000 times. With more than one font, each is also set against
the first. Not for tuning: only for deciding whether to replace the default font.
"""
import json
import os
import random
import sys
from collections import defaultdict

W = os.environ.get("CODE", "../../ruby-wt")
sys.path[:0] = [W + "/gsub/common", W + "/gsub/check"]
from kana import canon
from reader import reader
from rules import is_han

hira = lambda s: "".join(chr(ord(c) - 96) if "ァ" <= c <= "ヶ" else c for c in s)  # noqa: E731
gold, D = (json.load(open(p)) for p in sys.argv[1:3])
rows = defaultdict(list)
for r in gold:
    if r["g"]:
        rows[r["n"]].append(r)


def said(t, rs, a, b):
    if any(is_han(t[i]) and rs[i] in (None, "?") for i in range(a, b)):
        return None
    return "".join(("" if rs[i] == "~" else rs[i].split("/")[0]) if is_han(t[i]) else hira(t[i]) for i in range(a, b))


names, M = [], {}
for x in sys.argv[3:]:
    name, path = x.split("=", 1)
    names.append(name)
    whole, runs, _ = reader(path)
    for how, f in (("line", whole), ("Chromium", runs)):
        M[name, how] = m = {}
        for n, rs in rows.items():
            t, c = D[n]["t"], [0, 0, 0]
            s = f(t)
            for r in rs:
                g = said(t, s, r["a"], r["b"])
                c[0] += g is not None and canon(g) not in {canon(x) for x in r["g"]}
                c[1] += g is None
                c[2] += 1
            m[n] = c
rnd = random.Random(1)
for k in ("all", "talk", "web", "wiki", "news", "novels"):
    ids = [n for n in rows if k in ("all", D[n]["k"])]
    draws = [rnd.choices(ids, k=len(ids)) for _ in range(2000)]
    part = lambda m, ns, j: 100 * sum(m[n][j] for n in ns) / sum(m[n][2] for n in ns)  # noqa: E731
    width = lambda f: "[%.2f, %.2f]" % (lambda v: (v[49], v[1949]))(sorted(map(f, draws)))  # noqa: E731
    print(f"== {k}: {len(ids)} sentences, {sum(len(rows[n]) for n in ids)} words")
    for how in ("line", "Chromium"):
        for name in names:
            m, z = M[name, how], M[names[0], how]
            txt = "  ".join(f"{w} {part(m, ids, j):.2f} {width(lambda ns: part(m, ns, j))}" for j, w in ((0, "wrong"), (1, "bare")))
            if name != names[0]:
                txt += "   minus first: " + "  ".join(f"{w} {part(m, ids, j) - part(z, ids, j):+.2f} {width(lambda ns: part(m, ns, j) - part(z, ns, j))}" for j, w in ((0, "wrong"), (1, "bare")))
            print(f"  {how:8} {name:8} {txt}")
