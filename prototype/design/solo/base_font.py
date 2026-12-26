"""A font without any rule: every kanji bare, SPREAD and PAIR to tidy the ruby. correct.py puts the network's table in.
usage: base_font.py base.ttf corrections.json numbers.json out.ttf        (only the readings the table can show get a glyph)"""
import sys, json, os
sys.path.insert(0, 'gsub')
import make_font as mf
import number_machine as nm
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
base, rules, numbers, out = sys.argv[1:]
rules = {k: ['?', [[0, '', '', x] for x in sorted({r[3] for r in t['answers']} - {'?'})]] for k, t in json.load(open(rules))['table'].items()}
nm.setup(json.load(open(numbers)))
nm.COUNTERS = ''  # numbers are the network's business too
font = TTFont(base); g = mf.Glyphs(font, rules)
g.add('nocell', TTGlyphPen(None).glyph(), 0)
fea = ["languagesystem DFLT dflt; languagesystem hani dflt; languagesystem kana dflt; languagesystem latn dflt;", "lookup EXPAND useExtension {"]
fea += [f"  sub {g.first(c)} by {g.first(c)} nocell;" for c in map(chr, sorted(g.cmap)) if c in g.inv] + ["} EXPAND;"]
fea.append(f"table GDEF {{ GlyphClassDef {mf.cls(g.base + list(g.names))}, , [nocell], ; }} GDEF;")
last = mf.neighbour_lookups(g, fea)
fea += ["feature rclt {\n  lookup EXPAND;", *last, "} rclt;"]
font.tables.pop("GSUB", None)
addOpenTypeFeaturesFromString(font, "\n".join(fea))
for st in font["GSUB"].table.LookupList.Lookup[0].SubTable:  # the kanji alone: correct.py adds the cells
    m = getattr(st, "ExtSubTable", st).mapping
    for k in m: m[k] = m[k][:1]
for v in g.names:
    g.glyf[v].recalcBounds(g.glyf); g.hmtx[v] = (g.hmtx[v][0], g.glyf[v].xMin)
mf.ruby_style.line_height(font)
font.save(out)
json.dump({"names": g.names | {g.plain[k]: "~" for k in g.inv}}, open(out + ".names.json", "w"), ensure_ascii=False)
print(len(g.inv), 'kanji', len(font.getGlyphOrder()), 'glyphs', os.path.getsize(out), 'bytes')
