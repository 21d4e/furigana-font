"""Adding in a font by table: "this number, with that one beside it -> their sum". Right answers? How long?
usage: speed.py readings levels [font-to-compare.ttf]

Behind every kanji stand R cells with the scores of its left side and R with those of its right side (here drawn at random, one vector for each
neighbour). One table of sums serves all kanji and all readings:
  1. left cell i, right cell i behind it           -> the sum                              R lookups
  2. best so far, sum i behind it                  -> best so far: which, how much, lead   R - 1 lookups
  3. the kanji, the best behind it                 -> its reading, if the lead is enough   1 lookup
The step that finds the vectors is the one the machine-learning font has already (SIDE in rule-ml/correct.py)."""

import io
import random
import sys
import time

import uharfbuzz as hb
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

R, Q = int(sys.argv[1]), int(sys.argv[2])
LEAD, ENOUGH = 4, 2  # a lead is kept as 0..LEAD-1; from ENOUGH on the reading is shown
rnd = random.Random(1)
han, kana = [chr(0x4E00 + i) for i in range(60)], [chr(0x3042 + i) for i in range(60)]
name = {c: f"c{ord(c):x}" for c in han + kana}
score = [{c: [rnd.randrange(Q) for _ in range(R)] for c in name} for _ in "LR"]
TOP = 2 * (Q - 1)
join = " ".join
cell = [[[f"{s}{i}.{v}" for v in range(Q)] for i in range(R)] for s in "LR"]
total = [[f"s{i}.{v}" for v in range(TOP + 1)] for i in range(R)]
best = {(j, v, d): f"b{j}.{v}.{d}" for j in range(R) for v in range(TOP + 1) for d in range(LEAD)}
read = {(c, j): f"{name[c]}.r{j}" for c in han for j in range(R)}
bestof = lambda i: [g for (j, v, d), g in best.items() if j < i]  # noqa: E731


def fold(j, v, d, i, w):
    """best so far (reading j, sum v, lead d) meets reading i with sum w"""
    return (j, v, min(d, v - w)) if v >= w else (i, w, min(LEAD - 1, w - v))


L0, R0 = ([[f"{s}{i}.0" for i in range(R)] for s in "LR"])
marks = sum(cell[0] + cell[1] + total, []) + list(best.values())
fea = [f"table GDEF {{ GlyphClassDef [{join(list(name.values()) + list(read.values()))}], , [{join(marks)}], ; }} GDEF;", f"@han = [{join(name[c] for c in han)}];"]
fea.append("lookup begin useExtension {" + join(f"sub {name[c]} by {name[c]} {join(L0 + R0)};" for c in han) + "} begin;")
order = []
# in place of SIDE: the neighbour writes its scores (one lookup for a cell; the real font writes one cell with the number of a vector and opens it)
for s in (0, 1):
    for i in range(R):
        for v in range(1, Q):
            fea.append(f"lookup w{s}{i}{v} useExtension {{ sub {cell[s][i][0]} by {cell[s][i][v]}; }} w{s}{i}{v};")
        rules = []
        for v in range(1, Q):
            g = [name[c] for c in name if score[s][c][i] == v]
            if g:
                if s == 0:  # a kanji on the left may have kept its own cell at 0, which then stands in between
                    rules += [f"sub [{join(g)}] {x}@han' {cell[s][i][0]}' lookup w{s}{i}{v};" for x in ("", cell[s][i][0] + " ")]
                else:
                    rules.append(f"sub @han' {cell[s][i][0]}' lookup w{s}{i}{v} [{join(g)}];")
        fea.append(f"lookup p{s}{i} useExtension {{ lookupflag UseMarkFilteringSet [{cell[s][i][0]}]; {join(rules)} }} p{s}{i};")
        order.append(f"p{s}{i}")
mine = list(order)
for w in range(Q):  # add w; the first sum is at once the best so far
    fea.append(f"lookup add{w} useExtension {{" + join(f"sub {cell[0][i][v]} by {total[i][v + w] if i else best[0, v + w, LEAD - 1]};" for i in range(R) for v in range(Q)) + f"}} add{w};")
for i in range(R):
    fea.append(f"lookup sum{i} useExtension {{ lookupflag UseMarkFilteringSet [{join(cell[0][i] + cell[1][i])}]; "
               + join(f"sub [{join(cell[0][i])}]' lookup add{w} {cell[1][i][w]};" for w in range(Q)) + f"}} sum{i};")  # fmt: skip
    order.append(f"sum{i}")
for i in range(1, R):
    for w in range(TOP + 1):
        fea.append(f"lookup meet{i}.{w} useExtension {{" + join(f"sub {g} by {best[fold(j, v, d, i, w)]};" for (j, v, d), g in best.items() if j < i and best[fold(j, v, d, i, w)] != g) + f"}} meet{i}.{w};")
    fea.append(f"lookup max{i} useExtension {{ lookupflag UseMarkFilteringSet [{join(bestof(i) + total[i])}]; "
               + join(f"sub [{join(bestof(i))}]' lookup meet{i}.{w} {total[i][w]};" for w in range(TOP + 1)) + f"}} max{i};")  # fmt: skip
    order.append(f"max{i}")
for j in range(R):
    fea.append(f"lookup say{j} useExtension {{" + join(f"sub {name[c]} by {read[c, j]};" for c in han) + f"}} say{j};")
fea.append(f"lookup write useExtension {{ lookupflag UseMarkFilteringSet [{join(best.values())}]; "
           + join(f"sub @han' lookup say{j} [{join(g for (x, _, d), g in best.items() if x == j and d >= ENOUGH)}];" for j in range(R)) + "} write;")  # fmt: skip
order.append("write")


def build(steps):
    glyphs = [".notdef", *name.values(), *read.values(), *marks]
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(glyphs)
    fb.setupCharacterMap({ord(c): g for c, g in name.items()})
    fb.setupGlyf({g: TTGlyphPen(None).glyph() for g in glyphs})
    fb.setupHorizontalMetrics({g: (500, 0) for g in glyphs})
    fb.setupHorizontalHeader()
    fb.setupOS2()
    fb.setupPost()
    addOpenTypeFeaturesFromString(fb.font, "\n".join([*fea, "feature calt { lookup begin; " + join(f"lookup {x};" for x in steps) + " } calt;"]))
    f = io.BytesIO()
    fb.font.save(f)
    return glyphs, f.getvalue()


def shape(font, t):
    b = hb.Buffer()
    b.add_str(t)
    b.guess_segment_properties()
    hb.shape(font, b, {})
    return b


def clock(font, texts):
    out = []
    for t in texts:
        times = []
        for _ in range(25):
            t0 = time.perf_counter()
            shape(font, t)
            times.append(time.perf_counter() - t0)
        out.append(min(times))
    return 1e6 * sum(out) / len(out)


glyphs, data = build(order)
font = hb.Font(hb.Face(hb.Blob(data)))
right = n = 0
texts = ["".join(rnd.choice(han if rnd.random() < 0.45 else kana) for _ in range(34)) for _ in range(300)]
for t in texts:
    got = [g for g in (glyphs[i.codepoint] for i in shape(font, t).glyph_infos) if g[0] == "c"]
    for i, c in enumerate(t):
        if c in han:
            a, b = (score[s][t[i + (1 if s else -1)]] if 0 <= i + (1 if s else -1) < len(t) else [0] * R for s in (0, 1))
            x = (0, a[0] + b[0], LEAD - 1)
            for j in range(1, R):
                x = fold(*x, j, a[j] + b[j])
            right += got[i] == (read[c, x[0]] if x[2] >= ENOUGH else name[c])
            n += 1
base = hb.Font(hb.Face(hb.Blob(build(mine)[1])))
us, before = clock(font, texts[:20]), clock(base, texts[:20])
print(f"{R} readings, {Q} levels: {right}/{n} answers right; adding, choosing and writing {us - before:.0f} µs for a line of 34 (about {sum(c in han for t in texts[:20] for c in t) / 20:.0f} kanji); "
      f"{len(marks)} cells, {len(data) / 1024:.0f} KB in all")  # fmt: skip
for p in sys.argv[3:]:
    t = ["彼は昨日東京駅で古い友人に会い、一緒に夕食を食べてから家に帰った。"[:34]] * 3
    print(f"  one line of 34 in {p.rsplit('/', 1)[-1]}: {clock(hb.Font(hb.Face(hb.Blob.from_file_path(p))), t):.0f} µs")
