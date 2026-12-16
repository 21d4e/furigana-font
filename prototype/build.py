"""Throwaway: build a ruby font for 80 kanji. usage: build.py data.json base.ttf out.ttf fit|widen"""

import json
import sys

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable

data_path, base_path, out_path, mode = sys.argv[1:5]
d = json.load(open(data_path))
font = TTFont(base_path)
cmap = dict(font.getBestCmap())
glyf, hmtx, GS = font["glyf"], font["hmtx"], font.getGlyphSet()
EM, RUBY, RUBY_Y, ASCENT = 1000, 0.5, 940, 1400
GODAN = {"る": "らりるれろっ", "く": "かきくけこいっ", "ぐ": "がぎぐげごい", "す": "さしすせそ", "む": "まみむめもん",
         "ぶ": "ばびぶべぼん", "ぬ": "なにぬねのん", "つ": "たちつてとっ", "う": "わいうえおっ", "い": "いくかけさ"}  # fmt: skip


def gname(ch):
    return cmap[ord(ch)]


def make(name, kanji, ruby):
    """Composite glyph: kanji at full size, ruby kana above. `fit` squeezes kana, `widen` grows the advance."""
    n, width = len(ruby), EM * len(kanji)
    pen = TTGlyphPen(GS)
    if mode == "widen":
        adv = max(width, int(n * EM * RUBY))
        sx = RUBY
    else:
        adv = width
        sx = min(RUBY, width / (n * EM))
    pad = (adv - width) // 2
    for i, k in enumerate(kanji):
        pen.addComponent(gname(k), (1, 0, 0, 1, pad + i * EM, 0))
    step = max(sx * EM, adv / n) if n > 1 else sx * EM  # spread ruby evenly over the base
    x0 = (adv - (step * (n - 1) + sx * EM)) / 2
    for i, k in enumerate(ruby):
        pen.addComponent(gname(k), (sx, 0, 0, RUBY, round(x0 + i * step), RUBY_Y))
    glyf[name] = pen.glyph()
    hmtx[name] = (adv, 0)
    if "vmtx" in font:
        font["vmtx"][name] = (EM, 0)


# reading inventory per kanji: dictionary readings + variants seen in words
inv = {c: list(rs) for c, rs in d["readings"].items()}
for w, a in d["words"].items():
    for c, r in zip([x for x in w if x in inv], a):
        if r not in inv[c]:
            inv[c].append(r)
for c in inv:
    for r in (d["iso"][c], d["comp"][c]):
        if r not in inv[c]:
            inv[c].append(r)

uvs = {0xE01E0: []}
u = lambda c: f"u{ord(c):04X}"  # noqa: E731
for c, rs in inv.items():
    make(f"{u(c)}.def", c, d["iso"][c])
    uvs[0xE01E0].append((ord(c), gname(c)))  # no ruby
    for i, r in enumerate(rs):
        make(f"{u(c)}.r{i}", c, r)
        uvs.setdefault(0xE01E1 + i, []).append((ord(c), f"{u(c)}.r{i}"))
for c in inv:
    for t in font["cmap"].tables:
        if t.isUnicode() and ord(c) in t.cmap:
            t.cmap[ord(c)] = f"{u(c)}.def"
juku = {w: k for w, k in d["jukujikun"].items() if all(c in inv for c in w)}
for w, k in juku.items():
    make("lig_" + "_".join(u(c) for c in w), w, k)

sub14 = CmapSubtable.newSubtable(14)
sub14.platformID, sub14.platEncID, sub14.language, sub14.cmap, sub14.uvsDict = 0, 5, 0, {}, uvs
font["cmap"].tables.append(sub14)

# --- GSUB ---
nmax = max(len(rs) for rs in inv.values())
fea = ["languagesystem DFLT dflt;", "languagesystem hani dflt;", "languagesystem kana dflt;"]
fea.append("@DEF = [" + " ".join(f"{u(c)}.def" for c in inv) + "];")
fea.append("@ANY = [@DEF " + " ".join(f"{u(c)}.r{i}" for c in inv for i in range(len(inv[c]))) + "];")
for i in range(nmax):
    subs = " ".join(f"sub {u(c)}.def by {u(c)}.r{i};" for c in inv if i < len(inv[c]))
    fea.append(f"lookup R{i} {{ {subs} }} R{i};")
comp = " ".join(f"sub {u(c)}.def by {u(c)}.r{inv[c].index(d['comp'][c])};" for c in inv)
fea.append(f"lookup COMP {{ {comp} }} COMP;")

fea.append("feature rclt {")
fea.append(" lookup JUKU {")
for w in sorted(juku, key=len, reverse=True):
    fea.append(f"  sub {' '.join(u(c) + '.def' for c in w)} by lig_{'_'.join(u(c) for c in w)};")
fea.append(" } JUKU;")
fea.append(" lookup WORDS {")
for w in sorted(d["words"], key=len, reverse=True):
    a = iter(d["words"][w])
    if not all(c in inv or ord(c) in cmap for c in w):
        continue
    seq = [f"{u(c)}.def' lookup R{inv[c].index(next(a))}" if c in inv else gname(c) + "'" for c in w]
    fea.append(f"  sub {' '.join(seq)};")
fea.append(" } WORDS;")
fea.append(" lookup OKURI {")
seen, conflicts = {}, []
for c in inv:
    for stem, oku in d["okuri"][c]:
        ctxs = [oku[:-1]] if len(oku) >= 2 else list(GODAN.get(oku, oku))
        for ctx in ctxs:
            if (c, ctx) in seen:
                if seen[c, ctx] != stem:
                    conflicts.append((c, ctx, seen[c, ctx], stem))
                continue
            seen[c, ctx] = stem
            if all(ord(k) in cmap for k in ctx):
                fea.append(f"  sub {u(c)}.def' lookup R{inv[c].index(stem)} {' '.join(gname(k) for k in ctx)};")
fea.append(" } OKURI;")
fea.append(" lookup COMPOUND { sub @DEF' lookup COMP @ANY; sub @ANY @DEF' lookup COMP; } COMPOUND;")
fea.append("} rclt;")
font.tables.pop("GSUB", None)
open(out_path + ".fea", "w").write("\n".join(fea))
addOpenTypeFeaturesFromString(font, "\n".join(fea))

font["hhea"].ascent = font["OS/2"].sTypoAscender = font["OS/2"].usWinAscent = ASCENT
font["maxp"].numGlyphs = len(font.getGlyphOrder())
for n in font["name"].names:
    if n.nameID in (1, 3, 4, 6, 16):
        n.string = f"FuriganaProto-{mode}"
font["name"].names = [n for n in font["name"].names if n.nameID != 16]
font.save(out_path)
print(f"{out_path}: glyphs={font['maxp'].numGlyphs} word rules={len(d['words'])} jukujikun={len(juku)} "
      f"okurigana rules={len(seen)} okurigana conflicts={len(conflicts)}")  # fmt: skip
print("  conflicts:", conflicts[:12])
names = {f"{u(c)}.def": c + "(" + d["iso"][c] + ")" for c in inv}
names |= {f"{u(c)}.r{i}": f"{c}({r})" for c in inv for i, r in enumerate(inv[c])}
names |= {"lig_" + "_".join(u(c) for c in w): f"{w}({k})" for w, k in juku.items()}
json.dump(names, open(out_path + ".names.json", "w"), ensure_ascii=False)
