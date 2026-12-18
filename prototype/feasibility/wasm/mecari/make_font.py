# Makes a font that shapes with Mecari in HarfBuzz's Wasm shaper.
# usage: make_font.py in.ttf mecari.wasm model.store.xz pron_aligner.bin out.ttf
#   Adds: 'Wasm' (build.py -DHB), 'Mxz ' (store_xz.py), 'Mal ' (the aligner), ruby glyphs for the kana (each kana
#   of the font, drawn half size and raised above the line, with half the advance; not in cmap) and 'Rby ', the
#   map from kana to them (u32 count, then pairs of u32 codepoint, u32 glyph id).
import struct, sys
from fontTools.ttLib import TTFont, newTable
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen

src, wasm, mxz, mal, out = sys.argv[1:6]
f = TTFont(src)
upem = f['head'].unitsPerEm
cmap = f.getBestCmap()
gs = f.getGlyphSet()
glyf, hmtx = f['glyf'], f['hmtx']
kana = [cp for cp in list(range(0x3041, 0x3097)) + list(range(0x30A1, 0x30FD)) if cp in cmap]
order = list(f.getGlyphOrder())
new = {}
for cp in kana:
    pen = TTGlyphPen(gs)
    gs[cmap[cp]].draw(TransformPen(pen, (0.5, 0, 0, 0.5, 0, 0.88 * upem)))
    new[f'ruby.{cp:04X}'] = (cp, pen.glyph())
order += list(new)
f.setGlyphOrder(order)
glyf.setGlyphOrder(order)
pairs = []
for name, (cp, g) in new.items():
    glyf.glyphs[name] = g
    g.recalcBounds(glyf)
    hmtx[name] = (hmtx[cmap[cp]][0] // 2, getattr(g, 'xMin', 0))
    pairs.append((cp, order.index(name)))
f['maxp'].numGlyphs = len(order)
if 'post' in f:
    f['post'].formatType = 3.0   # no glyph names to extend
for tag, path in (('Wasm', wasm), ('Mxz ', mxz), ('Mal ', mal)):
    t = newTable(tag); t.data = open(path, 'rb').read(); f[tag] = t
t = newTable('Rby ')
t.data = struct.pack('<I', len(pairs)) + b''.join(struct.pack('<II', cp, gid) for cp, gid in pairs)
f['Rby '] = t
f.save(out)
print(f'{out}: {len(pairs)} ruby glyphs, {len(order)} glyphs')
