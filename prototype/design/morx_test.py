# Does a morx state machine (AAT) run in HarfBuzz, with no GSUB in the font?  あ then い -> う
import io, sys
from fontTools.ttLib import TTFont, newTable
import uharfbuzz as hb
B = "/home/user/Mengshen-pinyin-font/res/fonts/SawarabiMincho-Regular.ttf"
f = TTFont(B); cmap = f.getBestCmap(); A, I, U = cmap[0x3042], cmap[0x3044], cmap[0x3046]
for t in ("GSUB", "GPOS"): f.tables.pop(t, None)
def tr(cls, new, cur=65535, flags=""):
    fl = f'<Flags value="{flags}"/>' if flags else ""
    return f'<Transition onGlyphClass="{cls}"><NewState value="{new}"/>{fl}<ReservedFlags value="0"/><MarkIndex value="65535"/><CurrentIndex value="{cur}"/></Transition>'
states = []
for s in (0, 1, 2):
    rows = [tr(c, 0) for c in range(4)] + [tr(4, 2), tr(5, 0, 0 if s == 2 else 65535)]
    states.append(f'<State index="{s}">' + "".join(rows) + "</State>")
xml = f'''<?xml version="1.0" encoding="UTF-8"?><ttFont><morx>
<Version value="2"/><Reserved value="0"/>
<MorphChain index="0"><DefaultFlags value="0x00000001"/>
<MorphFeature index="0"><FeatureType value="1"/><FeatureSetting value="2"/><EnableFlags value="0x00000001"/><DisableFlags value="0xFFFFFFFF"/></MorphFeature>
<MorphSubtable index="0"><TextDirection value="Horizontal"/><ProcessingOrder value="LayoutOrder"/><SubFeatureFlags value="0x00000001"/>
<ContextualMorph><StateTable>
<GlyphClass glyph="{A}" value="4"/><GlyphClass glyph="{I}" value="5"/>
{"".join(states)}
<PerGlyphLookup index="0"><Lookup glyph="{I}" value="{U}"/></PerGlyphLookup>
</StateTable></ContextualMorph></MorphSubtable></MorphChain></morx></ttFont>'''
open("build/morx/morx.ttx", "w").write(xml)
f.importXML("build/morx/morx.ttx")
for n in f["name"].names:
    if n.nameID in (1, 3, 4, 6): n.string = "MorxTest"
f.save("build/morx/morx.ttf"); g = TTFont("build/morx/morx.ttf"); g.flavor = "woff2"; g.save("build/morx/morx.woff2")
font = hb.Font(hb.Face(hb.Blob.from_file_path("build/morx/morx.ttf")))
for s in ("あい", "いい", "あああい", "あ、い"):
    b = hb.Buffer(); b.add_str(s); b.guess_segment_properties(); hb.shape(font, b, {})
    print(s, [font.glyph_to_string(i.codepoint) for i in b.glyph_infos], "(う =", U + ")")
