"""The test font of run_join.js. usage: run_join_font.py base.ttf out.ttf"""

import sys

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.ttLib import TTFont

f = TTFont(sys.argv[1])
kanji, kana = (f.getBestCmap()[ord(c)] for c in "下り")
order = f.getGlyphOrder()
f["glyf"].glyphs["WIDE"] = f["glyf"][kanji]
f.setGlyphOrder(order + ["WIDE"])
f["hmtx"]["WIDE"] = (3000, 0)
if "vmtx" in f:
    f["vmtx"]["WIDE"] = (3000, 0)
addOpenTypeFeaturesFromString(f, f"lookup W {{ sub {kanji} by WIDE; }} W; feature rclt {{ lookup C {{ sub {kanji}' lookup W {kana}; }} C; }} rclt;")
f.save(sys.argv[2])
