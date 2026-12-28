"""A font whose readings can be chosen by number: font-feature-settings: "salt" n on one kanji.

usage: number_font.py font.ttf out.ttf "Font Name"        (font.ttf.names.json beside the font, as gsub/*/build_font.sh leaves it)
1 = no ruby; 2, 3, ... = the readings of that kanji, in the order the font has them (at most 255: HarfBuzz keeps 8 bits). One lookup is put
before all others: the kanji -> the glyph it would have at the end of the rules. That glyph is not what the rules look for, so they leave it
alone, and the ruby is drawn as always. Without "salt" the font reads as before. out.ttf.numbers.json: glyph -> its number.
"""

import json
import os
import shutil
import sys
import time
from collections import defaultdict

from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables as ot

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../rule-ml"))
from correct import records  # noqa: E402

MOST = 255


def main(src, out, name):
    t0 = time.time()
    font = TTFont(src)
    names = json.load(open(src + ".names.json"))["names"]
    cmap, gsub = font.getBestCmap(), font["GSUB"].table
    by = defaultdict(list)
    for g, r in names.items():
        if g[0] == "u" and "." in g:
            by[int(g[1:].split(".")[0], 16)].append((g, r))
    alternates, number, over = {}, {}, 0
    for c, gs in by.items():
        if c not in cmap:
            continue
        none = next((g for g, r in gs if g.endswith(".keep") and r == "?"), None) or next((g for g, r in gs if r == "?"), None)
        pick = {}
        for g, r in gs:
            if r not in ("?", "~") and pick.get(r, cmap[c]) == cmap[c]:  # the rules start from the glyph in cmap: any other if there is one
                pick[r] = g
        if none is None:
            none = cmap[c]  # stays as it is
        order = list(pick)[: MOST - 1]
        over += len(pick) - len(order)
        alternates[cmap[c]] = [none, *(pick[r] for r in order)]
        at = {r: n + 2 for n, r in enumerate(order)}
        for g, r in gs:
            number[g] = 1 if r in ("?", "~") else at.get(r, 0)  # 0: has no number

    for lk in gsub.LookupList.Lookup:
        for st in lk.SubTable:
            st = getattr(st, "ExtSubTable", st)
            if hasattr(st, "ensureDecompiled"):
                st.ensureDecompiled()
            if type(st).__name__ in ("ContextSubst", "ChainContextSubst"):
                for r in records(st):
                    r.LookupListIndex += 1
    for f in {id(r.Feature): r.Feature for r in gsub.FeatureList.FeatureRecord}.values():
        f.LookupListIndex = [i + 1 for i in f.LookupListIndex]
    # ruby over several kanji (ひゅうが on 日向) is taken away from a kanji that stands alone. A numbered kanji stands alone in its element,
    # so that now takes a character behind it
    rank, subs, eased = font.getReverseGlyphMap(), [], 0
    over_many = {g for g, r in names.items() if "/" in r}
    for lk in gsub.LookupList.Lookup:
        for st in lk.SubTable:
            st = getattr(st, "ExtSubTable", st)
            if type(st).__name__ == "ContextSubst" and st.Format == 3 and st.GlyphCount == 1 and set(st.Coverage[0].glyphs) == over_many:
                behind = next(x.ExtSubTable for x in lk.SubTable if x.ExtSubTable.GlyphCount > 1)
                st.Coverage.append(behind.Coverage[1])
                st.GlyphCount, eased = 2, eased + 1
    assert eased, "SPREAD not found"
    keys = sorted(alternates, key=rank.get)
    for a in range(0, len(keys), 1500):
        st, ext = ot.AlternateSubst(), ot.ExtensionSubst()
        st.alternates = {k: alternates[k] for k in keys[a : a + 1500]}
        ext.Format, ext.ExtensionLookupType, ext.ExtSubTable = 1, 3, st
        subs.append(ext)
    lk = ot.Lookup()
    lk.LookupType, lk.LookupFlag, lk.SubTable, lk.SubTableCount = 7, 0, subs, len(subs)
    gsub.LookupList.Lookup.insert(0, lk)
    gsub.LookupList.LookupCount += 1
    feature, rec = ot.Feature(), ot.FeatureRecord()
    feature.FeatureParams, feature.LookupListIndex, feature.LookupCount = None, [0], 1
    rec.FeatureTag, rec.Feature = "salt", feature
    gsub.FeatureList.FeatureRecord.append(rec)  # after rclt: they stay in the order of their names
    n = gsub.FeatureList.FeatureCount = len(gsub.FeatureList.FeatureRecord)
    for s in gsub.ScriptList.ScriptRecord:
        for ls in [s.Script.DefaultLangSys, *(x.LangSys for x in s.Script.LangSysRecord)]:
            if ls:
                ls.FeatureIndex.append(n - 1)
                ls.FeatureCount = len(ls.FeatureIndex)
    font.cfg["fontTools.ttLib.tables.otBase:USE_HARFBUZZ_REPACKER"] = False
    for n in font["name"].names:
        if n.nameID in (1, 3, 4, 6):  # a name of its own, to install beside other versions
            n.string = name.replace(" ", "") if n.nameID == 6 else name
    font.save(out)
    shutil.copy(src + ".names.json", out + ".names.json")
    json.dump(number, open(out + ".numbers.json", "w"))
    print(f"{len(alternates)} kanji, {sum(map(len, alternates.values()))} choices, {over} readings without a number; {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main(*sys.argv[1:])
