"""A font in which no kanji has ruby yet, with a glyph for every reading the table can give. ../../rule-ml/correct.py then puts the table in.

usage: bare_font.py base.ttf table.json numbers.json out.ttf        (numbers.json: as for make_font.py)
Of the lookups of make_font.py only these are here: EXPAND, SPREAD (the ruby of a whole word) and PAIR (two kanji: both with ruby or none).
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "../../common"), os.path.join(HERE, "../../rule"), os.path.join(HERE, "../../../ruby")]
import make_font as mf
import number_machine as nm
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from rules import BARE

import ruby_style


def main(base, table, numbers, out):
    answers = {k: sorted({to for *_, to in t["answers"]} - {BARE}) for k, t in json.load(open(table, encoding="utf-8"))["table"].items()}
    nm.setup(json.load(open(numbers, encoding="utf-8")))
    nm.COUNTERS = ""  # no kanji gets the glyphs of the number machine
    font = TTFont(base)
    g = mf.Glyphs(font, {k: [BARE, [[0, "", "", r] for r in rs]] for k, rs in answers.items()})
    g.add("nocell", TTGlyphPen(None).glyph(), 0)
    kanji = [g.first(c) for c in map(chr, sorted(g.cmap)) if c in g.inv]
    fea = ["languagesystem DFLT dflt; languagesystem hani dflt; languagesystem kana dflt; languagesystem latn dflt;"]
    fea += ["lookup EXPAND useExtension {", *(f"  sub {v} by {v} nocell;" for v in kanji), "} EXPAND;"]
    fea.append(f"table GDEF {{ GlyphClassDef {mf.cls(g.base + list(g.names))}, , [nocell], ; }} GDEF;")
    last = mf.neighbour_lookups(g, fea)
    fea += ["feature rclt {\n  lookup EXPAND;", *last, "} rclt;"]
    font.tables.pop("GSUB", None)
    addOpenTypeFeaturesFromString(font, "\n".join(fea))
    for st in font["GSUB"].table.LookupList.Lookup[0].SubTable:  # only the kanji: correct.py adds the cells
        mapping = getattr(st, "ExtSubTable", st).mapping
        for v in mapping:
            mapping[v] = mapping[v][:1]
    for v in g.names:
        g.glyf[v].recalcBounds(g.glyf)
        g.hmtx[v] = (g.hmtx[v][0], g.glyf[v].xMin)
    ruby_style.line_height(font)
    font.save(out)
    with open(out + ".names.json", "w", encoding="utf-8") as f:
        json.dump({"names": g.names | {g.plain[k]: "~" for k in g.inv}}, f, ensure_ascii=False)
    print(f"{len(g.inv)} kanji, {len(font.getGlyphOrder())} glyphs, {os.path.getsize(out)} bytes")


if __name__ == "__main__":
    main(*sys.argv[1:])
