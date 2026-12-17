"""Check of machine.py on a tiny font: what HarfBuzz leaves in the cells must be what the same model gives when run in Python.

The toy model, over texts of a, b, c:
  S  left to right: a running sum of the letters' weights, kept as min(sum, 9) (a bounded addition)
  M  left to right: the cheaper of "the sum so far" and "twice this letter's weight" (a minimum of two sums, reads S of this character)
  R  right to left: how many characters back from the next b this one is, up to 3 (a backward chain)

usage: machine_test.py out.ttf
"""

import random
import sys

import uharfbuzz as hb
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

from machine import Read, Remap, Reverse, Step, Sweep, Track, cls, run

W = {"a": 1, "b": 2, "c": 3}
S = Track("S", lambda v: f"S.{v[0]}{v[1]}").add(("w", w) for w in W.values())
M = Track("M", lambda v: f"M.{v}").add(["raw"])
R = Track("R", lambda v: f"R.{v[0]}{v[1]}").add([("raw", c) for c in W])
sums = [("s", n) for n in range(10)]
passes = [
    Sweep("SUM", [S, M], [
        Step(S, [("w", w) for w in W.values()], [Read(S, 1, sums, optional=True)], lambda own, prev: ("s", min(9, own[1] + (prev[1] if prev else 0)))),
        Step(M, ["raw"], [Read(S, 0, sums), Read(S, 1, sums, optional=True)], lambda own, s, prev: min(s[1], 2 * (s[1] - (prev[1] if prev else 0))) if s[1] < 9 else None),
    ]),
    Reverse("BACK", Step(R, [("raw", c) for c in W], [Read(R, 1, [("n", k) for k in range(4)], optional=True)],
                         lambda own, nxt: ("n", 0) if own[1] == "b" else ("n", min(3, nxt[1] + 1) if nxt else 3))),
    Remap("FLAG", R, [("n", k) for k in range(4)], lambda v: ("near", int(v[1] <= 1))),
]
blocks = [p.fea() for p in passes]  # compiling fills in the values each track can hold
tracks = [S, M, R]
cells = [g for t in tracks for g in t.glyphs()]
start = lambda c: {"S": ("w", W[c]), "M": "raw", "R": ("raw", c)}  # noqa: E731
fea = ["languagesystem DFLT dflt; languagesystem latn dflt;"]
fea += [line for pre, _ in blocks for line in pre]
fea.append("lookup EXPAND { " + " ".join(f"sub {c} by {c} {' '.join(t.glyph(start(c)[t.name]) for t in tracks)};" for c in W) + " } EXPAND;")
fea.append(f"table GDEF {{ GlyphClassDef {cls(W)}, , {cls(cells)}, ; }} GDEF;")
fea.append("feature rclt {\n  lookup EXPAND;\n" + "\n".join(body for _, body in blocks) + "\n} rclt;")
order = [".notdef", *W, *cells]
fb = FontBuilder(1000, isTTF=True)
fb.setupGlyphOrder(order)
fb.setupCharacterMap({ord(c): c for c in W})
fb.setupGlyf({g: TTGlyphPen(None).glyph() for g in order})
fb.setupHorizontalMetrics({g: (0 if g in cells else 500, 0) for g in order})
fb.setupHorizontalHeader()
fb.setupNameTable({"familyName": "MachineTest", "styleName": "Regular"})
fb.setupOS2()
fb.setupPost()
addOpenTypeFeaturesFromString(fb.font, "\n".join(fea))
fb.save(sys.argv[1])
font = hb.Font(hb.Face(hb.Blob.from_file_path(sys.argv[1])))
random.seed(1)
texts = ["", "a", "b", "abc", "ccccc"] + ["".join(random.choice("abc") for _ in range(random.randint(1, 30))) for _ in range(2000)]
bad = n = 0
for text in texts:
    want = run(passes, [start(c) for c in text])
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf)
    got = [font.glyph_to_string(i.codepoint) for i in buf.glyph_infos]
    expect = [g for c, cell in zip(text, want) for g in [c] + [t.glyph(cell[t.name]) for t in tracks]]
    n += len(expect)
    if got != expect:
        bad += 1
        if bad < 4:
            print("differs:", text, "\n  font ", got, "\n  model", expect)
gsub = fb.font["GSUB"].table.LookupList.Lookup
print(f"font == model on {len(texts) - bad}/{len(texts)} texts ({n} glyphs); {len(gsub)} lookups, {sum(len(lk.SubTable) for lk in gsub)} subtables;", {p.name: p.stats for p in passes})
sys.exit(bool(bad))
