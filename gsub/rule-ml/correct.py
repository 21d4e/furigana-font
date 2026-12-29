"""Add the table of corrections to a font of make_font.py.

usage: correct.py plain.ttf corrections.json out.ttf        (then ruby_layout.py, as without this step)

corrections.json (answers.py) says for a kanji: what stands on its left -> a state, what stands on its right -> a state, and
(reading of the rules, left state, right state) -> another reading. A kanji in the table gets two more invisible cells, one for each side.
New lookups, in the order they run:
  SIDE L, R  right after EXPAND, when every character still has its first glyph. The group of the character beside the kanji picks a
             lookup; there the longest context that fits writes the kanji's state into the cell: two characters, two groups, one
             character, one group. No fit: the kanji's own state. Where it matters that nothing stands beyond the context, the state for
             that is written first, and another over it if there is more text. A cell starts as state 0, so state 0 is not written.
  ANSWER     after all rules, SPREAD and PAIR too: the kanji with this reading before these two states -> with another reading
  PAIR       once more, as an answer may have taken the ruby from one of two kanji
In a font without rules (../ml) SPREAD and PAIR only run after ANSWER. In a font with rules SPREAD does not run again: the table hardly
ever gives the reading of a whole word there (once in 900,000 kanji a part of one was left without the rest).
Lookups run in the order of their numbers, so SIDE goes in front, and all other numbers move up.
"""

import json
import os
import shutil
import sys
import time
from collections import Counter, defaultdict

from fontTools.otlLib import builder as otl
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables as ot

ROOM = 58000  # bytes of rules in one subtable: offsets are 16 bits
FRONT = 2  # lookups that go in behind EXPAND
SKIP_MARKS = 8  # lookup flag: do not see any cell


def records(x):
    """every place in a contextual subtable that names a lookup"""
    if isinstance(x, list):
        for y in x:
            yield from records(y)
    elif isinstance(x, ot.SubstLookupRecord):
        yield x
    elif x is not None:
        for name in ("SubstLookupRecord", "SubRuleSet", "SubRule", "SubClassSet", "SubClassRule", "ChainSubRuleSet", "ChainSubRule", "ChainSubClassSet", "ChainSubClassRule"):
            yield from records(getattr(x, name, None) or [])


def call(index, at=0):
    """index: a lookup, or a tuple of several, one after the other; at: the glyph of the input it works on"""
    out = []
    for i in index if isinstance(index, tuple) else (index,):
        r = ot.SubstLookupRecord()
        r.SequenceIndex, r.LookupListIndex = at, i
        out.append(r)
    return out


def rule(kind, back, look, recs):
    r = kind()
    r.Backtrack, r.Input, r.LookAhead, r.SubstLookupRecord = list(back), [], list(look), recs
    r.BacktrackGlyphCount, r.InputGlyphCount, r.LookAheadGlyphCount, r.SubstCount = len(back), 1, len(look), len(recs)
    return r


def class_set(rules):
    s = ot.ChainSubClassSet()
    s.ChainSubClassRule, s.ChainSubClassRuleCount = rules, len(rules)
    return s


def classes(d):
    c = ot.ClassDef()
    c.classDefs = d
    return c


class Lookups:
    """writes lookups into a font; the glyphs must all be there"""

    def __init__(self, font):
        self.rank, self.list = font.getReverseGlyphMap(rebuild=True), font["GSUB"].table.LookupList.Lookup

    def cover(self, gs):
        return otl.buildCoverage(set(gs), self.rank)

    def add(self, kind, subtables, flag=0, mark_set=None, at=None):
        """-> its number. mark_set: the only cells it sees"""
        lk = ot.Lookup()
        lk.LookupType, lk.LookupFlag, lk.SubTable = 7, flag if mark_set is None else 16, []
        if mark_set is not None:
            lk.MarkFilteringSet = mark_set
        for st in subtables:
            x = ot.ExtensionSubst()
            x.Format, x.ExtensionLookupType, x.ExtSubTable = 1, kind, st
            lk.SubTable.append(x)
        lk.SubTableCount = len(lk.SubTable)
        if at is not None:
            self.list[at] = lk
            return at
        self.list.append(lk)
        return len(self.list) - 1

    def single(self, mapping):
        st = ot.SingleSubst()
        st.mapping = mapping
        return self.add(1, [st])

    def by_cover(self, back, inp, look, recs):
        st = ot.ChainContextSubst()
        st.Format, st.SubstLookupRecord = 3, recs
        st.BacktrackCoverage, st.InputCoverage, st.LookAheadCoverage = ([self.cover(b) for b in x] for x in (back, inp, look))
        st.BacktrackGlyphCount, st.InputGlyphCount, st.LookAheadGlyphCount, st.SubstCount = len(back), len(inp), len(look), len(recs)
        return st

    def by_glyph(self, rules):
        """{first glyph: [(back, look, lookup)]} -> subtables"""
        parts, batch, size = [], {}, 0

        def flush():
            st = ot.ChainContextSubst()
            st.Format, st.Coverage, st.ChainSubRuleSet = 1, self.cover(batch), []
            for g in sorted(batch, key=self.rank.get):
                rs = ot.ChainSubRuleSet()
                rs.ChainSubRule = [rule(ot.ChainSubRule, b, a, call(index)) for b, a, index in batch[g]]
                rs.ChainSubRuleCount = len(rs.ChainSubRule)
                st.ChainSubRuleSet.append(rs)
            st.ChainSubRuleSetCount = len(st.ChainSubRuleSet)
            parts.append(st)

        for g in sorted(rules, key=self.rank.get):
            for one in rules[g]:  # a kanji with too many goes on in the next subtable
                b, a, index = one
                need = 10 + 2 * (len(b) + len(a)) + 4 * (len(index) if isinstance(index, tuple) else 1) + 8 * (g not in batch)
                if size + need > ROOM:
                    flush()
                    batch, size = {}, 0
                batch.setdefault(g, []).append(one)
                size += need
        if batch:
            flush()
        return parts

    def by_class(self, rules, side, group_of):
        """{first glyph: [((group, group), lookup)]} -> subtables; nearest group first"""
        parts, batch, size = [], {}, 0

        def flush():
            number = {h: n + 1 for n, h in enumerate(sorted({h for rs in batch.values() for c, _ in rs for h in c}))}
            st, order = ot.ChainContextSubst(), sorted(batch, key=self.rank.get)
            st.Format, st.Coverage = 2, self.cover(batch)
            near = {g: number[h] for g, h in group_of.items() if h in number}
            defs = (near, {g: n + 1 for n, g in enumerate(order)}, {})
            st.BacktrackClassDef, st.InputClassDef, st.LookAheadClassDef = [classes(x) for x in (defs if side == 0 else defs[::-1])]
            beside = lambda c: ([number[h] for h in c], []) if side == 0 else ([], [number[h] for h in c])  # noqa: E731
            st.ChainSubClassSet = [None] + [class_set([rule(ot.ChainSubClassRule, *beside(c), call(index)) for c, index in batch[g]]) for g in order]
            st.ChainSubClassSetCount = len(st.ChainSubClassSet)
            parts.append(st)

        for g in sorted(rules, key=self.rank.get):
            for c, index in rules[g]:
                if size + 26 > ROOM // 3:  # the classes of all characters take the rest
                    flush()
                    batch, size = {}, 0
                size += 18 + 8 * (g not in batch)
                batch.setdefault(g, []).append((c, index))
        if batch:
            flush()
        return parts


def main(src, corrections, out):
    t0 = time.time()
    font = TTFont(src)
    names, d = (json.load(open(p, encoding="utf-8")) for p in (src + ".names.json", corrections))
    cmap = font.getBestCmap()
    gsub, gdef = font["GSUB"].table, font["GDEF"].table
    glyph = lambda c: cmap.get(ord(c))  # noqa: E731
    by = defaultdict(lambda: defaultdict(list))  # kanji -> reading -> glyphs, the one to write first
    for g, r in names["names"].items():
        if g[0] == "u" and "." in g:
            by[chr(int(g[1:].split(".")[0], 16))][r].append(g)
    for rs in by.values():
        for gs in rs.values():
            gs.sort(key=lambda g: g.endswith(".keep"))
    table = {glyph(c): (c, t) for c, t in d["table"].items() if c in by and glyph(c)}

    # ---- cells
    most = max(max(t["states"]) for _, t in table.values())
    cells = [[f"v{s}.{x}" for x in range(most)] for s in "LR"]
    new = cells[0] + cells[1]
    for g in new:
        font["glyf"][g] = TTGlyphPen(None).glyph()
        font["hmtx"][g] = (0, 0)
        gdef.GlyphClassDef.classDefs[g] = 3
    have = set(font.getGlyphOrder())
    font.setGlyphOrder(font.getGlyphOrder() + [g for g in new if g not in have])
    todo = Lookups(font)
    if getattr(gdef, "MarkGlyphSetsDef", None) is None:
        gdef.MarkGlyphSetsDef = ot.MarkGlyphSetsDef()
        gdef.MarkGlyphSetsDef.MarkSetTableFormat, gdef.MarkGlyphSetsDef.Coverage = 1, []
        gdef.Version = max(gdef.Version, 0x00010002)
    sets = gdef.MarkGlyphSetsDef.Coverage
    LEFT, RIGHT, BOTH = range(len(sets), len(sets) + 3)
    sets += [todo.cover(gs) for gs in (*cells, new)]
    gdef.MarkGlyphSetsDef.MarkSetCount = len(sets)

    # ---- make room for SIDE behind EXPAND
    rclt = next(r.Feature for r in gsub.FeatureList.FeatureRecord if r.FeatureTag == "rclt")
    assert rclt.LookupListIndex[0] == 0
    up = lambda i: i + FRONT if i else 0  # noqa: E731
    for lk in todo.list:
        for st in lk.SubTable:
            st = getattr(st, "ExtSubTable", st)
            if hasattr(st, "ensureDecompiled"):
                st.ensureDecompiled()
            if type(st).__name__ in ("ContextSubst", "ChainContextSubst"):
                for r in records(st):
                    r.LookupListIndex = up(r.LookupListIndex)
    for f in {id(r.Feature): r.Feature for r in gsub.FeatureList.FeatureRecord}.values():
        f.LookupListIndex = [up(i) for i in f.LookupListIndex]
    todo.list[1:1] = [None] * FRONT

    # ---- EXPAND
    expand, own, pieces = todo.list[0], set(table), []
    for x in expand.SubTable:
        mapping = getattr(x, "ExtSubTable", x).mapping
        whole = sorted(mapping.items(), key=lambda m: todo.rank[m[0]])
        whole = [(g, [*to, cells[0][0], cells[1][0]] if g in own else to) for g, to in whole]
        own -= set(mapping)
        for a in range(0, len(whole), 2500):  # with the new cells one subtable would be too large
            st, ext = ot.MultipleSubst(), ot.ExtensionSubst()
            st.mapping = dict(whole[a : a + 2500])
            ext.Format, ext.ExtensionLookupType, ext.ExtSubTable = 1, 2, st
            pieces.append(ext)
    assert not own, f"{len(own)} kanji have no cells"
    expand.LookupType, expand.SubTable, expand.SubTableCount = 7, pieces, len(pieces)

    # ---- SIDE
    every = sorted(set(cmap.values()), key=todo.rank.get)  # what a character is before any rule
    for side, name in enumerate(("left", "right")):
        cell, puts, beyond, contexts, group = cells[side], {}, {}, 0, {}
        for c, g in d["groups"][side].items():
            if glyph(c):
                group.setdefault(glyph(c), g)
        group = {g: group.get(g, d["unknown"][side]) for g in every}
        many = max(group.values()) + 1  # group 0 means nothing there: no character has it
        beside = (lambda gs, inp, recs: todo.by_cover(gs, inp, [], recs)) if side == 0 else (lambda gs, inp, recs: todo.by_cover([], inp, gs, recs))

        def put(value):  # the kanji's cell says this, whatever it said
            if value not in puts:  # noqa: B023
                says, st = todo.single({c: cell[value] for c in cell if c != cell[value]}), ot.ContextSubst()  # noqa: B023
                st.Format, st.Coverage, st.SubstLookupRecord = 3, [todo.cover(table), todo.cover(cell)], call(says, 1)  # noqa: B023
                st.GlyphCount, st.SubstCount = 2, 1
                puts[value] = todo.add(5, [st], mark_set=(LEFT, RIGHT)[side])  # noqa: B023
            return puts[value]  # noqa: B023

        def write(exact, more):  # exact: what to say when nothing stands beyond this one character
            if exact == more:
                return put(more) if more else ()
            if more not in beyond:  # noqa: B023
                beyond[more] = todo.add(6, [beside([every, every], [list(table)], call(put(more)))], SKIP_MARKS)  # noqa: B023
            return (put(exact), beyond[more]) if exact else (beyond[more],)  # noqa: B023

        context = (lambda gs, w: (gs, [], w)) if side == 0 else (lambda gs, w: ([], gs, w))
        nothing, no_fit = defaultdict(list), defaultdict(list)  # what to write -> kanji: nothing beside it; something that fits no context
        two, two_groups, one = ([defaultdict(list) for _ in range(many + 1)] for _ in range(3))  # by the group of the nearest character
        for g, (_, t) in table.items():
            t = t[name]
            for at, v in zip((nothing, no_fit), t["own"]):
                at[write(v, v)].append(g)
            for (a, b), v in t["x2"].items():
                if glyph(a) and glyph(b):
                    two[group[glyph(a)]][g].append(context([glyph(a), glyph(b)], write(v, v)))
            for h, v in t["g2"].items():
                h = tuple(map(int, h.split(",")))
                two_groups[h[0]][g].append((h, write(v, v)))
            for a, v in t["x1"].items():
                if glyph(a):
                    one[group[glyph(a)]][g].append(context([glyph(a)], write(*v)))
            for h, v in t["g1"].items():  # after the characters
                one[int(h)][g].append(([], [], write(*v)))
            contexts += sum(len(t[p]) for p in ("x1", "x2", "g1", "g2"))
        alone, other = (todo.add(6, [todo.by_cover([], [gs], [], call(w)) for w, gs in r.items() if w != ()], SKIP_MARKS) for r in (nothing, no_fit))
        kanji = list(table)
        inner = {h: todo.add(6, [*todo.by_glyph(two[h]), *todo.by_class(two_groups[h], side, group), *todo.by_glyph(one[h]), todo.by_cover([], [kanji], [], call(other))], SKIP_MARKS)
                 for h in range(1, many)}  # fmt: skip
        st = ot.ChainContextSubst()
        st.Format, st.Coverage = 2, todo.cover(kanji)
        defs = (group, dict.fromkeys(kanji, 1), {})
        st.BacktrackClassDef, st.InputClassDef, st.LookAheadClassDef = [classes(x) for x in (defs if side == 0 else defs[::-1])]
        order = sorted(inner, key=lambda h: -d["often"][side][h])  # they are tried one after the other
        st.ChainSubClassSet = [None, class_set([rule(ot.ChainSubClassRule, *(([h], []) if side == 0 else ([], [h])), call(inner[h])) for h in order])]
        st.ChainSubClassSetCount = 2
        todo.add(6, [st, todo.by_cover([], [kanji], [], call(alone))], SKIP_MARKS, at=1 + side)
        print(f"{name}: {contexts} contexts, {len(puts)} + {len(beyond)} states written", flush=True)

    # ---- ANSWER
    targets, lost = defaultdict(dict), 0  # kanji -> glyph with a new reading -> its number; lookup n writes the n-th of every kanji
    rows, answers = defaultdict(dict), [defaultdict(list) for _ in range(most)]  # answers: by the left state
    for c, t in table.values():
        for r, a, b, to in t["answers"]:
            if to == r:  # no ruby: only as an exception from a default
                rows[c, r, a][b] = None
                continue
            if not by[c].get(r) or not by[c].get(to):
                lost += 1
                continue
            g = by[c][to][0]
            rows[c, r, a][b] = targets[c].setdefault(g, len(targets[c]))
    write = [todo.single({g: t for c, ts in targets.items() for t, n in ts.items() if n == j for gs in by[c].values() for g in gs if g != t}) for j in range(max(map(len, targets.values())))]
    for (c, r, a), row in rows.items():
        if -1 in row:  # the table names the default itself
            says = [([], [cells[0][a], cells[1][b]], () if j is None else write[j]) for b, j in row.items() if b >= 0] + [([], [cells[0][a]], write[row[-1]])]
            for g in by[c][r]:
                answers[a][g] = says
            continue
        row = {b: j for b, j in row.items() if j is not None}
        if not row:
            continue
        most_often, times = Counter(row.values()).most_common(1)[0]
        rest = [b for b in range(d["table"][c]["states"][1]) if b not in row]
        if len(row) - times + len(rest) + 1 < len(row):  # shorter as "in all other states: this"
            others = [(b, write[j]) for b, j in row.items() if j != most_often] + [(b, ()) for b in rest]
            says = [([], [cells[0][a], cells[1][b]], w) for b, w in others] + [([], [cells[0][a]], write[most_often])]
        else:
            says = [([], [cells[0][a], cells[1][b]], write[j]) for b, j in row.items()]
        for g in by[c][r]:
            answers[a][g] = says
    used, whom = [a for a in range(most) if answers[a]], {g for x in answers for g in x}
    by_state = [todo.add(6, todo.by_glyph(answers[a]), mark_set=BOTH) for a in used]
    parts, order = [], sorted(whom, key=todo.rank.get)
    for some in (order[i : i + 9000] for i in range(0, len(order), 9000)):  # the lists of all glyphs would be too long for one subtable
        st = ot.ChainContextSubst()
        st.Format, st.Coverage, st.BacktrackClassDef, st.InputClassDef = 2, todo.cover(some), classes({}), classes(dict.fromkeys(some, 1))
        st.LookAheadClassDef = classes({cells[0][a]: n + 1 for n, a in enumerate(used)})
        st.ChainSubClassSet = [None, class_set([rule(ot.ChainSubClassRule, [], [n + 1], call(x)) for n, x in enumerate(by_state)])]
        st.ChainSubClassSetCount = 2
        parts.append(st)
    answer = todo.add(6, parts, mark_set=BOTH)
    rules = rclt.LookupListIndex[1:]
    alone = len(rules) == 2  # nothing but SPREAD and PAIR
    todo.list += [todo.list[i] for i in (rules if alone else rules[-1:])]
    rclt.LookupListIndex = [0, *range(1, 1 + FRONT), *([] if alone else rules), *range(answer, len(todo.list))]
    rclt.LookupCount = len(rclt.LookupListIndex)

    gsub.LookupList.LookupCount = len(todo.list)
    subtables = sum(len(x.SubTable) for x in todo.list)
    assert subtables < 16384, f"{subtables} subtables: HarfBuzz ignores a table with more than 16,384"
    font.cfg["fontTools.ttLib.tables.otBase:USE_HARFBUZZ_REPACKER"] = False  # it gives up on tables this large, and fontTools then tries for ever
    font.save(out)
    shutil.copy(src + ".names.json", out + ".names.json")
    print(f"{len(table)} kanji, {len(new)} cells, {sum(len(rs) for x in answers for rs in x.values())} rules of answers ({lost} left out: no such glyph), "
          f"{len(todo.list)} lookups, {subtables} subtables; {os.path.getsize(src)} -> {os.path.getsize(out)} bytes; {time.time() - t0:.0f}s")  # fmt: skip


if __name__ == "__main__":
    main(*sys.argv[1:])
