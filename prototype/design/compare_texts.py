"""Fonts side by side on every test text, per kanji against Mecari: wrong ruby and no ruby, in % of the kanji the typeface has.
usage: compare_texts.py font.ttf[,font.ttf...] name=texts.jsonl[:from] ...   (novels are also split by whether novel_train.py leaves the writer out)"""

import json
import os
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]


def sets(args):
    from distill import load

    for a in args:
        name, path = a.split("=")
        path, _, skip = path.partition(":")
        data = load(path, None, int(skip or 0))
        yield name, data
        works = path[: -len(".jsonl")] + ".works.json"
        if os.path.exists(works):
            from novel_train import held_out

            writer = [w.split("/")[0] for w, n in json.load(open(works)) for _ in range(n)]
            of = {t.rstrip("\n"): held_out(w) for t, w in zip(open(path[: -len(".jsonl")] + ".txt", encoding="utf-8"), writer)}
            yield name + ", writers left out", [d for d in data if of[d[0]]]


def one(job):
    from other_text import reader

    font, args = job
    whole, runs, have = reader(font)
    out = {}
    for name, data in sets(args):
        for view, f in (("line", whole), ("Chromium", runs)):
            c = Counter()
            for t, lab in data:
                for ch, x, g in zip(t, lab, f(t)):
                    if x is not None and ord(ch) in have:
                        c["bare" if g in (None, "?") else "right" if g == x else "wrong"] += 1
            out[name, view] = c
    return out


if __name__ == "__main__":
    fonts = sys.argv[1].split(",")
    with ProcessPoolExecutor(2) as pool:
        got = list(pool.map(one, [(f, sys.argv[2:]) for f in fonts]))
    print("wrong / bare, %".ljust(38) + "".join(f.rsplit("/", 1)[1][:-4].rjust(16) for f in fonts))
    for k in got[0]:
        cells = [f"{100 * c[k]['wrong'] / c[k].total():.2f} / {100 * c[k]['bare'] / c[k].total():.2f}" for c in got]
        print(f"{k[0]}, {k[1]} ({got[0][k].total()})".ljust(38) + "".join(x.rjust(16) for x in cells))
