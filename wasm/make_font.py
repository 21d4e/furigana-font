# Makes a font that shapes with mecari-rs in HarfBuzz's Wasm shaper.
# usage: make_font.py in.ttf mecari_hb.wasm mecari-rs.bin out.ttf
#   Adds: 'Wasm' (this folder's crate), 'Mrs ' (convert.py's model), ruby glyphs for the kana (each kana
#   of the font, drawn half size and raised above the line, with half the advance, and again condensed to 80, 65
#   and 50% of that width; not in cmap) and 'Rby ', the map from kana to them: u32 kana count n, u32 width count
#   m, m u32 widths in percent, then n records of u32 codepoint and m u32 glyph ids, one per width.
import struct, sys
from fontTools.ttLib import TTFont, newTable
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen

src, wasm, model, out = sys.argv[1:5]
f = TTFont(src)
upem = f['head'].unitsPerEm
cmap = f.getBestCmap()
gs = f.getGlyphSet()
glyf, hmtx = f['glyf'], f['hmtx']
kana = [cp for cp in list(range(0x3041, 0x3097)) + list(range(0x30A1, 0x30FD)) if cp in cmap]
LEVELS = (100, 80, 65, 50)   # widths of the ruby glyphs, in percent of the half-size kana
order = list(f.getGlyphOrder())
new = {}
for pct in LEVELS:
    for cp in kana:
        pen = TTGlyphPen(gs)
        gs[cmap[cp]].draw(TransformPen(pen, (0.5 * pct / 100, 0, 0, 0.5, 0, 0.88 * upem)))
        new[f'ruby{pct}.{cp:04X}'] = (cp, pct, pen.glyph())
order += list(new)
f.setGlyphOrder(order)
glyf.setGlyphOrder(order)
gids = {}
for name, (cp, pct, g) in new.items():
    glyf.glyphs[name] = g
    g.recalcBounds(glyf)
    hmtx[name] = (hmtx[cmap[cp]][0] * pct // 200, getattr(g, 'xMin', 0))
    gids.setdefault(cp, []).append(order.index(name))
f['maxp'].numGlyphs = len(order)
if 'post' in f:
    f['post'].formatType = 3.0   # no glyph names to extend
for tag, path in (('Wasm', wasm), ('Mrs ', model)):
    t = newTable(tag); t.data = open(path, 'rb').read(); f[tag] = t
t = newTable('Rby ')
t.data = struct.pack('<II', len(kana), len(LEVELS)) + struct.pack(f'<{len(LEVELS)}I', *LEVELS)
t.data += b''.join(struct.pack(f'<{1 + len(LEVELS)}I', cp, *gids[cp]) for cp in kana)
f['Rby '] = t
f.save(out)
print(f'{out}: {len(kana)} ruby kana in {len(LEVELS)} widths, {len(order)} glyphs')
