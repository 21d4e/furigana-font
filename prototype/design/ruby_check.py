"""Where the ruby lands: how narrow its kana are, and whether rubies meet.  usage: ruby_check.py before.ttf after.ttf labelled.jsonl texts.jsonl ...

Texts are shaped as whole lines and as Chromium cuts them (a cut line is put together again, so rubies of different pieces can meet).
"""

import json
import sys
from collections import Counter

import uharfbuzz as hb
from fontTools.ttLib import TTFont

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from chromium_view import chromium_runs
from distill import load


def opened(path):
    names = json.load(open(path + ".names.json"))["names"]
    f = TTFont(path)
    glyf = f["glyf"]
    font = hb.Font(hb.Face(hb.Blob.from_file_path(path)))
    order = f.getGlyphOrder()
    ruby = {}  # glyph id -> (left edge, right edge, kana, width of the kana against their height)
    for i, g in enumerate(order):
        kanas = glyf[g].components if g.startswith("ruby") else glyf[g].components[1:] if names.get(g) not in (None, "~", "?") else []
        if kanas:
            c, n = kanas[0], len(kanas)
            k = c.transform[0][0]
            ruby[i] = kanas[0].x, kanas[-1].x + 1000 * k, n, k / c.transform[1][1]
    return font, order, names, ruby


def line(f, text, cuts):
    font, order, names, ruby = f
    x, read, rubies = 0, [None] * len(text), []
    for a, b in cuts:
        buf = hb.Buffer()
        buf.add_str(text[a:b])
        buf.guess_segment_properties()
        hb.shape(font, buf)
        for i, p in zip(buf.glyph_infos, buf.glyph_positions):
            if i.codepoint in ruby:
                l, r, n, k = ruby[i.codepoint]
                rubies.append((x + l, x + r, n, k, a + i.cluster))
            if order[i.codepoint] in names:
                read[a + i.cluster] = names[order[i.codepoint]]
            x += p.x_advance
    return x, read, rubies


before, after = map(opened, sys.argv[1:3])
for n, args in [("Tatoeba", (sys.argv[3], 5000, 130000)), *((p.rsplit("/", 1)[1], (p, 5000)) for p in sys.argv[4:])]:
    for view in ("whole line", "Chromium"):
        c, out = Counter(), {}
        for text, _ in load(*args):
            cuts = [(0, len(text))] if view == "whole line" else chromium_runs(text)
            res = [line(f, text, cuts) for f in (before, after)]
            c["width differs"] += res[0][0] != res[1][0]
            c["reading differs"] += res[0][1] != res[1][1]
            for w, (_, _, rubies) in zip(("before", "after"), res):
                c[w, "meet"] += sum(b[0] < a[1] - 1 for a, b in zip(rubies, rubies[1:]))
                c[w, "outside the line"] += bool(rubies) and (rubies[0][0] < 0) + (rubies[-1][1] > res[0][0])
                for *_, m, k, _ in rubies:
                    c[w, "ruby"] += 1
                    if m > 2:
                        c[w, "3+"] += 1
                        c[w, "sum"] += k
                        c[w, f"{k:.2f}"] += 1
            if view == "Chromium" and "x" not in out:
                bad = [text[max(0, a[4] - 1) : b[4] + 2] for a, b in zip(res[1][2], res[1][2][1:]) if b[0] < a[1] - 1]
                if bad:
                    out["ex"] = [*out.get("ex", []), *bad][:12]
        print(f"{n}, {view}: width differs in {c['width differs']} lines, readings in {c['reading differs']}")
        for w in ("before", "after"):
            hist = {k[1]: f"{v / c[w, '3+']:.0%}" for k, v in sorted(c.items(), key=str) if k[0] == w and k[1][0] in "01" and v / c[w, "3+"] > 0.005}
            print(f"   {w:6} {c[w, 'ruby']} rubies, {c[w, '3+']} of 3 or more kana, their width {c[w, 'sum'] / c[w, '3+']:.0%} {hist}; meet {c[w, 'meet']}, past the ends of the line {c[w, 'outside the line']}")
        if out:
            print("   ", *out["ex"])
