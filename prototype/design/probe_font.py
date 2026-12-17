"""Run-visibility probe: a font that underlines every glyph towards each neighbour it can see while shaping.
A continuous underline = one shaping run. A gap = the font cannot pass anything across that point.
usage: probe_font.py base.ttf out.ttf "characters to keep"
"""
import sys

from fontTools import subset
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

base, out, chars = sys.argv[1:4]
opts = subset.Options()
opts.layout_features = []
opts.glyph_names = True
opts.notdef_outline = True
sub = subset.Subsetter(opts)
font = TTFont(base)
sub.populate(text=chars)
sub.subset(font)
cmap = font.getBestCmap()
glyf, hmtx = font["glyf"], font["hmtx"]
names = sorted(set(cmap.values()))


def bar(pen, x0, x1):
    pen.moveTo((x0, -110)); pen.lineTo((x0, -60)); pen.lineTo((x1, -60)); pen.lineTo((x1, -110)); pen.closePath()  # noqa: E702


for g in names:
    adv = hmtx[g][0]
    for suffix, spans in ((".l", [(0, adv // 2)]), (".r", [(adv // 2, adv)]), (".lr", [(0, adv)])):
        pen = TTGlyphPen(font.getGlyphSet())
        # copy outline (decomposed) then add the bar
        font.getGlyphSet()[g].draw(pen)
        for x0, x1 in spans:
            bar(pen, x0, x1)
        glyf[g + suffix] = pen.glyph()
        hmtx[g + suffix] = (hmtx[g][0] + {'.l':50,'.r':100,'.lr':150}[suffix], hmtx[g][1])
        if "vmtx" in font:
            font["vmtx"][g + suffix] = font["vmtx"][g]
B = " ".join(names)
fea = f"""
languagesystem DFLT dflt; languagesystem hani dflt; languagesystem kana dflt; languagesystem latn dflt;
@BASE = [{B}];
@R = [{" ".join(n + ".r" for n in names)}];
@L = [{" ".join(n + ".l" for n in names)}];
@LR = [{" ".join(n + ".lr" for n in names)}];
lookup TO_R {{ sub @BASE by @R; }} TO_R;
lookup TO_L {{ sub @BASE by @L; sub @R by @LR; }} TO_L;
feature rclt {{
  lookup SEES_RIGHT {{ sub @BASE' lookup TO_R @BASE; }} SEES_RIGHT;
  lookup SEES_LEFT {{ sub [@BASE @R @L @LR] [@BASE @R]' lookup TO_L; }} SEES_LEFT;
}} rclt;
"""
font.tables.pop("GSUB", None)
addOpenTypeFeaturesFromString(font, fea)
for n in font["name"].names:
    if n.nameID in (1, 3, 4, 6):
        n.string = "RunProbe"
font["name"].names = [n for n in font["name"].names if n.nameID != 16]
font.save(out)
import os
print(out, os.path.getsize(out), "bytes", len(font.getGlyphOrder()), "glyphs")
