"""Data and fonts of the page that checks the default font in a browser at hand (design/safari/index.html).

usage: safari_page.py font.ttf CODE outdir name=labelled.jsonl:from ...      (font.ttf.names.json beside the font; CODE: checkout of the tidied branch)
Writes outdir/{index.html,probe.woff2,font.woff2,tests.json}. In the probe every reading has its own advance, so the page can tell readings
from the width of a character (as gsub/check/wrap_check.py does); font.woff2 is the font itself, for the eye.
"""

import json
import os
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor

import uharfbuzz as hb
from fontTools.ttLib import TTFont

path, code, out, *sets = sys.argv[1:]
sys.path.insert(0, code + "/gsub/common")
from rules import is_han, load
from views import chromium_runs

EACH, PARAS = 300, 40
END = "。"  # Safari measures the last character of a line wrongly: one more that has no reading


def woff2(job):
    a, b = job
    f = TTFont(a)
    f.flavor = "woff2"
    f.save(b)
    return b, os.path.getsize(b)


def main():
    os.makedirs(out, exist_ok=True)
    names = json.load(open(path + ".names.json"))["names"]
    f = TTFont(path)
    cmap, hm = f.getBestCmap(), f["hmtx"]
    by = {}
    for g, r in names.items():  # the same advances as wrap_check.py
        if "." not in g:
            continue
        ch, kind = chr(int(g[1:].split(".")[0], 16)), g.split(".")[1]
        adv = 1000 if kind == "def" else 990 if kind == "keep" else 1000 + int(kind[1:])
        hm[g] = (adv, hm[g][1])
        assert (ch, adv) not in by
        by[ch, adv] = r
        plain = f["glyf"][g].components[0].glyphName
        if plain in names:
            hm[plain] = (980, hm[plain][1])
            by[ch, 980] = "~"
    f.save(out + "/probe.ttf")
    font = hb.Font(hb.Face(hb.Blob.from_file_path(out + "/probe.ttf")))

    def shape(t):
        b = hb.Buffer()
        b.add_str(t)
        b.guess_segment_properties()
        hb.shape(font, b, {})
        w = [0] * len(t)
        for i, p in zip(b.glyph_infos, b.glyph_positions):
            w[i.cluster] += p.x_advance
        return w

    say = lambda t, w: [by.get((c, x)) for c, x in zip(t, w)]  # noqa: E731
    tests, used = [], set()
    for a in sets:
        name, p = a.split("=")
        p, _, skip = p.partition(":")
        rows = [(t, lab) for t, lab in load(p, None, int(skip or 0)) if 8 <= len(t) <= 60 and all(ord(c) in cmap for c in t) and any(map(is_han, t))]
        for t, lab in rows[:: max(1, len(rows) // EACH)][:EACH]:
            whole = say(t, shape(t + END)[:-1])
            runs = say(t, [x for i, j in chromium_runs(t + END) for x in shape((t + END)[i:j])][:-1])
            tests.append({"k": name, "t": t, "w": whole, "c": runs, "l": lab})
            used |= {c for c in t if is_han(c)}
    kanji = {}
    for (c, x), r in by.items():
        if c in used:
            kanji.setdefault(c, {})[x] = r
    # paragraphs for wrapping: the longer texts of each kind, joined
    pool = [x for x in tests if len(x["t"]) >= 20]
    paras = ["".join(x["t"] for x in pool[i : i + 4]) for i in range(0, len(pool), max(4, len(pool) // PARAS))][:PARAS]
    json.dump({"end": END, "kanji": kanji, "tests": tests, "paras": paras}, open(out + "/tests.json", "w"), ensure_ascii=False)
    n = sum(x is not None for d in tests for x in d["w"])
    print(len(tests), "texts,", n, "kanji;", sum(a != b for d in tests for a, b in zip(d["w"], d["c"])), "read otherwise in Chromium's runs;", len(paras), "paragraphs")
    shutil.copy(os.path.dirname(os.path.abspath(__file__)) + "/safari/index.html", out)
    with ProcessPoolExecutor(2) as pool:
        for r in pool.map(woff2, [(out + "/probe.ttf", out + "/probe.woff2"), (path, out + "/font.woff2")]):
            print(*r)
    os.remove(out + "/probe.ttf")


if __name__ == "__main__":
    main()
