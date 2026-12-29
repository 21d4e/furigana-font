"""Does the font of add_font.py say what score.py reckons? SPREAD and PAIR, which come after, are left out.
usage: check_font.py gsub-folder numbering.npz contexts.pkl scores.npz font.ttf texts.jsonl:n names.json:n"""

import json
import os
import pickle
import sys
from collections import Counter

import numpy as np
import uharfbuzz as hb
from fontTools.ttLib import TTFont

gsub, numbering, ctx, scores, path, texts, names = sys.argv[1:]
sys.path[:0] = [gsub + "/rule-ml", gsub + "/common"]
import answers as A
from rules import BARE, is_han

f, z, d = dict(np.load(scores)), np.load(numbering), pickle.load(open(ctx, "rb"))
cand, kana, char = z["cand"], [str(x)[1:] for x in z["kana"]], {str(c): i + 2 for i, c in enumerate(z["chars"])}
top = cand.shape[1]
but = dict(zip(f["but"].tolist(), f["say"].tolist()))
p, n = texts.rsplit(":", 1)
lines = [json.loads(x)["t"] for _, x in zip(range(int(n)), open(p, encoding="utf-8"))]
p, n = names.rsplit(":", 1)
lines += [x[0] for x in json.load(open(p))[13000 : 13000 + int(n)]]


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
        j = int(f["slots"][k, s.argmax()]) if o[-1] - o[-2] >= f["lead"] else top
    return "" if j == top else kana[cand[k, j]]


ft = TTFont(path)
cmap, order, says = ft.getBestCmap(), ft.getGlyphOrder(), json.load(open(path + ".names.json", encoding="utf-8"))["names"]
fea = next(r.Feature for r in ft["GSUB"].table.FeatureList.FeatureRecord if r.FeatureTag == "rclt")
raw = open(path, "rb").read()
face = hb.Face(hb.Blob(raw))
font = hb.Font(face)
last = len(ft["GSUB"].table.LookupList.Lookup) - 2
at_end = {}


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
    for i, c in enumerate(t):
        if is_han(c) and (w := reckon(t, i)) is not None:
            r = says.get(first.get(i), "")
            r = "" if r == BARE or r == "~" and w != "~" else r
            out["same" if r == w else "different"] += 1
            if r != w:
                bad.append((t[max(0, i - 4) : i + 5], c, "font", r, "reckoned", w))
print(dict(out))
for x in bad[:12]:
    print("  ", *x)
