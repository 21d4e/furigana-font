"""A font that adds: left scores + right scores by lookup table, the best reading wins, and common pairs of contexts are written out as exceptions.

usage: make_font.py list readings.pkl names.json out.json      the readings each kanji needs, for ../common/bare_font.py
       make_font.py font readings.pkl names.json bare.ttf out.ttf
readings.pkl: made by exceptions.py, from scores for six readings of each kanji; names.json: made by whole_names.py

Behind a kanji stand six cells, L0 L1 L2 R0 R1 R2. A cell holds two scores: L1 those of the readings 2 and 3 as the left side sees them.
  EXPAND  the kanji -> the kanji and its cells, with the scores of the contexts it stands in most often
  SIDE    left, right: the longest context that fits writes its scores into the cells (as in rule-ml/correct.py, which writes a state)
  NAMES   a name of the list -> its readings; a kanji that has one is left alone by all that follows, up to SPREAD
  EXCEPT  a kanji before six cells that are an exception -> its reading, or no ruby (then L0 becomes STOP)
  ADD     L0 before R0: four numbers -> the better of two readings, its sum, its lead; the same for 1 and 2. One table for all kanji
  MEET    cell 1 before cell 2 -> the better of the two; cell 0 before cell 1 the same
  WRITE   a kanji without ruby before a best with enough lead -> that reading; the kanji of ALWAYS (../../common/rules.py) before any best
  SPREAD, PAIR  as in the rules font
"""

import json
import os
import pickle
import shutil
import sys
import time
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE + p for p in ("/../common", "/../../rule-ml", "/../../common")]
import answers as A
import finish as F
from rules import BARE, is_han
from whole_names import AFTER, BEFORE, OKURIGANA

t0 = time.time()
what, readings, listed, *rest = sys.argv[1:]
f = pickle.load(open(readings, "rb"))
d = f["contexts"]
cand, kana, chars, top = d["cand"], d["kana"], d["chars"], d["cand"].shape[1]
ch = lambda i: chars[i - 2]  # noqa: E731
slots, code, Q = f["slots"], [f["code0"].astype(int), f["code1"].astype(int)], int(max(f["code0"].max(), f["code1"].max())) + 1
LEADS = int(f["lead"]) + 1  # a lead is counted up to what is enough
assert slots.shape[1] == 6
says = defaultdict(list)  # kanji -> exceptions: left vector, right vector, slot
for x, j in zip(f["but"].tolist(), f["say"].tolist()):
    says[x >> 36].append((x >> 18 & (1 << 18) - 1, x & (1 << 18) - 1, j))
listed = json.load(open(listed, encoding="utf-8"))
said = defaultdict(set)  # character -> readings the names need
for t, v in listed.items():
    for c, x in zip(t, v):
        if x is not None:
            said[c].add(x)
wanted = {k: {j for j in slots[k].tolist() if j < top} | {j for *_, j in says[k] if j < top} for k in d["table"]}
if what == "list":
    need = {ch(k): [kana[cand[k][j]] for j in sorted(js)] for k, js in wanted.items() if js}
    for c in sorted(said):
        need.setdefault(c, []).extend(sorted(said[c] - set(need.get(c, ()))))
    table = {c: {"answers": [[BARE, 0, 0, x] for x in v]} for c, v in need.items()}
    json.dump({"table": table}, open(rest[0], "w", encoding="utf-8"), ensure_ascii=False)
    print(f"{len(table)} kanji, {sum(len(v['answers']) for v in table.values())} readings")
    sys.exit()

import correct as C
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables as ot

src, out = rest
font, names = TTFont(src), json.load(open(src + ".names.json", encoding="utf-8"))
cmap, gsub_table, gdef = font.getBestCmap(), font["GSUB"].table, font["GDEF"].table
glyph = lambda i: cmap.get(ord(ch(i)))  # noqa: E731
by = defaultdict(lambda: defaultdict(list))
for g, r in names["names"].items():
    if g[0] == "u" and "." in g:
        by[chr(int(g[1:].split(".")[0], 16))][r].append(g)
for rs in by.values():
    for gs in rs.values():
        gs.sort(key=lambda g: g.endswith(".keep"))

# ---- the two sides of each kanji: context -> number of a vector; the most frequent one stands in the cells from the start
table, start = {}, {}
for k, v in d["table"].items():
    if not wanted[k] or not glyph(k) or ch(k) not in by:
        continue
    sides = [A.renumber(v[s], lambda x, s=s: int(f[f"of{s}"][f[f"first{s}"][k] + x])) for s in (0, 1)]
    table[k] = F.shorter(sides, d["groups"])
    start[k] = [f["start"][s].get(k, sides[s]["own"][1]) for s in (0, 1)]

# ---- cells
best = {(i, v, x): f"b{i}.{v}.{x}" for i in range(6) for v in range(2 * Q - 1) for x in range(LEADS)}
cells = [[f"{s}{i}.{v}" for v in range(Q * Q)] for s in "LR" for i in range(3)]
STOP = "L0.stop"
new = [*sum(cells, []), STOP, *best.values()]
for g in new:
    font["glyf"][g] = TTGlyphPen(None).glyph()
    font["hmtx"][g] = (0, 0)
    gdef.GlyphClassDef.classDefs[g] = 3
font.setGlyphOrder([g for g in font.getGlyphOrder() if g not in set(new)] + new)
todo = C.Lookups(font)


def by_class(*args):
    """by_class reckons with rules that write one cell, these write up to six: smaller subtables"""
    room, C.ROOM = C.ROOM, 27000
    try:
        return todo.by_class(*args)
    finally:
        C.ROOM = room


if getattr(gdef, "MarkGlyphSetsDef", None) is None:
    gdef.MarkGlyphSetsDef = ot.MarkGlyphSetsDef()
    gdef.MarkGlyphSetsDef.MarkSetTableFormat, gdef.MarkGlyphSetsDef.Coverage = 1, []
    gdef.Version = max(gdef.Version, 0x00010002)
sets = gdef.MarkGlyphSetsDef.Coverage


def mark_set(gs):
    sets.append(todo.cover(gs))
    gdef.MarkGlyphSetsDef.MarkSetCount = len(sets)
    return len(sets) - 1


one = [mark_set(x) for x in cells]
every_cell = mark_set(sum(cells, []))
pairs = lambda s, v: [int(a * Q + b) for a, b in code[s][v].reshape(3, 2)]  # noqa: E731  the three cells of a vector
FRONT = 2
rclt = next(r.Feature for r in gsub_table.FeatureList.FeatureRecord if r.FeatureTag == "rclt")
up = lambda i: i + FRONT if i else 0  # noqa: E731
for lk in todo.list:
    for st in lk.SubTable:
        st = getattr(st, "ExtSubTable", st)
        if hasattr(st, "ensureDecompiled"):
            st.ensureDecompiled()
        if type(st).__name__ in ("ContextSubst", "ChainContextSubst"):
            for r in C.records(st):
                r.LookupListIndex = up(r.LookupListIndex)
rules = [up(i) for i in rclt.LookupListIndex]
assert len(rules) == 3  # EXPAND, SPREAD, PAIR
todo.list[1:1] = [None] * FRONT

# ---- EXPAND
own, whole = {glyph(k): k for k in table}, {}
for x in todo.list[0].SubTable:
    whole |= getattr(x, "ExtSubTable", x).mapping
assert set(own) <= set(whole)
for g, k in own.items():
    whole[g] = [*whole[g], *(cells[3 * s + i][x] for s in (0, 1) for i, x in enumerate(pairs(s, start[k][s])))]
order, pieces = sorted(whole, key=todo.rank.get), []
for a in range(0, len(order), 2000):
    st, ext = ot.MultipleSubst(), ot.ExtensionSubst()
    st.mapping = {g: whole[g] for g in order[a : a + 2000]}
    ext.Format, ext.ExtensionLookupType, ext.ExtSubTable = 1, 2, st
    pieces.append(ext)
todo.list[0].LookupType, todo.list[0].SubTable, todo.list[0].SubTableCount = 7, pieces, len(pieces)

# ---- SIDE
every, puts, turn, beyond = sorted(set(cmap.values()), key=todo.rank.get), {}, {}, {}
kanji, total = sorted(own, key=todo.rank.get), 0


def put(cell, value):
    """the cell of the kanji says this, whatever it said"""
    if (cell, value) not in puts:
        if value not in turn:  # one for all six cells: the headers of all lookups together must fit into 64 KB
            turn[value] = todo.single({x: c[value] for c in cells for x in c if x != c[value]} if value >= 0 else dict.fromkeys(cells[0], STOP))
        says_it, st = turn[value], ot.ContextSubst()
        st.Format, st.Coverage, st.SubstLookupRecord = 3, [todo.cover(kanji if value >= 0 else every_kanji), todo.cover(cells[cell])], C.call(says_it, 1)
        st.GlyphCount, st.SubstCount = 2, 1
        puts[cell, value] = todo.add(5, [st], mark_set=one[cell])
    return puts[cell, value]


every_kanji = sorted({g for k in table for gs in by[ch(k)].values() for g in gs} | set(kanji), key=todo.rank.get)
for side in (0, 1):
    group = {}
    for i, g in enumerate(d["groups"][side].tolist()):
        if i > 1 and glyph(i):
            group.setdefault(glyph(i), g)
    group = {g: group.get(g, int(d["groups"][side][1])) for g in every}
    many = max(group.values()) + 1
    beside = (lambda gs, inp, recs: todo.by_cover(gs, inp, [], recs)) if side == 0 else (lambda gs, inp, recs: todo.by_cover([], inp, gs, recs))

    def write(k, exact, more):
        """exact: the vector if nothing stands beyond the context, more: if there is more text"""
        do = ()
        for i, (e, m, now) in enumerate(zip(pairs(side, exact), pairs(side, more), pairs(side, start[k][side]))):  # noqa: B023
            cell = 3 * side + i  # noqa: B023
            if e != now:
                do += (put(cell, e),)
            if e != m:
                if (cell, m) not in beyond:
                    beyond[cell, m] = todo.add(6, [beside([every, every], [kanji], C.call(put(cell, m)))], C.SKIP_MARKS)  # noqa: B023
                do += (beyond[cell, m],)
        return do

    context = (lambda gs, w: (gs, [], w)) if side == 0 else (lambda gs, w: ([], gs, w))
    nothing, no_fit = defaultdict(list), defaultdict(list)
    two, two_groups, single = ([defaultdict(list) for _ in range(many + 1)] for _ in range(3))
    for g, k in own.items():
        t = table[k][side]
        for at, v in zip((nothing, no_fit), t["own"]):
            at[write(k, v, v)].append(g)
        for (a, b), v in t["x2"].items():
            if glyph(a) and glyph(b):
                two[group[glyph(a)]][g].append(context([glyph(a), glyph(b)], write(k, v, v)))
        for h, v in t["g2"].items():
            two_groups[int(h[0])][g].append((tuple(map(int, h)), write(k, v, v)))
        for a, v in t["x1"].items():
            if glyph(a):
                single[group[glyph(a)]][g].append(context([glyph(a)], write(k, *v)))
        for h, v in t["g1"].items():
            single[int(h)][g].append(([], [], write(k, *v)))
        total += sum(len(t[p]) for p in ("x1", "x2", "g1", "g2"))
    alone, other = (todo.add(6, todo.by_glyph({g: [([], [], w)] for w, gs in r.items() if w != () for g in gs}), C.SKIP_MARKS) for r in (nothing, no_fit))
    members = defaultdict(list)  # named in the last subtable only so that no two are the same: a shared one can be too far away for its offset
    for g, h in group.items():
        members[h].append(g)
    inner = {h: todo.add(6, [*todo.by_glyph(two[h]), *by_class(two_groups[h], side, group), *todo.by_glyph(single[h]), beside([members[h]], [kanji], C.call(other))], C.SKIP_MARKS)
             for h in range(1, many) if members[h]}  # fmt: skip
    st = ot.ChainContextSubst()
    st.Format, st.Coverage = 2, todo.cover(kanji)
    defs = (group, dict.fromkeys(kanji, 1), {})
    st.BacktrackClassDef, st.InputClassDef, st.LookAheadClassDef = [C.classes(x) for x in (defs if side == 0 else defs[::-1])]
    order = sorted(inner, key=lambda h: -d["often"][side][h] if h < len(d["often"][side]) else 0)
    st.ChainSubClassSet = [None, C.class_set([C.rule(ot.ChainSubClassRule, *(([h], []) if side == 0 else ([], [h])), C.call(inner[h])) for h in order])]
    st.ChainSubClassSetCount = 2
    todo.add(6, [st, todo.by_cover([], [kanji], [], C.call(alone))], C.SKIP_MARKS, at=1 + side)
print(f"{time.time() - t0:.0f}s: {len(table)} kanji, {total} contexts, {len(puts)} + {len(beyond)} values written", flush=True)

# ---- the readings of each kanji: lookup n writes the n-th; the first six are the slots, more only for exceptions and names
number, lost = {}, 0  # character -> reading -> lookup
for k in table:
    x = number[ch(k)] = {kana[cand[k][j]]: n for n, j in enumerate(slots[k].tolist()) if j < top}
    for *_, j in says[k]:
        if j < top and kana[cand[k][j]] not in x:
            x[kana[cand[k][j]]] = max([5, *x.values()]) + 1
for c in sorted(said):
    if ord(c) in cmap and c in by:
        x = number.setdefault(c, {})
        for y in sorted(said[c] - set(x)):
            x[y] = max([5, *x.values()]) + 1
bare = {c: sorted({cmap[ord(c)], *by[c][BARE]}) for c in number}
reads = []
for n in range(1 + max(n for x in number.values() for n in x.values())):
    m = {}
    for c, x in number.items():
        for y, i in x.items():
            if i == n and by[c].get(y):
                m |= dict.fromkeys(bare[c], by[c][y][0])
    reads.append(todo.single(m) if m else None)


def writes(c, y):
    """the lookup that gives the character this reading"""
    return reads[number[c][y]] if c in number and y in number[c] and by[c].get(y) else None


# ---- EXCEPT: by the first cell, so that no list of a kanji gets long
split = defaultdict(lambda: defaultdict(list))
exceptions = 0
for k in table:
    for a, b, j in says[k]:
        L, R = pairs(0, a), pairs(1, b)
        w = put(0, -1) if j == top else writes(ch(k), kana[cand[k][j]])
        if w is None:
            lost += 1
            continue
        exceptions += 1
        for g in bare[ch(k)]:
            split[L[0]][g].append(([], [cells[i][x] for i, x in enumerate(L + R)], w))
inner = {x: todo.add(6, todo.by_glyph(r), mark_set=every_cell) for x, r in split.items()}
whom, parts, used = sorted({g for r in split.values() for g in r}, key=todo.rank.get), [], sorted(inner)
for i in range(0, len(whom), 9000):
    st = ot.ChainContextSubst()
    st.Format, st.Coverage, st.BacktrackClassDef, st.InputClassDef = (
        2,
        todo.cover(whom[i : i + 9000]),
        C.classes({}),
        C.classes(dict.fromkeys(whom[i : i + 9000], 1)),
    )
    st.LookAheadClassDef = C.classes({cells[0][x]: n + 1 for n, x in enumerate(used)})
    st.ChainSubClassSet = [None, C.class_set([C.rule(ot.ChainSubClassRule, [], [n + 1], C.call(inner[x])) for n, x in enumerate(used)])]
    st.ChainSubClassSetCount = 2
    parts.append(st)

# ---- NAMES: chained rules with nothing around them, as those that keep short names apart from other kanji need the text around
long, short, left_out = defaultdict(list), defaultdict(list), 0
for t, v in listed.items():
    gs, do = [cmap.get(ord(c)) for c in t], [(i, writes(c, x)) for i, (c, x) in enumerate(zip(t, v)) if x is not None]
    if None in gs or None in [x for _, x in do]:
        left_out += 1
        continue
    (long if len(t) > 2 else short)[gs[0]].append((gs[1:], [y for i, x in do for y in C.call(x, i)]))


def by_name(rules):
    """{first glyph: [(the others, records)]} -> subtables, the longest name first"""
    parts, batch, size = [], {}, 0

    def flush():
        st = ot.ChainContextSubst()
        st.Format, st.Coverage, st.ChainSubRuleSet = 1, todo.cover(batch), []
        for g in sorted(batch, key=todo.rank.get):
            rs = ot.ChainSubRuleSet()
            rs.ChainSubRule = []
            for others, do in batch[g]:
                x = C.rule(ot.ChainSubRule, [], [], do)
                x.Input, x.InputGlyphCount = others, len(others) + 1
                rs.ChainSubRule.append(x)
            rs.ChainSubRuleCount = len(rs.ChainSubRule)
            st.ChainSubRuleSet.append(rs)
        st.ChainSubRuleSetCount = len(st.ChainSubRuleSet)
        parts.append(st)

    for g in sorted(rules, key=todo.rank.get):
        for others, do in sorted(rules[g], key=lambda x: -len(x[0])):
            need = 10 + 2 * len(others) + 4 * len(do) + 8 * (g not in batch)
            if size + need > 60000:
                flush()
                batch, size = {}, 0
            batch.setdefault(g, []).append((others, do))
            size += need
    if batch:
        flush()
    return parts


hans = {g for c, g in cmap.items() if is_han(chr(c))}
behind = {cmap[ord(c)] for c in OKURIGANA if ord(c) in cmap}
stops = [sorted(x, key=todo.rank.get) for x in (hans - {cmap.get(ord(c)) for c in BEFORE}, hans - {cmap.get(ord(c)) for c in AFTER} | behind)]
firsts = sorted(short, key=todo.rank.get)
apart = [todo.by_cover([stops[0]], [firsts], [], []), todo.by_cover([], [firsts], [every, stops[1]], [])] if firsts else []
listing = [*by_name(long), *apart, *by_name(short)]
steps = [todo.add(6, listing, C.SKIP_MARKS)] if listing else []
print(f"{len(listed) - left_out} names, {left_out} left out, {len(listing)} subtables", flush=True)
steps.append(todo.add(6, parts, mark_set=every_cell))


def by_next(first, then, do, marks):
    """a glyph of first before a glyph of class n -> lookup n; then: glyph -> class"""
    st = ot.ChainContextSubst()
    st.Format, st.Coverage, st.BacktrackClassDef, st.InputClassDef = 2, todo.cover(first), C.classes({}), C.classes(dict.fromkeys(first, 1))
    st.LookAheadClassDef = C.classes(then)
    st.ChainSubClassSet = [None, C.class_set([C.rule(ot.ChainSubClassRule, [], [n], C.call(x)) for n, x in do.items()])]
    st.ChainSubClassSetCount = 2
    return todo.add(6, [st], mark_set=marks)


# ---- ADD
def better(a, b, i):
    """the sums of the readings 2 i and 2 i + 1 -> which, its sum, its lead"""
    return best[(2 * i, a, min(a - b, LEADS - 1)) if a >= b else (2 * i + 1, b, min(b - a, LEADS - 1))]


adds = {y + 1: todo.single({cells[i][x]: better(x // Q + y // Q, x % Q + y % Q, i) for i in range(3) for x in range(Q * Q)}) for y in range(Q * Q)}
for i in range(3):
    steps.append(by_next(cells[i], {g: y + 1 for y, g in enumerate(cells[3 + i])}, adds, mark_set(cells[i] + cells[3 + i])))
# ---- MEET
for i in (1, 0):  # from the right: the best of cells 1 and 2 comes to stand in cell 1, that of all in cell 0
    far, near = [x for x in best if x[0] // 2 > i], [x for x in best if x[0] // 2 == i]
    do = {}
    for n, (j, w, e) in enumerate(far):
        m = {(a, v, x): (a, v, min(x, v - w)) if v >= w else (j, w, min(e, w - v)) for a, v, x in near}
        do[n + 1] = todo.single({best[a]: best[b] for a, b in m.items() if a != b})
    steps.append(by_next([best[x] for x in near], {best[x]: n + 1 for n, x in enumerate(far)}, do, mark_set([best[x] for x in near + far])))
# ---- WRITE
some, stand = {n + 1: reads[n] for n in range(6) if reads[n] is not None}, mark_set([*best.values(), STOP])
always = {ch(k) for k in f.get("always", []) if k in table}
for who, enough in ((set(bare), LEADS - 1), (always, 0)):
    if who:
        gs = sorted({g for c in who for g in bare[c]})
        steps.append(by_next(gs, {g: i + 1 for (i, _, x), g in best.items() if x >= enough}, some, stand))

last = [todo.list[i] for i in rules[1:]]
for n, i in enumerate(rules[1:]):  # lookups run in the order of their numbers: these two move to the end, and something small stays in their place
    m = ot.SingleSubst()
    m.mapping = {cells[0][n]: cells[0][n + 2]}
    todo.add(1, [m], at=i)
todo.list += last
rclt.LookupListIndex = [0, 1, 2, *steps, len(todo.list) - 2, len(todo.list) - 1]
assert rclt.LookupListIndex == sorted(rclt.LookupListIndex)
rclt.LookupCount = len(rclt.LookupListIndex)
print(f"{len(puts)} + {len(beyond)} values, {len(todo.list)} lookups, {sum(len(x.SubTable) for x in todo.list)} subtables", flush=True)
gsub_table.LookupList.LookupCount = len(todo.list)
subtables = sum(len(x.SubTable) for x in todo.list)
assert subtables < 16384, subtables
font.cfg["fontTools.ttLib.tables.otBase:USE_HARFBUZZ_REPACKER"] = False
font.save(out)
shutil.copy(src + ".names.json", out + ".names.json")
print(
    f"{time.time() - t0:.0f}s: {exceptions} exceptions ({lost} left out), {len(new)} cells, {len(font.getGlyphOrder())} glyphs, {len(todo.list)} lookups, {subtables} subtables, {os.path.getsize(out)} bytes"
)
