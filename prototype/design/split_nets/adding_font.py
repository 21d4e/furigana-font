"""The counting network worked out by the font itself, one substitution per addition: right answers? how long?
usage: adding_font.py K readings [font-to-compare.ttf]

After "How a font can run code" (https://arman.wtf/writing/a-font-can-run-code): a hidden glyph is a number, adding is a substitution.
Behind every kanji stand K hidden glyphs h (a number each) and one per reading, r. They are marks, and every lookup filters all marks but the
two kinds it works on, so the rules stay short however many numbers a line holds.
  1. for each neighbour (2 on each side) and each h: add the neighbour's weight       -> 4 K lookups
  2. numbers below 0 become 0                                                          -> 1 lookup
  3. for each reading and each h: add weight x h                                       -> K x readings lookups
Weights are random whole numbers, -3 to 3; characters fall into 7 classes for each h (real weights need more classes, so this is the best case)."""

import io
import random
import sys
import time

import uharfbuzz as hb
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

K, R = int(sys.argv[1]), int(sys.argv[2])
rnd = random.Random(1)
han, kana = [chr(0x4E00 + i) for i in range(60)], [chr(0x3042 + i) for i in range(60)]
name = {c: f"c{ord(c):x}" for c in han + kana}
near = [[{c: rnd.randint(-3, 3) for c in name} for _ in range(K)] for _ in range(4)]  # place (far left, left, right, far right), h, character
weigh = [[{c: rnd.randint(-3, 3) for c in han} for _ in range(K)] for _ in range(R)]
H, TOP = 12, 80  # h: -12..12; a reading's sum: -80..80
h = [[f"h{k}.{v + H}" for v in range(-H, H + 1)] for k in range(K)]
r = [[f"r{j}.{v + TOP}" for v in range(-TOP, TOP + 1)] for j in range(R)]
clip = lambda x, top: max(-top, min(top, x))  # noqa: E731
join = " ".join
fea = [f"table GDEF {{ GlyphClassDef [{join(name.values())}], , [{join(sum(h, []) + sum(r, []))}], ; }} GDEF;", f"@han = [{join(name[c] for c in han)}];", f"@any = [{join(name.values())}];"]
fea += [f"@h{k} = [{join(x)}];" for k, x in enumerate(h)] + [f"@r{j} = [{join(x)}];" for j, x in enumerate(r)]
begin = join([x[H] for x in h] + [x[TOP] for x in r])
fea.append("lookup begin useExtension {" + join(f"sub {name[c]} by {name[c]} {begin};" for c in han) + "} begin;")
for w in range(-3, 4):
    if w:
        fea.append(f"lookup h_add{w + 3} useExtension {{" + join(f"sub {x[v + H]} by {x[clip(v + w, H) + H]};" for x in h for v in range(-H, H + 1)) + f"}} h_add{w + 3};")
products = sorted({w * v for w in range(-3, 4) for v in range(1, H + 1)} - {0})
for p in products:
    fea.append(f"lookup r_add{p + 99} useExtension {{" + join(f"sub {x[v + TOP]} by {x[clip(v + p, TOP) + TOP]};" for x in r for v in range(-TOP, TOP + 1)) + f"}} r_add{p + 99};")
order = []
of = lambda table, w: "[" + join(name[c] for c in table if table[c] == w) + "]"  # noqa: E731
is_han = f"[{join(name[c] for c in han)}]"
only_kana = f"[{join(name[c] for c in kana)}]"
for k in range(K):  # 1. the h of a kanji in between is stepped over by rules of its own
    for place in range(4):
        rules = []
        t = near[place][k]
        for w in range(-3, 4):
            if not w:
                continue
            for x in ("han", "kana"):
                c = "[" + join(name[c] for c in t if t[c] == w and (c in han) == (x == "han")) + "]"
                if c == "[]":
                    continue
                own = f"@h{k} " if x == "han" else ""
                mids = [(f"[{join(name[c] for c in han)}] @h{k}"), only_kana]
                if place == 1:
                    rules.append(f"sub {c} {own}@han @h{k}' lookup h_add{w + 3};")
                if place == 2:
                    rules.append(f"sub @han @h{k}' lookup h_add{w + 3} {c};")
                if place == 0:
                    rules += [f"sub {c} {own}{m} @han @h{k}' lookup h_add{w + 3};" for m in mids]
                if place == 3:
                    rules += [f"sub @han @h{k}' lookup h_add{w + 3} {m} {c};" for m in mids]
        fea.append(f"lookup n{k}_{place} useExtension {{ lookupflag UseMarkFilteringSet @h{k}; {join(rules)} }} n{k}_{place};")
        order.append(f"n{k}_{place}")
fea.append("lookup cut useExtension {" + join(f"sub {x[v + H]} by {x[H]};" for x in h for v in range(-H, 0)) + "} cut;")
order.append("cut")
for j in range(R):
    for k in range(K):
        rules = [f"sub {of(weigh[j][k], w)} {h[k][v + H]} @r{j}' lookup r_add{w * v + 99};" for w in range(-3, 4) if w and of(weigh[j][k], w) != "[]" for v in range(1, H + 1)]
        fea.append(f"lookup o{j}_{k} useExtension {{ lookupflag UseMarkFilteringSet [@h{k} @r{j}]; {join(rules)} }} o{j}_{k};")
        order.append(f"o{j}_{k}")
fea.append("feature calt { lookup begin; " + join(f"lookup {x};" for x in order) + " } calt;")
glyphs = [".notdef", *name.values(), *sum(h, []), *sum(r, [])]
fb = FontBuilder(1000, isTTF=True)
fb.setupGlyphOrder(glyphs)
fb.setupCharacterMap({ord(c): g for c, g in name.items()})
fb.setupGlyf({g: TTGlyphPen(None).glyph() for g in glyphs})
fb.setupHorizontalMetrics({g: (500, 0) for g in glyphs})
fb.setupHorizontalHeader()
fb.setupOS2()
fb.setupPost()
addOpenTypeFeaturesFromString(fb.font, "\n".join(fea))
f = io.BytesIO()
fb.font.save(f)


def shape(font, t):
    b = hb.Buffer()
    b.add_str(t)
    b.guess_segment_properties()
    hb.shape(font, b, {})
    return b


def clock(font, texts):
    best = []
    for t in texts:
        times = []
        for _ in range(15):
            t0 = time.perf_counter()
            shape(font, t)
            times.append(time.perf_counter() - t0)
        best.append(min(times))
    return 1e6 * sum(best) / len(best)


font = hb.Font(hb.Face(hb.Blob(f.getvalue())))
for n in (34, 17, 8, 4, 2):  # HarfBuzz gives up on a text when the glyphs or the steps grow past a limit set by its length
    try:
        shape(font, "".join(han[i % 60] if i % 2 else kana[i % 60] for i in range(n)))
        print(f"K={K}, {R} readings: a line of {n} can be laid out")
        break
    except MemoryError:
        print(f"K={K}, {R} readings: HarfBuzz gives up on a line of {n}", flush=True)
else:
    sys.exit()
right = total = 0
texts = ["".join(rnd.choice(han if rnd.random() < 0.45 else kana) for _ in range(34)) for _ in range(40)]
for t in texts:
    got = [glyphs[i.codepoint] for i in shape(font, t).glyph_infos]
    got = [int(g.split(".")[1]) - TOP for g in got if g.startswith("r")]
    for i, c in enumerate(t):
        if c in han:
            x = []
            for k in range(K):
                v = 0
                for place, at in ((0, i - 2), (1, i - 1), (2, i + 1), (3, i + 2)):
                    if 0 <= at < len(t):
                        v = clip(v + near[place][k][t[at]], H)
                x.append(max(0, v))
            for j in range(R):
                s = 0
                for k in range(K):
                    s = clip(s + weigh[j][k][c] * x[k], TOP)
                right += s == got.pop(0)
                total += 1
us = clock(font, texts[:12])
print(f"K={K}, {R} readings: {right}/{total} sums right; {len(order)} lookups, {len(f.getvalue()) / 1024:.0f} KB (120 characters only), {us:.0f} µs for a line of 34 with {sum(c in han for t in texts for c in t) / 40:.0f} kanji", flush=True)
for p in sys.argv[3:]:
    print(f"  the same measure on {p.rsplit('/', 1)[-1]}: {clock(hb.Font(hb.Face(hb.Blob.from_file_path(p))), ['彼は昨日東京駅で古い友人に会い、一緒に夕食を食べてから家に帰った。'] * 3):.0f} µs")
