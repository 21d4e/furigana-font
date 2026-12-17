# Does a pass repeated N times cost N times the bytes? (identical lookups written N times)
import io, sys
from fontTools.ttLib import TTFont
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
import uharfbuzz as hb
B = "/home/user/Mengshen-pinyin-font/res/fonts/SawarabiMincho-Regular.ttf"
f0 = TTFont(B); cmap = f0.getBestCmap(); kana = [cmap[c] for c in range(0x3041, 0x3090) if c in cmap]
def build(n):
    f = TTFont(B); f.tables.pop("GSUB", None)
    # one step of "bubble": swap-like rewrite: (x, next) -> next kana in the list, 79*79 contexts in classes of 1
    rules = "\n".join(f"  sub {a} {b}' lookup NEXT;" for a in kana[:40] for b in kana[:40])
    nxt = " ".join(f"sub {a} by {b};" for a, b in zip(kana, kana[1:] + kana[:1]))
    fea = f"lookup NEXT useExtension {{ {nxt} }} NEXT;\nfeature rclt {{\n" + "\n".join(f" lookup P{i} useExtension {{\n{rules}\n }} P{i};" for i in range(n)) + "\n} rclt;"
    addOpenTypeFeaturesFromString(f, fea); buf = io.BytesIO(); f.save(buf); data = buf.getvalue()
    font = hb.Font(hb.Face(data)); b = hb.Buffer(); b.add_str("あいうえお"); b.guess_segment_properties(); hb.shape(font, b, {})
    return len(TTFont(io.BytesIO(data)).reader["GSUB"]), [font.glyph_to_string(i.codepoint) for i in b.glyph_infos]
for n in (1, 2, 8, 32):
    print(n, *build(n))
