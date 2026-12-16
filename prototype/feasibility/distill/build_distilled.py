"""Feasibility 3: compile distilled rules into a real font and check that it reads like the rule table.

usage: build_distilled.py rules.json base.ttf out.ttf test.jsonl [more.jsonl ...]
"""

import json
import sys
import time

import uharfbuzz as hb
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable

from distill import ANY, TEMPLATES, index, is_han, load, predict

rules_path, base_path, out_path, *tests = sys.argv[1:]
rules = json.load(open(rules_path))
font = TTFont(base_path)
cmap = dict(font.getBestCmap())
glyf, hmtx, GS = font["glyf"], font["hmtx"], font.getGlyphSet()
EM, RUBY, RUBY_Y, ASCENT = 1000, 0.5, 940, 1400


def kana(reading):
    r = reading.split("/")[0]
    return "" if reading == "~" else r


def make(name, kanji, ruby):
    pen = TTGlyphPen(GS)
    pen.addComponent(cmap[ord(kanji)], (1, 0, 0, 1, 0, 0))
    n = len(ruby)
    if n:
        sx = min(RUBY, EM / (n * EM))
        step = max(sx * EM, EM / n) if n > 1 else sx * EM
        x0 = (EM - (step * (n - 1) + sx * EM)) / 2
        for i, k in enumerate(ruby):
            pen.addComponent(cmap[ord(k)], (sx, 0, 0, RUBY, round(x0 + i * step), RUBY_Y))
    glyf[name] = pen.glyph()
    hmtx[name] = (EM, 0)
    if "vmtx" in font:
        font["vmtx"][name] = (EM, 0)


u = lambda c: f"u{ord(c):04X}"  # noqa: E731
usable = {k for k in rules if ord(k) in cmap}
inv, skipped = {}, 0  # kanji -> readings (index 0 = default)
for k in usable:
    rs = []
    for _, _, _, reading in rules[k]:
        if reading not in rs and all(ord(c) in cmap for c in kana(reading)):
            rs.append(reading)
    inv[k] = rs
uvs = {0xE01E0: []}
names = {}
for k, rs in inv.items():
    uvs[0xE01E0].append((ord(k), cmap[ord(k)]))
    for i, r in enumerate(rs):
        g = f"{u(k)}.def" if i == 0 else f"{u(k)}.r{i}"
        make(g, k, kana(r))
        names[g] = r
        uvs.setdefault(0xE01E1 + i, []).append((ord(k), g))
for t in font["cmap"].tables:
    if t.isUnicode():
        for k in inv:
            if ord(k) in t.cmap:
                t.cmap[ord(k)] = f"{u(k)}.def"
sub14 = CmapSubtable.newSubtable(14)
sub14.platformID, sub14.platEncID, sub14.language, sub14.cmap, sub14.uvsDict = 0, 5, 0, {}, uvs
font["cmap"].tables.append(sub14)

han_in_font = [c for c in map(chr, cmap) if is_han(c)]


def first(c):  # glyph the cmap gives (what a not-yet-processed position holds)
    return f"{u(c)}.def" if c in inv else cmap[ord(c)]


def variants(c):  # every glyph a processed position may hold
    return [first(c)] + [f"{u(c)}.r{i}" for i in range(1, len(inv.get(c, [])))]


# Layout that fits the 16-bit offsets: a per-rule subtable costs 10 bytes in its lookup, so one rule per subtable stops near
# 6,500 rules for the whole font. Rules whose contexts are whole character classes pack into class-based subtables instead.
# "any kanji" contexts overlap those classes, so they live in a later lookup; a rule that keeps the default reading
# swaps in a look-alike glyph (.keep) so that the later lookup leaves it alone.
for k in inv:
    if any(r[3] == inv[k][0] for r in rules[k][1:]):
        make(f"{u(k)}.keep", k, kana(inv[k][0]))
        names[f"{u(k)}.keep"] = inv[k][0]


def variants(c):  # every glyph a position may hold  # noqa: F811
    v = [first(c)] + [f"{u(c)}.r{i}" for i in range(1, len(inv.get(c, [])))]
    return v + ([f"{u(c)}.keep"] if f"{u(c)}.keep" in names else [])


nmax = max(len(rs) for rs in inv.values())
fea = ["languagesystem DFLT dflt;", "languagesystem hani dflt;", "languagesystem kana dflt;"]
fea.append("@HAN_ALL = [" + " ".join(g for c in han_in_font for g in variants(c)) + "];")
for i in range(nmax):
    pairs = [(k, f"{u(k)}.keep" if i == 0 else f"{u(k)}.r{i}") for k in inv if i < len(inv[k])]
    subs = " ".join(f"sub {u(k)}.def by {g};" for k, g in pairs if g in names)
    fea.append(f"lookup R{i} useExtension {{ {subs} }} R{i};")
specific, star = [], []
for k in inv:
    for t, left, right, reading in sorted(rules[k][1:], key=lambda r: -r[0]):
        if reading not in inv[k] or any(c != ANY and ord(c) not in cmap for c in left + right):
            skipped += 1
            continue
        lctx = " ".join("@HAN_ALL" if c == ANY else "[" + " ".join(variants(c)) + "]" for c in left)
        rctx = " ".join("@HAN_ALL" if c == ANY else "[" + " ".join(variants(c)) + "]" for c in right)
        line = f"  sub {lctx} {u(k)}.def' lookup R{inv[k].index(reading)} {rctx};"
        (star if ANY in left + right else specific).append(line)
nrules, nlookups = len(specific) + len(star), 0
fea.append("feature rclt {")
for group in (specific, star):
    for at in range(0, len(group), 1500):
        nlookups += 1
        fea.append(f" lookup READINGS{nlookups} useExtension {{")
        fea.extend(group[at : at + 1500])
        fea.append(f" }} READINGS{nlookups};")
fea.append("} rclt;")
font.tables.pop("GSUB", None)
t0 = time.time()
addOpenTypeFeaturesFromString(font, "\n".join(fea))
font["hhea"].ascent = font["OS/2"].sTypoAscender = font["OS/2"].usWinAscent = ASCENT
for n in font["name"].names:
    if n.nameID in (1, 3, 4, 6):
        n.string = "FuriganaDistilled"
font["name"].names = [n for n in font["name"].names if n.nameID != 16]
font.save(out_path)
f2 = TTFont(out_path)
print(f"font: kanji={len(inv)} reading glyphs={len(names)} total glyphs={len(f2.getGlyphOrder())} rules compiled={nrules} lookups={nlookups} "
      f"(any-kanji rules={len(star)}) skipped={skipped} GSUB bytes={len(f2.reader['GSUB'])} file bytes={len(open(out_path, 'rb').read())} build={time.time() - t0:.1f}s")  # fmt: skip

# --- does the font read like the rule table? shape kanji runs the way a browser hands them over ---
hbfont = hb.Font(hb.Face(hb.Blob.from_file_path(out_path)))
idx = index({k: [r for r in rules[k]] for k in inv})


def shape(s):
    buf = hb.Buffer()
    buf.add_str(s)
    buf.guess_segment_properties()
    hb.shape(hbfont, buf)
    return [hbfont.glyph_to_string(i.codepoint) for i in buf.glyph_infos]


for path in tests:
    same = total = teacher_ok = 0
    t0 = time.time()
    chars = 0
    for text, labels in load(path, 3000):
        i = 0
        while i < len(text):
            j = i
            while j < len(text) and is_han(text[j]) == is_han(text[i]):
                j += 1
            run = text[i:j]
            if is_han(run[0]) and all(ord(c) in cmap for c in run):
                glyphs = shape(run)
                chars += len(run)
                for off, g in enumerate(glyphs):
                    if text[i + off] not in inv:
                        continue
                    total += 1
                    got = names.get(g)
                    same += got == predict(idx, text, i + off, "han")
                    teacher_ok += got == labels[i + off]
            i = j
    print(f"{path.split('/')[-1]}: kanji={total} font==rule table {same / total:.4f} font==teacher {teacher_ok / total:.4f} "
          f"shaping {1e6 * (time.time() - t0) / max(chars, 1):.1f} us/kanji (incl. Python overhead)")  # fmt: skip
json.dump(names, open(out_path + ".names.json", "w"), ensure_ascii=False)

# --- whole line in one buffer (callers that do not split kanji from kana) ---
for path in tests:
    same = total = teacher_ok = 0
    for text, labels in load(path, 3000):
        if not all(ord(c) in cmap for c in text):
            continue
        for i, g in enumerate(shape(text)):
            if labels[i] is None or text[i] not in inv:
                continue
            total += 1
            same += names.get(g) == predict(idx, text, i, "any")
            teacher_ok += names.get(g) == labels[i]
    print(f"{path.split('/')[-1]} whole line: kanji={total} font==rule table {same / total:.4f} font==teacher {teacher_ok / total:.4f}")
