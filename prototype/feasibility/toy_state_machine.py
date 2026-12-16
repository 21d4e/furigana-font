"""Feasibility 1a: can GSUB carry state across an unbounded distance, left-to-right and right-to-left?

Toy language over a, b, x:
  forward  (one chaining lookup): a glyph is upper-cased when the number of `a` up to and including it is odd.
  backward (one reverse chaining lookup): a `b` becomes `8` when an upper-case X follows before the next a/A.
usage: toy_state_machine.py base.ttf out.ttf
"""
import sys

import uharfbuzz as hb
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

base, out = sys.argv[1:3]
font = TTFont(base)
cm = font.getBestCmap()
a, b, x, A, B, X, eight = (cm[ord(c)] for c in "abxABX8")
gs = font.getGlyphSet()
for new, src in (("a.1", A), ("b.1", B), ("x.1", X), ("b.r", eight), ("b.1r", eight)):
    pen = TTGlyphPen(gs)
    pen.addComponent(src, (1, 0, 0, 1, 0, 0))
    font["glyf"][new] = pen.glyph()
    font["hmtx"][new] = font["hmtx"][src]
    if "vmtx" in font:
        font["vmtx"][new] = font["vmtx"][src]
fea = f"""
languagesystem DFLT dflt; languagesystem latn dflt;
@S1 = [a.1 b.1 x.1];
lookup TO1 {{ sub {a} by a.1; sub {b} by b.1; sub {x} by x.1; }} TO1;
feature rclt {{
  lookup FWD {{
    ignore sub @S1 {a}';
    sub {a}' lookup TO1;
    sub @S1 [{b} {x}]' lookup TO1;
  }} FWD;
  lookup BWD {{
    rsub [{b} b.1]' [x.1 b.r b.1r] by [b.r b.1r];
  }} BWD;
}} rclt;
"""
font.tables.pop("GSUB", None)
addOpenTypeFeaturesFromString(font, fea)
for n in font["name"].names:
    if n.nameID in (1, 4, 6):
        n.string = "ToyStateMachine"
font.save(out)


def expect(s):
    odd, fwd = False, []
    for c in s:
        odd ^= c == "a"
        fwd.append(c.upper() if odd else c)
    res, mark = [], False
    for c in reversed(fwd):
        if c in "aA":
            mark = False
        elif c == "X":
            mark = True
        res.append("8" if c in "bB" and mark else c)
        if c == "x":
            mark = False
    return "".join(reversed(res))


hbfont = hb.Font(hb.Face(hb.Blob.from_file_path(out)))
show = {a: "a", b: "b", x: "x", "a.1": "A", "b.1": "B", "x.1": "X", "b.r": "8", "b.1r": "8"}
import random

random.seed(1)
tests = ["abbxabbx", "a" + "b" * 200 + "x", "b" * 50 + "x", "aa" + "b" * 100 + "x"]
tests += ["".join(random.choice("abbbx") for _ in range(300)) for _ in range(200)]
bad = 0
for t in tests:
    buf = hb.Buffer()
    buf.add_str(t)
    buf.guess_segment_properties()
    hb.shape(hbfont, buf)
    got = "".join(show[hbfont.glyph_to_string(i.codepoint)] for i in buf.glyph_infos)
    bad += got != expect(t)
print(tests[0], "->", expect(tests[0]))
print(f"HarfBuzz {hb.version_string()}: {len(tests) - bad}/{len(tests)} strings match the reference implementation")
