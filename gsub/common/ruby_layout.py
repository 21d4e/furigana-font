"""Ruby as glyphs of its own, and long ruby that leans over its neighbours.  usage: ruby_layout.py in.ttf out.ttf sentences.jsonl ...

in.ttf comes from make_font.py, where every kanji + reading is one glyph and the ruby is squeezed into the width of its kanji:
three kana (わたし, しょう) get two thirds of their width. Two steps are added after the readings are settled:
  RUBY    the glyph of a kanji with ruby -> the ruby (advance 0) + the kanji alone, under the same glyph name as before
  LEAN    ruby of 3 or more kana on one kanji takes a wider shape where there is room beside the kanji
The numbers are in ruby/ruby_style.py; the Wasm font uses the space beside a kanji more freely (ruby/README.md). Room, in widths of the kanji: 0.25 over kana, punctuation, a kanji without ruby or with ruby of one kana (that leaves 0.25 free on each
side); where the font sees no neighbour (the end of a line, or where Chromium cut the text) or a narrow one, 0.06 to the left, so that a
line that starts with わたし is not clipped by its box, and 0.19 to the right, which together fit a space; none over a kanji with
ruby of two or more kana. So two rubies never meet inside the text the font sees.
There is no glyph number left for wider shapes of every reading, so they are made for those the sentences have at least OFTEN times.
"""

import json
import os
import shutil
import sys
from collections import Counter, defaultdict

from fontTools.otlLib import builder as otl
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables as ot
from rules import load

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../ruby"))
import ruby_style  # noqa: E402

SEEN, LEFT, RIGHT = ruby_style.LEAN, ruby_style.EDGE_LEFT, ruby_style.EDGE_RIGHT  # LEFT, RIGHT: no neighbour in sight
EM = 1000
OFTEN = 2


def kana(r):
    return "" if r in ("~", "?") else r.split("/")[0]


def main(src, out, *texts):
    used = Counter(lab.split("/")[0] for p in texts for _, labels in load(p) for lab in labels if lab)
    font = TTFont(src)
    names = json.load(open(src + ".names.json"))["names"]
    glyf, hmtx = font["glyf"], font["hmtx"]
    old = font.getGlyphOrder()
    marks = {g for g, c in font["GDEF"].table.GlyphClassDef.classDefs.items() if c == 3}

    # every kind of ruby once: (over, kana, width of the kanji, outline) -> the glyphs that carry it
    kinds = defaultdict(list)
    for g, r in names.items():
        if kana(r):
            base, *kanas = glyf[g].components
            assert len(kanas) == len(kana(r)), g
            kinds[int(r.split("/")[1]) if "/" in r else 1, len(kanas), kana(r), hmtx[g][0], tuple((c.glyphName, c.transform[0][0], c.transform[1][1], c.x, c.y) for c in kanas)].append(g)
    ruby_of, shapes, lean = {}, {}, defaultdict(dict)  # glyph -> ruby; ruby -> (over, kana); (left, right room) -> {ruby: wider ruby}

    def draw(name, kanas):
        pen = TTGlyphPen(glyf.glyphs)
        for g, k, h, x, y in kanas:
            pen.addComponent(g, (k, 0, 0, h, x, y))
        glyf[name] = pen.glyph()
        glyf[name].recalcBounds(glyf)
        hmtx[name] = (0, glyf[name].xMin)

    rooms = [(a, b) for a in (0, LEFT, SEEN) for b in (0, RIGHT, SEEN)]
    wider = []
    for i, ((over, n, text, w, kanas), gs) in enumerate(sorted(kinds.items())):  # sorted: ruby of one kana, and of one kanji, in one block of glyph numbers
        r = f"ruby{i}"
        draw(r, kanas)
        shapes[r] = over, n
        ruby_of |= dict.fromkeys(gs, r)
        if over == 1 and n * ruby_style.SIZE * EM > w and used[text] >= OFTEN:
            wider.append((r, n, w, kanas))
    for left, right in rooms[1:]:
        for r, n, w, kanas in wider:
            room = (1 + left + right) * w
            k = ruby_style.fit(n, room / EM)
            x0 = -left * w + (room - k * n * EM) / 2
            v = f"{r}.l{int(left * 1000)}r{int(right * 1000)}"
            draw(v, [(g, k, h, round(x0 + i * k * EM), y) for i, (g, _, h, _, y) in enumerate(kanas)])
            lean[left, right][r] = v
    for g in ruby_of:
        base = glyf[g].components[0]
        pen = TTGlyphPen(glyf.glyphs)
        pen.addComponent(base.glyphName, (1, 0, 0, 1, base.x, base.y))
        glyf[g] = pen.glyph()
        glyf[g].recalcBounds(glyf)
        hmtx[g] = (hmtx[g][0], glyf[g].xMin)
    font.setGlyphOrder(list(glyf.glyphOrder))
    assert len(glyf.glyphOrder) < 65536
    num = font.getReverseGlyphMap(rebuild=True)
    cover = lambda gs: otl.buildCoverage(gs, num)  # noqa: E731

    lookups = font["GSUB"].table.LookupList.Lookup

    def lookup(kind, subtables, flag=0):
        lk = ot.Lookup()
        lk.LookupType, lk.LookupFlag, lk.SubTable = 7, flag, []
        for st in subtables:
            x = ot.ExtensionSubst()
            x.Format, x.ExtensionLookupType, x.ExtSubTable = 1, kind, st
            lk.SubTable.append(x)
        lk.SubTableCount = len(lk.SubTable)
        lookups.append(lk)
        return len(lookups) - 1

    split = []
    pairs = sorted(ruby_of.items(), key=lambda x: num[x[0]])
    for at in range(0, len(pairs), 5000):
        st = ot.MultipleSubst()
        st.mapping = {g: [r, g] for g, r in pairs[at : at + 5000]}
        split.append(st)
    first = lookup(2, split)
    call = {}
    for room, m in lean.items():
        st = ot.SingleSubst()
        st.mapping = m
        call[room] = lookup(1, [st])

    # who stands beside, once RUBY has made the line "ruby kanji ruby kanji kana"
    kanji = list(names)  # with or without ruby
    wide = [g for g in old if g not in marks and g != ".notdef" and hmtx[g][0] >= ruby_style.NARROW * EM]
    long = [r for r, (over, n) in shapes.items() if over == 1 and n > 1] + [v for m in lean.values() for v in m.values()]
    group = defaultdict(list)
    for r, (over, _) in shapes.items():
        if over > 1:
            group[over].append(r)
    lefts = [([rs] + [wide] * n, 0) for n, rs in sorted(group.items())] + [([long, kanji], 0), ([wide], SEEN), ([], LEFT)]
    rights = [([kanji, long + sum(group.values(), [])], 0), ([kanji, [*wide, *(r for r, x in shapes.items() if x == (1, 1))]], SEEN), ([], RIGHT)]
    rules = []
    for before, a in lefts:
        for after, b in rights:
            st = ot.ChainContextSubst()
            st.Format = 3
            st.BacktrackCoverage = [cover(gs) for gs in reversed(before)]
            st.InputCoverage = [cover([r for r, *_ in wider])]
            st.LookAheadCoverage = [cover(gs) for gs in after]
            st.SubstLookupRecord = []
            if (a, b) in call:
                rec = ot.SubstLookupRecord()
                rec.SequenceIndex, rec.LookupListIndex = 0, call[a, b]
                st.SubstLookupRecord = [rec]
            for x, y in (("Backtrack", before), ("Input", [0]), ("LookAhead", after)):
                setattr(st, x + "GlyphCount", len(y))
            st.SubstCount = len(st.SubstLookupRecord)
            rules.append(st)
    last = lookup(6, rules, 8)  # 8: IgnoreMarks
    font["GSUB"].table.LookupList.LookupCount = len(lookups)
    done = set()
    for r in font["GSUB"].table.FeatureList.FeatureRecord:
        if r.FeatureTag == "rclt" and id(r.Feature) not in done:
            done.add(id(r.Feature))
            r.Feature.LookupListIndex = [*r.Feature.LookupListIndex, first, last]
            r.Feature.LookupCount = len(r.Feature.LookupListIndex)
    assert done
    if len(font["GSUB"].table.LookupList.Lookup) > 1000:  # with the table of corrections: see correct.py
        font.cfg["fontTools.ttLib.tables.otBase:USE_HARFBUZZ_REPACKER"] = False
    font.save(out)
    if src != out:
        shutil.copy(src + ".names.json", out + ".names.json")
    f = TTFont(out)
    f.flavor = "woff2"
    f.save(out + ".woff2")
    print(f"ruby: {len(shapes)} shapes of {len(ruby_of)} kanji with ruby, {len(wider)} of them with {len(lean)} wider ones; {len(font.getGlyphOrder())} glyphs; "
          f"ttf {os.path.getsize(out)} bytes, woff2 {os.path.getsize(out + '.woff2')} bytes")  # fmt: skip


if __name__ == "__main__":
    main(*sys.argv[1:])
