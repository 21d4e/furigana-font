"""Makes a font that shapes with this folder's crate in HarfBuzz's Wasm shaper.

usage: make_font.py in.ttf mecari_hb.wasm analyzer-model.bin out.ttf

Adds 'Wasm' (the crate), 'Mrs ' (convert.py's model), ruby glyphs for the kana (each kana of the font, small and raised above
the line, in many widths; not in cmap), room for them above the line, and 'Rby ', all in u32:
  kana count n, width count m
  REACH, GAP, LEAN, EDGE_LEFT, EDGE_RIGHT, SPREAD, SQUEEZE of ruby/ruby_style.py, in 1/10000
  m widths, the first full, then narrower and narrower, in 1/10000 of the full width
  n records, by code point: code point, then m glyph ids, one per width
"""

import os
import struct
import sys

from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont, newTable

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../ruby"))
import ruby_style as style  # noqa: E402

UNIT = 10000


def main(src, wasm, model, out):
    f = TTFont(src)
    em, cmap, glyf, hmtx = f["head"].unitsPerEm, f.getBestCmap(), f["glyf"], f["hmtx"]
    kana = [cp for cp in [*range(0x3041, 0x3097), *range(0x30A1, 0x30FD)] if cp in cmap]
    levels = range(UNIT, UNIT // 10 - 1, -UNIT // 50)  # 100%, 98%, ... 10%
    order = list(f.getGlyphOrder())
    records = b""
    for cp in kana:
        gids = []
        for w in levels:
            pen, name, k = TTGlyphPen(glyf.glyphs), f"ruby{w}.{cp:04X}", w / UNIT * style.SIZE
            style.put(pen, cmap[cp], k, 0, em)
            glyf.glyphs[name] = pen.glyph()
            glyf.glyphs[name].recalcBounds(glyf)
            hmtx[name] = (round(hmtx[cmap[cp]][0] * k), glyf.glyphs[name].xMin)
            gids.append(len(order))
            order.append(name)
        records += struct.pack(f"<{1 + len(gids)}I", cp, *gids)
    f.setGlyphOrder(order)
    glyf.setGlyphOrder(order)
    f["maxp"].numGlyphs = len(order)
    if "post" in f:
        f["post"].formatType = 3.0  # no glyph names to extend
    style.line_height(f)
    rule = [round(x * UNIT) for x in (style.REACH, style.GAP, style.LEAN, style.EDGE_LEFT, style.EDGE_RIGHT, style.SPREAD, style.SQUEEZE)]
    with open(wasm, "rb") as w, open(model, "rb") as m:
        tables = {"Wasm": w.read(), "Mrs ": m.read()}
    tables["Rby "] = struct.pack(f"<{9 + len(levels)}I", len(kana), len(levels), *rule, *levels) + records
    for tag, data in tables.items():
        f[tag] = newTable(tag)
        f[tag].data = data
    f.save(out)
    print(f"{out}: {len(kana)} ruby kana in {len(levels)} widths, {len(order)} glyphs")


if __name__ == "__main__":
    main(*sys.argv[1:])
