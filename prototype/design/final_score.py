"""Fonts on the final test, with the width of the error.  usage: final_score.py gold.json read.json name=font.ttf ...      (from prototype/)

wrong / bare over words with kanji; 95 % widths by drawing sentences again 2,000 times. With more than one font, each is also set against
the first. Not for tuning: only for deciding whether to replace the default font.
"""
import json
import os
import random
import sys
from collections import defaultdict
from multiprocessing import Pool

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


def counts(x):
    name, path = x.split("=", 1)
    whole, runs, _ = reader(path)
    out = {}
    for how, f in (("line", whole), ("Chromium", runs)):
        for n, rs in rows.items():
            t, c = D[n]["t"], [0, 0, 0]
            s = f(t)
            for r in rs:
                g = said(t, s, r["a"], r["b"])
                c[0] += g is not None and canon(g) not in {canon(x) for x in r["g"]}
                c[1] += g is None
                c[2] += 1
            out[how, n] = c
    return name, out


with Pool(min(3, len(sys.argv) - 3)) as pool:
    M = dict(pool.map(counts, sys.argv[3:]))
names, rnd = list(M), random.Random(1)
for k in ("all", "talk", "web", "wiki", "news", "novels"):
    ids = [n for n in rows if k in ("all", D[n]["k"])]
    draws = [rnd.choices(range(len(ids)), k=len(ids)) for _ in range(2000)]
    print(f"== {k}: {len(ids)} sentences, {sum(len(rows[n]) for n in ids)} words")
    for how in ("line", "Chromium"):
        share = {}
        for name in names:
            c = [M[name][how, n] for n in ids]
            size = [x[2] for x in c]
            for j in (0, 1):
                v = [x[j] for x in c]
                share[name, j] = [100 * sum(v) / sum(size)] + [100 * sum(map(v.__getitem__, d)) / sum(map(size.__getitem__, d)) for d in draws]
        show = lambda v, sign="": "%s [%.2f, %.2f]" % (format(v[0], sign + ".2f"), sorted(v[1:])[49], sorted(v[1:])[1949])  # noqa: E731
        for name in names:
            txt = "  ".join(f"{w} {show(share[name, j])}" for j, w in ((0, "wrong"), (1, "bare")))
            if name != names[0]:
                txt += "   minus first: " + "  ".join(f"{w} {show([a - b for a, b in zip(share[name, j], share[names[0], j])], '+')}" for j, w in ((0, "wrong"), (1, "bare")))
            print(f"  {how:8} {name:8} {txt}")
