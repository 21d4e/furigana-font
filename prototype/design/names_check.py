"""Whole names in finished fonts, against a dictionary's own readings.  usage: names_check.py names.json:start:end font.ttf ..."""

import json
import sys

import uharfbuzz as hb

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from distill import is_han
from kana import canon

path, a, b = sys.argv[1].split(":")
names = json.load(open(path))[int(a) : int(b)]
for p in sys.argv[2:]:
    font, read = hb.Font(hb.Face(hb.Blob.from_file_path(p))), json.load(open(p + ".names.json"))["names"]
    c = [0, 0, 0]
    for name, gold, *_ in names:
        buf = hb.Buffer()
        buf.add_str(name)
        buf.guess_segment_properties()
        hb.shape(font, buf)
        got = [read[g] for g in (font.glyph_to_string(i.codepoint) for i in buf.glyph_infos) if g in read]
        said = {i.cluster for i in buf.glyph_infos if font.glyph_to_string(i.codepoint) in read}
        got += ["?"] * any(is_han(k) and i not in said for i, k in enumerate(name))  # a rare kanji the font has no reading for shows no ruby either
        c[2 if "?" in got or not any(r != "~" for r in got) else int(canon("".join(r.split("/")[0] for r in got if r != "~")) not in {canon(r) for r in gold})] += 1
    print(f"{p.rsplit('/', 1)[-1]:20} " + " / ".join(f"{x / sum(c):.1%}" for x in c) + f"  right / wrong / without some ruby, of {sum(c)}")
