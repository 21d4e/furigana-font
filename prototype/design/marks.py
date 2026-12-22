"""Feasibility: the font reads what it is sure of, and a tool marks the rest of the text with variation selectors.

usage: marks.py font.ttf labelled.jsonl count   how many marks each policy needs, and what is still wrong (HarfBuzz)
       marks.py font.ttf labelled.jsonl browser  the same text in the real Chromium, on one line and wrapped
(font.ttf built with MARKS=1. The readings to reach are the teacher's.)
"""

import json
import os
import subprocess
import sys

import uharfbuzz as hb
from fontTools.ttLib import TTFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, HERE + "/../feasibility/distill"]
from chromium_view import chromium_runs
from distill import is_han, load

path, data, what = sys.argv[1:4]
info = json.load(open(path + ".names.json"))
names, marks, digits = info["names"], info["marks"], info["digits"]
font = hb.Font(hb.Face(hb.Blob.from_file_path(path)))
order = [font.glyph_to_string(i) for i in range(font.face.glyph_count)]
VS = range(0xE0100, 0xE01F0)


def shape(chars):  # chars: list of a character, or a character and its mark; -> reading of each
    b = hb.Buffer()
    b.add_str("".join(chars))
    b.guess_segment_properties()
    hb.shape(font, b, {})
    at, n = {}, 0
    for i, c in enumerate(chars):
        at[n] = i
        n += len(c)
    out = [None] * len(chars)
    for g in b.glyph_infos:
        i = at.get(g.cluster)
        if i is not None and out[i] is None:
            out[i] = names.get(order[g.codepoint], "")
    return out


def whole(chars):
    return shape(chars)


def runs(chars):
    return [r for a, b in chromium_runs("".join(c[0] for c in chars)) for r in shape(chars[a:b])]


def cut_views(chars, view, keep=3, ctx=12):
    """Every reading a character can get when the line is broken once near it: yields (index, reading)."""
    for p in range(1, len(chars)):
        a, b = max(0, p - ctx), min(len(chars), p + ctx)
        if not any(is_han(c[0]) for c in chars[max(0, p - keep) : p + keep]):
            continue
        for lo, part in ((a, view(chars[a:p])), (p, view(chars[p:b]))):
            for j, r in enumerate(part):
                if p - keep <= lo + j < p + keep:
                    yield lo + j, r


def mark(text, labels, policy):
    """-> (characters with marks, kanji whose reading has no mark)"""
    chars, want, lost = list(text), [], 0
    todo = {i for i, lab in enumerate(labels) if lab is not None}
    if policy != "every kanji":
        views = [runs] if policy == "Chromium" else [runs, whole]
        need = {i for v in views for i, r in enumerate(v(chars)) if i in todo and r != labels[i]}
        if policy == "anywhere":
            need |= {i for v in views for i, r in cut_views(chars, v) if i in todo and r != labels[i]}
        todo = need
    for i in todo:
        m = marks.get(text[i], {}).get(labels[i])
        if m is None:
            lost += 1
        else:
            chars[i] += chr(m)
    return chars, lost


have = set(font.face.unicodes)
test = [(t, lab) for t, lab in load(data, 20000, 130000) if all(ord(c) in have for c in t)]
POLICIES = ("none", "Chromium", "either browser", "anywhere", "every kanji")
if what == "count":
    test = test[::7]
    n = sum(x is not None for _, lab in test for x in lab)
    size = sum(len(t.encode()) for t, _ in test)
    print(f"{len(test)} sentences, {n} kanji, {size} bytes")
    for pol in POLICIES:
        put = lost = 0
        bad = {"whole line": [0, 0], "Chromium runs": [0, 0], "cut near it": [0, 0]}
        for text, labels in test:
            chars, no = mark(text, labels, pol) if pol != "none" else (list(text), 0)
            put, lost = put + sum(len(c) > 1 for c in chars), lost + no
            for name, view in (("whole line", whole), ("Chromium runs", runs)):
                for r, lab in zip(view(chars), labels):
                    if lab is not None and r != lab:
                        bad[name][r == "?"] += 1
            seen = {}  # worst reading over every single break, in Chromium
            for i, r in cut_views(chars, runs):
                if labels[i] is not None and r != labels[i]:
                    seen[i] = max(seen.get(i, 0), 2 if r != "?" else 1)
            bad["cut near it"][0] += sum(v == 2 for v in seen.values())
            bad["cut near it"][1] += sum(v == 1 for v in seen.values())
        print(f"{pol}: {put} marks ({put / n:.1%} of kanji, text +{put * 4 / size:.1%} bytes), {lost} readings without a mark; wrong / bare kanji: "
              + ", ".join(f"{k} {a} / {b}" for k, (a, b) in bad.items()), flush=True)  # fmt: skip
else:
    probe = os.path.abspath(path)[:-4] + "-probe.ttf"
    f = TTFont(path)
    cmap, hm, by = f.getBestCmap(), f["hmtx"], {}
    for g, r in names.items():
        ch, kind = chr(int(g[1:].split(".")[0], 16)), g.split(".")[1]
        adv = 1000 if kind == "def" else 1500 if kind == "keep" else 1000 + int(kind[1:])
        hm[g] = (adv, hm[g][1])
        by[ch, adv] = r
    f.save(probe)
    test = [(t, lab) for t, lab in test if not any(c.isdigit() for c in t)][:2000]
    n = sum(x is not None for _, lab in test for x in lab)
    procs = {}
    for pol in ("none", "either browser", "anywhere", "every kanji"):
        paras = []
        for i in range(0, len(test), 5):
            # marked as one paragraph: that is what the page shows
            t, lab = "".join(t for t, _ in test[i : i + 5]), [x for _, ls in test[i : i + 5] for x in ls]
            paras.append((mark(t, lab, pol)[0] if pol != "none" else list(t), lab))
        p = f"{probe}.{POLICIES.index(pol)}"
        os.symlink(probe, p + ".ttf") if not os.path.exists(p + ".ttf") else None
        json.dump(["".join(c) for c, _ in paras], open(p + ".json", "w"))
        procs[pol] = paras, subprocess.Popen(["node", HERE + "/wrap_check.js", p + ".ttf", p + ".json"], stdout=subprocess.PIPE, text=True)
    for pol, (paras, pr) in procs.items():
        res = json.loads(pr.communicate()[0])
        if pol == "none":
            print("Chromium", res.pop("version"), f"- {len(paras)} paragraphs, {n} kanji; wrong / bare kanji")
        res.pop("version", None)
        out = []
        for k, v in res.items():
            wrong = bare = 0
            for (chars, lab), w in zip(paras, v["w"]):
                assert len(w) == len(chars)
                for c, x, adv in zip(chars, lab, w):
                    if x is not None:
                        r = by.get((c[0], adv), "missing")
                        wrong += r not in (x, "?")
                        bare += r == "?" != x
            out.append(f"{k} {wrong} / {bare} ({sum(map(len, v['starts']))} lines)")
        print(f"{pol} ({sum(len(c) > 1 for ch, _ in paras for c in ch)} marks): " + "; ".join(out), flush=True)
