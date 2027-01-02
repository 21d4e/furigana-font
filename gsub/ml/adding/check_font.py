"""Does a font of make_font.py say what its table says? Every kanji of every text is reckoned here again and compared.

usage: check_font.py readings.pkl names.json font.ttf texts.jsonl[:first n lines] ...    (the font before ../../common/ruby_layout.py)

SPREAD and PAIR, which come after the choice of the readings, are left out, and so are texts with characters the font lacks.
"""

import json
import os
import pickle
import sys
from collections import Counter
from itertools import islice

import numpy as np
import uharfbuzz as hb
from fontTools.ttLib import TTFont

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)) + p for p in ("/../../rule-ml", "/../../common")]
import answers as A
from rules import BARE, is_han
from whole_names import find

readings, listed, path, *texts = sys.argv[1:]
listed = json.load(open(listed, encoding="utf-8"))
longest = max(map(len, listed), default=0)
f = pickle.load(open(readings, "rb"))
d = f["contexts"]
cand, kana, char = d["cand"], d["kana"], {c: i + 2 for i, c in enumerate(d["chars"])}
top = cand.shape[1]
but = dict(zip(f["but"].tolist(), f["say"].tolist()))
lines = []
for spec in texts:
    p, _, n = spec.partition(":")
    with open(p, encoding="utf-8") as file:
        lines += [json.loads(x)["t"] for x in islice(file, int(n) if n else None)]


def reckon(t, i):
    k = char.get(t[i], 0)
    if k not in d["table"]:
        return None
    x = [char.get(t[j], 1) if 0 <= j < len(t) else 0 for j in (i - 1, i - 2, i + 1, i + 2)]
    a, b = (int(f[f"of{s}"][f[f"first{s}"][k] + A.state(d["table"][k][s], d["groups"][s], *x[2 * s : 2 * s + 2])]) for s in (0, 1))
    j = but.get((k << 18 | a) << 18 | b)
    if j is None:
        s = f["code0"][a].astype(int) + f["code1"][b]
        o = np.sort(s)
        j = int(f["slots"][k, s.argmax()]) if o[-1] - o[-2] >= f["lead"] or k in f.get("always", []) else top
    return "" if j == top else kana[cand[k, j]]


ft = TTFont(path)
cmap, order, says = ft.getBestCmap(), ft.getGlyphOrder(), json.load(open(path + ".names.json", encoding="utf-8"))["names"]
fea = next(r.Feature for r in ft["GSUB"].table.FeatureList.FeatureRecord if r.FeatureTag == "rclt")
raw = open(path, "rb").read()
face = hb.Face(hb.Blob(raw))
font = hb.Font(face)
last = len(ft["GSUB"].table.LookupList.Lookup) - 2


def read(t):
    """the glyphs just before SPREAD"""
    b, got = hb.Buffer(), []
    b.add_str(t)
    b.guess_segment_properties()
    b.cluster_level = hb.BufferClusterLevel.MONOTONE_CHARACTERS

    def message(m):
        if m == f"start lookup {last}" or m.startswith(f"start lookup {last} "):
            got[:] = [(i.cluster, i.codepoint) for i in b.glyph_infos]
        return True

    b.set_message_func(message)
    hb.shape(font, b, {})
    return got or [(i.cluster, i.codepoint) for i in b.glyph_infos]


out, bad = Counter(), []
for t in lines:
    if any(ord(c) not in cmap for c in t):
        out["a character the font has not"] += 1
        continue
    first = {}
    for c, g in read(t):
        first.setdefault(c, order[g])
    told = {i + j: r for i, n in find(listed, longest, t) for j, r in enumerate(listed[n]) if r is not None}
    out["of names"] += len(told)
    for i, c in enumerate(t):
        if is_han(c) and (w := told.get(i, reckon(t, i))) is not None:
            r = says.get(first.get(i), "")
            r = "" if r == BARE or r == "~" and w != "~" else r
            out["same" if r == w else "different"] += 1
            if r != w:
                bad.append((t[max(0, i - 4) : i + 5], c, "font", r, "reckoned", w))
print("font == table:", dict(out))
for x in bad[:12]:
    print("  ", *x)
sys.exit(bool(bad) or not out["same"])
