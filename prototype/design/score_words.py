"""Fonts on the data set's test texts, by word, so that it does not matter between which kanji a reading is cut.

usage: score_words.py data-set/test font.ttf ... [--out rows.json]      (from prototype/; CODE: folder with gsub/, PROCS; MANY: sentences of a text)
wrong / bare, % of the words with kanji; words with a digit, a letter or an undecided reading are left out. With more than one font, the difference
to the first and its 95 % range (sentences drawn again 1,000 times). test/final is not read: final_score.py is for that."""

import json
import os
import re
import sys
from multiprocessing import Pool

import numpy as np

W = os.environ.get("CODE", "../../ruby-wt")
sys.path[:0] = [W + "/gsub/common", W + "/gsub/check"]
from kana import canon
from reader import reader
from rules import is_han

NAMES = ("tatoeba", "web", "wikipedia", "news-sites", "web-novels")
hira = lambda s: "".join(chr(ord(c) - 96) if "ァ" <= c <= "ヶ" else c for c in s)  # noqa: E731
ODD = re.compile("[0-9０-９A-Za-zＡ-Ｚａ-ｚ]")


def sentences(path, many):
    """[(text, [(from, to, reading)])]"""
    out = []
    for line in open(path, encoding="utf-8"):
        d = json.loads(line)
        t, words, at = d["t"], [], 0
        for base, reading, start in d["s"]:
            if start or not words:
                words.append([at, at, "", True])
            w = words[-1]
            at += len(base)
            w[1] = at
            han = any(map(is_han, base))
            w[3] &= not (han and reading in ("", "?"))
            w[2] += reading if han else hira(base)
        keep = [(a, b, canon(r)) for a, b, r, ok in words if ok and any(map(is_han, t[a:b])) and not ODD.search(t[max(0, a - 1) : b])]
        if keep:
            out.append((t, keep))
    return out if many >= len(out) else [out[i] for i in np.random.default_rng(0).permutation(len(out))[:many]]


def said(t, rs, a, b):
    if any(is_han(t[i]) and rs[i] in (None, "?") for i in range(a, b)):
        return None
    return canon("".join(("" if rs[i] == "~" else rs[i].split("/")[0]) if is_han(t[i]) else hira(t[i]) for i in range(a, b)))


def one(job):
    font, name, folder, many, part, parts = job
    whole, runs, _ = reader(font)
    out, rows = [], []
    for t, words in sentences(f"{folder}/{name}.jsonl", many)[part::parts]:
        c = [len(words)]
        for how, f in (("line", whole), ("Chromium", runs)):
            s = f(t)
            got = [said(t, s, a, b) for a, b, _ in words]
            c += [sum(g is not None and g != w[2] for g, w in zip(got, words)), got.count(None)]
            rows += [(how, t, a, b, r, g) for (a, b, r), g in zip(words, got) if g != r]
        out.append(c)
    return font, name, part, out, rows


if __name__ == "__main__":
    args = sys.argv[1:]
    save = args.pop(args.index("--out") + 1) if "--out" in args else None
    folder, *fonts = [a for a in args if a != "--out"]
    many, parts = int(os.environ.get("MANY", 10**9)), 2
    with Pool(int(os.environ.get("PROCS", 2))) as pool:
        got = pool.map(one, [(f, n, folder, many, p, parts) for f in fonts for n in NAMES for p in range(parts)], chunksize=1)
    rng = np.random.default_rng(0)
    for n in (*NAMES, "all"):
        M = {f: np.array([c for g in got if g[0] == f and n in (g[1], "all") for c in g[3]], float) for f in fonts}
        size = len(M[fonts[0]])
        pick = [rng.integers(0, size, size) for _ in range(1000)]
        print(f"== {n}: {size} sentences, {M[fonts[0]][:, 0].sum():.0f} words")
        for v, how in enumerate(("line", "Chromium")):
            for f in fonts:
                m = M[f]
                x = 100 * m[:, 1 + 2 * v : 3 + 2 * v].sum(0) / m[:, 0].sum()
                line = f"  {how:8} {f.rsplit('/', 1)[-1][:-4]:18} {x[0]:.2f} / {x[1]:.2f}"
                if f != fonts[0]:
                    d = (m - M[fonts[0]])[:, 1 + 2 * v : 3 + 2 * v]
                    q = np.quantile([100 * d[i].sum(0) / m[i, 0].sum() for i in pick], (0.025, 0.975), axis=0)
                    y = 100 * d.sum(0) / m[:, 0].sum()
                    line += "   minus first: " + ", ".join(f"{w} {y[k]:+.2f} [{q[0][k]:+.2f}, {q[1][k]:+.2f}]" for k, w in enumerate(("wrong", "bare")))
                print(line)
    if save:
        json.dump([(g[0], g[1], *r) for g in got for r in g[4]], open(save, "w"), ensure_ascii=False)
