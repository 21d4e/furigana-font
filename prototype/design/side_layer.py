"""side_rules.py's table in a font of build_combined.py: the rules read, then a network's judgement of each side corrects them.

usage: side_layer.py base.ttf table.pkl out-base.ttf      (then ruby_layout.py, as without this step)

Kanji in the table get two more invisible cells after their own, one for each side. A cell starts as "more" (there is text beyond).
  EDGE    a kanji with nothing beside it, or with one character: its cell says so (d0, d1)
  SIDE    right after the cells are made, when every character still has its first glyph. The character beside the kanji picks one of GROUPS
          lookups; in that, the longest context of the kanji that fits writes the kanji's state into the cell. No fit: the kanji's own state.
  ANSWER  after all rules (SPREAD and PAIR too): kanji with this reading + left state + right state -> the kanji with another reading.
          PAIR runs once more behind it.
With a table of side_gtable.py (groups of alike characters) SIDE tries, in this order: two characters, two groups, one character, one group;
the group of the character beside the kanji picks the lookup for the last two.
Lookups run in the order of their numbers, so the first two kinds go in front, and all other numbers move up.
"""

import json
import os
import pickle
import shutil
import sys
import time
from collections import Counter, defaultdict
from types import SimpleNamespace

from fontTools.otlLib import builder as otl
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables as ot

GROUPS = 32
ROOM = 58000  # bytes of rules in one subtable: offsets are 16 bits


def main(src, table_path, out):
    t0 = time.time()
    font, data = TTFont(src), json.load(open(src + ".names.json"))
    d = pickle.load(open(table_path, "rb"))
    table, cand, kana, chars = d["table"], d["cand"], d["kana"], d["chars"]
    LAST = cand.shape[1]
    names, cmap = data["names"], font.getBestCmap()
    gsub, gdef = font["GSUB"].table, font["GDEF"].table
    lookups = gsub.LookupList.Lookup
    glyph = lambda i: cmap.get(ord(chars[i - 2])) if i >= 2 else None  # noqa: E731
    by = defaultdict(lambda: defaultdict(list))  # kanji -> reading -> glyphs, the one to write first
    for g, r in names.items():
        if g[0] == "u" and "." in g:
            by[chr(int(g[1:].split(".")[0], 16))][r].append(g)
    for rs in by.values():
        for gs in rs.values():
            gs.sort(key=lambda g: g.endswith(".keep"))
    table = {k: v for k, v in table.items() if chars[k - 2] in by and glyph(k)}
    kanji = {k: glyph(k) for k in table}

    states = max(max(v[3], v[4]) for v in table.values())
    cells = [{x: f"v{s}.{x}" for x in ["more", "d0", "d1", *range(states)]} for s in "LR"]
    new = [g for c in cells for g in c.values()]
    for g in new:
        font["glyf"][g] = TTGlyphPen(None).glyph()
        font["hmtx"][g] = (0, 0)
        gdef.GlyphClassDef.classDefs[g] = 3
    font.setGlyphOrder(font.getGlyphOrder() + [g for g in new if g not in set(font.getGlyphOrder())])
    rank = font.getReverseGlyphMap(rebuild=True)
    cover = lambda gs: otl.buildCoverage(set(gs), rank)  # noqa: E731
    if getattr(gdef, "MarkGlyphSetsDef", None) is None:
        gdef.MarkGlyphSetsDef = ot.MarkGlyphSetsDef()
        gdef.MarkGlyphSetsDef.MarkSetTableFormat, gdef.MarkGlyphSetsDef.Coverage = 1, []
        gdef.Version = max(gdef.Version, 0x00010002)
    sets, in_set = gdef.MarkGlyphSetsDef.Coverage, []
    for gs in (cells[0].values(), cells[1].values(), new):
        in_set.append(len(sets))
        sets.append(cover(gs))
    gdef.MarkGlyphSetsDef.MarkSetCount = len(sets)

    # ---- make room for EDGE and SIDE of both sides behind EXPAND
    front = 4
    feature = next(r.Feature for r in gsub.FeatureList.FeatureRecord if r.FeatureTag == "rclt")
    assert feature.LookupListIndex[0] == 0
    up = lambda i: i + front if i else 0  # noqa: E731

    def records(x):
        if isinstance(x, list):
            for y in x:
                records(y)
        elif isinstance(x, ot.SubstLookupRecord):
            x.LookupListIndex = up(x.LookupListIndex)
        elif x is not None:
            for name in ("SubstLookupRecord", "SubRuleSet", "SubRule", "SubClassSet", "SubClassRule", "ChainSubRuleSet", "ChainSubRule", "ChainSubClassSet", "ChainSubClassRule"):
                if getattr(x, name, None):
                    records(getattr(x, name))

    for lk in lookups:
        for st in lk.SubTable:
            st = getattr(st, "ExtSubTable", st)
            st.ensureDecompiled() if hasattr(st, "ensureDecompiled") else None
            if type(st).__name__ in ("ContextSubst", "ChainContextSubst"):
                records(st)
    for r in {id(x.Feature): x.Feature for x in gsub.FeatureList.FeatureRecord}.values():
        r.LookupListIndex = [up(i) for i in r.LookupListIndex]
    lookups[1:1] = [None] * front

    def lookup(kind, subtables, flag=0, mark_set=None, at=None):
        lk = ot.Lookup()
        lk.LookupType, lk.LookupFlag, lk.SubTable = 7, flag if mark_set is None else 16, []
        if mark_set is not None:
            lk.MarkFilteringSet = in_set[mark_set]
        for st in subtables:
            x = ot.ExtensionSubst()
            x.Format, x.ExtensionLookupType, x.ExtSubTable = 1, kind, st
            lk.SubTable.append(x)
        lk.SubTableCount = len(lk.SubTable)
        if at is None:
            lookups.append(lk)
            return len(lookups) - 1
        lookups[at] = lk
        return at

    MARKS = 8  # skip every cell

    def single(mapping):
        st = ot.SingleSubst()
        st.mapping = mapping
        return lookup(1, [st])

    def call(index, at=0):  # index: a lookup, or several, one after the other
        out = []
        for i in index if isinstance(index, tuple) else (index,):
            r = ot.SubstLookupRecord()
            r.SequenceIndex, r.LookupListIndex = at, i
            out.append(r)
        return out

    def by_glyph(rules):  # {first glyph: [(backtrack, lookahead, lookup)]} -> subtables
        parts, batch, size = [], {}, 0

        def flush():
            st = ot.ChainContextSubst()
            st.Format, st.Coverage, st.ChainSubRuleSet = 1, cover(batch), []
            for g in sorted(batch, key=rank.get):
                rs = ot.ChainSubRuleSet()
                rs.ChainSubRule = []
                for b, a, index in batch[g]:
                    r = ot.ChainSubRule()
                    r.Backtrack, r.Input, r.LookAhead, r.SubstLookupRecord = list(b), [], list(a), call(index)
                    r.BacktrackGlyphCount, r.InputGlyphCount, r.LookAheadGlyphCount, r.SubstCount = len(b), 1, len(a), len(r.SubstLookupRecord)
                    rs.ChainSubRule.append(r)
                rs.ChainSubRuleCount = len(rs.ChainSubRule)
                st.ChainSubRuleSet.append(rs)
            st.ChainSubRuleSetCount = len(st.ChainSubRuleSet)
            parts.append(st)

        for g in sorted(rules, key=rank.get):
            for rule in rules[g]:  # a kanji with too many goes on in the next subtable
                b, a, index = rule
                need = 10 + 2 * (len(b) + len(a)) + 4 * (len(index) if isinstance(index, tuple) else 1) + 8 * (g not in batch)
                if size + need > ROOM:
                    flush()
                    batch, size = {}, 0
                batch.setdefault(g, []).append(rule)
                size += need
        if batch:
            flush()
        return parts

    def by_class(rules, side, group_of):  # {first glyph: [((group, group), lookup)]} -> subtables; nearest first
        parts, batch, size = [], {}, 0

        def flush():
            used = {h for rs in batch.values() for c, _ in rs for h in c}
            number = {h: n + 1 for n, h in enumerate(sorted(used))}
            st, order = ot.ChainContextSubst(), sorted(batch, key=rank.get)
            st.Format, st.Coverage = 2, cover(batch)
            near = {g: number[h] for g, h in group_of.items() if h in number}
            defs = (near, {g: n + 1 for n, g in enumerate(order)}, {})
            st.BacktrackClassDef, st.InputClassDef, st.LookAheadClassDef = [_classes(x) for x in (defs if side == 0 else defs[::-1])]
            st.ChainSubClassSet = [None]
            for g in order:
                cs = ot.ChainSubClassSet()
                cs.ChainSubClassRule = []
                for c, index in batch[g]:
                    r, c = ot.ChainSubClassRule(), [number[h] for h in c]
                    r.Backtrack, r.Input, r.LookAhead, r.SubstLookupRecord = c if side == 0 else [], [], c if side else [], call(index)
                    r.BacktrackGlyphCount, r.InputGlyphCount, r.LookAheadGlyphCount, r.SubstCount = len(r.Backtrack), 1, len(r.LookAhead), len(r.SubstLookupRecord)
                    cs.ChainSubClassRule.append(r)
                cs.ChainSubClassRuleCount = len(cs.ChainSubClassRule)
                st.ChainSubClassSet.append(cs)
            st.ChainSubClassSetCount = len(st.ChainSubClassSet)
            parts.append(st)

        for g in sorted(rules, key=rank.get):
            for c, index in rules[g]:
                if size + 26 > ROOM // 3:  # the classes of all characters take the rest
                    flush()
                    batch, size = {}, 0
                size += 18 + 8 * (g not in batch)
                batch.setdefault(g, []).append((c, index))
        if batch:
            flush()
        return parts

    def by_cover(back, inp, look, recs):
        st = ot.ChainContextSubst()
        st.Format = 3
        st.BacktrackCoverage, st.InputCoverage, st.LookAheadCoverage = [cover(b) for b in back], [cover(b) for b in inp], [cover(b) for b in look]
        st.SubstLookupRecord = recs
        st.BacktrackGlyphCount, st.InputGlyphCount, st.LookAheadGlyphCount, st.SubstCount = len(back), len(inp), len(look), len(recs)
        return st

    # EXPAND
    todo = set(kanji.values())
    for x in lookups[0].SubTable:
        mp = getattr(x, "ExtSubTable", x).mapping
        for g in mp:
            if g in todo:
                mp[g] = [*mp[g], cells[0]["more"], cells[1]["more"]]
                todo.discard(g)
    assert not todo, len(todo)
    pieces = []  # with the new cells one subtable would be too large
    for x in lookups[0].SubTable:
        whole = sorted(getattr(x, "ExtSubTable", x).mapping.items(), key=lambda m: rank[m[0]])
        for a in range(0, len(whole), 2500):
            st, ext = ot.MultipleSubst(), ot.ExtensionSubst()
            st.mapping = dict(whole[a : a + 2500])
            ext.Format, ext.ExtensionLookupType, ext.ExtSubTable = 1, 2, st
            pieces.append(ext)
    lookups[0].LookupType, lookups[0].SubTable, lookups[0].SubTableCount = 7, pieces, len(pieces)

    every = sorted(set(cmap.values()), key=rank.get)  # what a character is before any rule
    alike = d.get("groups")
    if alike:
        of = {}
        for i in range(2, len(chars) + 2):
            of.setdefault(glyph(i), i)
        groups = [{g: int(at[of.get(g, 1)]) - 1 for g in every} for at in alike]  # group 0 means nothing there: no character has it
    else:
        groups = [{g: n % GROUPS for n, g in enumerate(every)}] * 2
    own = list(kanji.values())
    counts = [0, 0]
    for side in (0, 1):
        cell, puts, says, group = cells[side], {}, {}, groups[side]
        many = max(group.values()) + 1

        def put(mapping):  # a kanji -> its cell changes as told
            key = tuple(sorted((k, v) for k, v in mapping.items()))
            if key not in puts:
                (value,) = set(mapping.values())
                if value not in says:  # one lookup for each value, whatever the cell held
                    says[value] = single({cell[k]: cell[value] for k in ("more", "d0", "d1") if k != value})
                puts[key] = lookup(5, [_two(cover(own), cover(cell[k] for k in mapping), call(says[value], 1))], mark_set=side)
            return puts[key]

        def write(edge, exact, more):  # edge: what the cell says when nothing stands beyond this context
            if edge == "d0":
                return put({"d0": exact}), put({"d1": more, "more": more})
            if edge == "d1" and exact != more:
                return put({"d1": exact}), put({"more": more})
            return put({"d1": more, "more": more})

        ctx = (lambda c, r: (c, [], r)) if side == 0 else (lambda c, r: ([], c, r))
        look = (lambda gs, inp, r: by_cover(gs, inp, [], r)) if side == 0 else (lambda gs, inp, r: by_cover([], inp, gs, r))
        lookup(6, [look([every, every], [own], []), look([every], [own], call(put({"more": "d1"}))), look([], [own], call(put({"more": "d0"})))], MARKS, at=1 + 2 * side)
        rows, roots = [defaultdict(list) for _ in range(many)], defaultdict(list)
        after, two_groups = ([defaultdict(list) for _ in range(many)] for _ in range(2))
        for k, g in kanji.items() if alike else ():
            t = table[k][side]
            roots[write("d0", *t["own"])].append(g)
            for (x, y), v in t["x2"].items():
                if glyph(x) and glyph(y):
                    rows[group[glyph(x)]][g].append(ctx([glyph(x), glyph(y)], write(None, v, v)))
            for c, v in t["g2"].items():
                two_groups[c[0] - 1][g].append((c, write(None, v, v)))
            for x, v in t["x1"].items():
                if glyph(x):
                    after[group[glyph(x)]][g].append(ctx([glyph(x)], write("d1", *v)))
            for h, v in t["g1"].items():  # after the characters
                after[h - 1][g].append(([], [], write("d1", *v)))
            counts[side] += sum(len(t[p]) for p in ("x1", "x2", "g1", "g2"))
        for k, g in kanji.items() if not alike else ():
            for c, exact, more in sorted(table[k][side], key=lambda x: -len(x[0])):
                if not c:
                    roots[write("d0", exact, more)].append(g)
                    continue
                gs = [glyph(i) for i in c]
                if None in gs:
                    continue
                rows[group[gs[0]]][g].append(ctx(gs, write("d1" if len(c) == 1 else None, exact, more)))
                counts[side] += 1
        last = [by_cover([], [gs], [], call(p)) for p, gs in roots.items()]
        alone = lookup(6, last, MARKS)
        of_glyph = {g: h + 1 for g, h in group.items()}
        inner = [lookup(6, [*by_glyph(r), *by_class(two, side, of_glyph), *by_glyph(a), by_cover([], [own], [], call(alone))], MARKS) for r, two, a in zip(rows, two_groups, after)]
        classes = ot.ChainContextSubst()
        classes.Format, classes.Coverage = 2, cover(own)
        near, far = {g: h + 1 for g, h in group.items()}, {}
        defs = [_classes(x) for x in ((near, {g: 1 for g in own}, far) if side == 0 else (far, {g: 1 for g in own}, near))]
        classes.BacktrackClassDef, classes.InputClassDef, classes.LookAheadClassDef = defs
        cs = ot.ChainSubClassSet()
        cs.ChainSubClassRule = []
        often = d["often"][side] if alike else [0] * (many + 1)
        for h in sorted(range(many), key=lambda h: -often[h + 1]):  # they are tried one after the other
            r = ot.ChainSubClassRule()
            b, a = ([h + 1], []) if side == 0 else ([], [h + 1])
            r.Backtrack, r.Input, r.LookAhead, r.SubstLookupRecord = b, [], a, call(inner[h])
            r.BacktrackGlyphCount, r.InputGlyphCount, r.LookAheadGlyphCount, r.SubstCount = len(b), 1, len(a), 1
            cs.ChainSubClassRule.append(r)
        cs.ChainSubClassRuleCount = many
        classes.ChainSubClassSet, classes.ChainSubClassSetCount = [None, cs], 2
        lookup(6, [classes, by_cover([], [own], [], call(alone))], MARKS, at=2 + 2 * side)
        print(f"side {'LR'[side]}: {counts[side]} contexts, {len(puts)} kinds of writing, {len(roots)} kinds of default", flush=True)

    # ANSWER
    targets, lost = defaultdict(dict), 0
    read = lambda k, r: "?" if r == LAST else kana[cand[k][r]]  # noqa: E731
    todo, answers = defaultdict(dict), [defaultdict(list) for _ in range(states)]  # by the left state
    for k in kanji:
        c = chars[k - 2]
        for r, a, b, j in table[k][2]:
            src_glyphs, dst = by[c].get(read(k, r)), by[c].get(read(k, j))
            if not src_glyphs or not dst:
                lost += 1
                continue
            todo[k, r, a][b] = targets[c].setdefault(dst[0], len(targets[c]))
    write = [single({g: t for c, ts in targets.items() for t, n in ts.items() if n == j for gs in by[c].values() for g in gs if g != t}) for j in range(max(map(len, targets.values())))]
    for (k, r, a), row in todo.items():
        most, times = Counter(row.values()).most_common(1)[0]
        others = [(b, write[j]) for b, j in row.items() if j != most] + [(b, ()) for b in range(table[k][4]) if b not in row]
        if len(others) + 1 < len(row):  # "all others: this"
            rules = [([], [cells[0][a], cells[1][b]], w) for b, w in others] + [([], [cells[0][a]], write[most])]
        else:
            rules = [([], [cells[0][a], cells[1][b]], write[j]) for b, j in row.items()]
        for g in by[chars[k - 2]][read(k, r)]:
            answers[a][g] = rules
    st, cs, used = ot.ChainContextSubst(), ot.ChainSubClassSet(), [a for a in range(states) if answers[a]]
    st.Format, whom = 2, {g for x in answers for g in x}
    st.Coverage, st.BacktrackClassDef, st.InputClassDef = cover(whom), _classes({}), _classes({g: 1 for g in whom})
    st.LookAheadClassDef, cs.ChainSubClassRule = _classes({cells[0][a]: n + 1 for n, a in enumerate(used)}), []
    for n, a in enumerate(used):
        r = ot.ChainSubClassRule()
        r.Backtrack, r.Input, r.LookAhead, r.SubstLookupRecord = [], [], [n + 1], call(lookup(6, by_glyph(answers[a]), mark_set=2))
        r.BacktrackGlyphCount, r.InputGlyphCount, r.LookAheadGlyphCount, r.SubstCount = 0, 1, 1, 1
        cs.ChainSubClassRule.append(r)
    cs.ChainSubClassRuleCount = len(used)
    st.ChainSubClassSet, st.ChainSubClassSetCount = [None, cs], 2
    answer = lookup(6, [st], mark_set=2)
    pair = feature.LookupListIndex[-1]
    lookups.append(lookups[pair])
    for r in {id(x.Feature): x.Feature for x in gsub.FeatureList.FeatureRecord if x.FeatureTag == "rclt"}.values():
        r.LookupListIndex = [0, *range(1, 1 + front), *r.LookupListIndex[1:], answer, len(lookups) - 1]
        r.LookupCount = len(r.LookupListIndex)
    gsub.LookupList.LookupCount = len(lookups)
    subtables = sum(len(x.SubTable) for x in lookups)
    assert subtables < 16384, f"{subtables} subtables: HarfBuzz ignores a table with more than 16,384"
    if os.environ.get("SIZES"):  # which table is too large? (saving only says that one is)
        from fontTools.ttLib.tables.otBase import OTTableWriter

        print(len(lookups), "lookups,", subtables, "subtables; bytes of the list of lookups:", sum(8 + 2 * len(x.SubTable) for x in lookups) + 2 * len(lookups))
        for i, lk in enumerate(lookups):
            for n, st in enumerate(lk.SubTable):
                st, w = getattr(st, "ExtSubTable", st), OTTableWriter({"LookupType": SimpleNamespace(setValue=lambda v: None)}, "GSUB")
                try:
                    st.compile(w, font)
                    size = len(w.getAllData())
                except Exception as e:
                    size = repr(e)[:200]
                if not isinstance(size, int) or size > 60000:
                    print("lookup", i, "subtable", n, type(st).__name__, getattr(st, "Format", None), size, flush=True)
        sys.exit()
    print(f"{len(lookups)} lookups, {subtables} subtables; list {sum(10 * len(x.SubTable) + 10 for x in lookups)} bytes (at most 65,535)", flush=True)
    font.cfg["fontTools.ttLib.tables.otBase:USE_HARFBUZZ_REPACKER"] = False  # it gives up on tables this large, and fontTools then tries for ever
    font.save(out)
    shutil.copy(src + ".names.json", out + ".names.json")
    print(f"{len(kanji)} kanji, {len(new)} new glyphs, {sum(len(rs) for x in answers for rs in x.values())} rules of answers ({lost} left out: no such glyph), {len(lookups)} lookups, "
          f"{subtables} subtables; ttf {os.path.getsize(src)} -> {os.path.getsize(out)} bytes; {time.time() - t0:.0f}s")  # fmt: skip


def _two(first, second, recs):
    st = ot.ContextSubst()
    st.Format, st.Coverage, st.SubstLookupRecord, st.GlyphCount, st.SubstCount = 3, [first, second], recs, 2, len(recs)
    return st


def _classes(d):
    c = ot.ClassDef()
    c.classDefs = d
    return c


if __name__ == "__main__":
    main(*sys.argv[1:])
