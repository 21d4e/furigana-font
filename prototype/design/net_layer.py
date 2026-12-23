"""runnet.py's tables in a font of build_combined.py: kanji the rules leave without a reading ask the network.

usage: net_layer.py base.ttf tables.npz out.ttf      (then ruby_layout.py, as without this step; tables.npz from runnet_rules.py)

Every kanji gets two more invisible cells after its own: NL and NR, which start as the kanji's class on each side.
  LEFT    left to right: a cell with a kanji's cell before it becomes the next state. Asked for from the cell before (its state picks one table),
          so there is one rule for each state. The first cell of a run stays as it is: the glyph of a class also means "this class came first".
  RIGHT   the same from the right (reverse chaining)
  ANSWER  a kanji without ruby + the state left of it + the state right of it -> the kanji with ruby
It runs after the rules and before the steps that tidy up (SPREAD, PAIR), whose lookups move behind it. Only glyphs the font has are used.
"""

import json
import os
import shutil
import sys
from collections import defaultdict

import numpy as np
from fontTools.otlLib import builder as otl
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables as ot

PIECE = 1500  # rules in one subtable: offsets are 16 bits


def main(src, tables, out):
    font = TTFont(src)
    data = json.load(open(src + ".names.json"))
    names, z = data["names"], dict(np.load(tables))
    cmap, gsub, gdef = font.getBestCmap(), font["GSUB"].table, font["GDEF"].table
    states = z["step"].shape[1]
    classes = z["start"].shape[1]
    ids = {c: n + 2 for n, c in enumerate(z["chars"])}
    is_han = lambda c: "一" <= c <= "鿿" or "㐀" <= c <= "䶿" or c == "々"  # noqa: E731
    from_name = lambda g: chr(int(g[1:].split(".")[0], 16)) if g[0] == "u" and "." in g else None  # noqa: E731
    glyphs, bare = defaultdict(dict), defaultdict(list)  # kanji -> reading -> glyph; kanji -> its glyphs without ruby
    for g, r in names.items():
        k = from_name(g)
        if k and r == "?":
            bare[k].append(g)
        if k and not g.endswith(".keep"):
            glyphs[k].setdefault(r, g)
    han = {g: chr(c) for c, g in cmap.items() if is_han(chr(c))}
    all_han = sorted(set(han) | {g for g in names if from_name(g) and is_han(from_name(g))}, key=font.getGlyphID)

    # cells: c = class, not yet a state; s = state
    cell = [([f"n{side}.c{c}" for c in range(classes)], [f"n{side}.s{s}" for s in range(states)]) for side in "LR"]
    new = [g for pair in cell for gs in pair for g in gs]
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
    sets = gdef.MarkGlyphSetsDef.Coverage
    in_set = []
    for gs in (cell[0][0] + cell[0][1], cell[1][0] + cell[1][1], new):
        in_set.append(len(sets))
        sets.append(cover(gs))
    gdef.MarkGlyphSetsDef.MarkSetCount = len(sets)
    # which glyphs mean state s
    means = [defaultdict(list) for _ in range(2)]
    for k in range(2):
        for s in range(states):
            means[k][s].append(cell[k][1][s])
        for c in range(classes):
            means[k][int(z["start"][k][c])].append(cell[k][0][c])

    lookups = gsub.LookupList.Lookup

    def lookup(kind, subtables, mark_set=None):
        lk = ot.Lookup()
        lk.LookupType, lk.LookupFlag, lk.SubTable = 7, 0 if mark_set is None else 16, []
        if mark_set is not None:
            lk.MarkFilteringSet = in_set[mark_set]
        for st in subtables:
            x = ot.ExtensionSubst()
            x.Format, x.ExtensionLookupType, x.ExtSubTable = 1, kind, st
            lk.SubTable.append(x)
        lk.SubTableCount = len(lk.SubTable)
        lookups.append(lk)
        return len(lookups) - 1

    def single(mapping):
        st = ot.SingleSubst()
        st.mapping = mapping
        return lookup(1, [st])

    def call(at, index):
        r = ot.SubstLookupRecord()
        r.SequenceIndex, r.LookupListIndex = at, index
        return [r]

    def classdef(d):
        c = ot.ClassDef()
        c.classDefs = d
        return c

    def by_class(first, back, inp, look, rules):  # rules: class of the first glyph -> [(backtrack, rest of input, lookahead, records)]
        st = ot.ChainContextSubst()
        st.Format, st.Coverage = 2, cover(first)
        st.BacktrackClassDef, st.InputClassDef, st.LookAheadClassDef = classdef(back), classdef(inp), classdef(look)
        st.ChainSubClassSet = []
        for n in range(max(rules) + 1):
            if n not in rules:
                st.ChainSubClassSet.append(None)
                continue
            cs = ot.ChainSubClassSet()
            cs.ChainSubClassRule = []
            for b, i, a, records in rules[n]:
                r = ot.ChainSubClassRule()
                r.Backtrack, r.Input, r.LookAhead, r.SubstLookupRecord = list(b), list(i), list(a), records
                r.BacktrackGlyphCount, r.InputGlyphCount, r.LookAheadGlyphCount, r.SubstCount = len(b), len(i) + 1, len(a), len(records)
                cs.ChainSubClassRule.append(r)
            cs.ChainSubClassRuleCount = len(cs.ChainSubClassRule)
            st.ChainSubClassSet.append(cs)
        st.ChainSubClassSetCount = len(st.ChainSubClassSet)
        return st

    # EXPAND: every kanji gets its two cells
    done = 0
    for x in lookups[0].SubTable:
        mp = getattr(x, "ExtSubTable", x).mapping
        for g, seq in mp.items():
            if g in han or (g in names and from_name(g) and is_han(from_name(g))):
                n = ids.get(han.get(g) or from_name(g), 1)
                mp[g] = [*seq, cell[0][0][int(z["cls"][0][n])], cell[1][0][int(z["cls"][1][n])]]
                done += 1

    # LEFT
    fresh, inner = cell[0][0], {}
    for s in range(states):
        step = single({fresh[c]: cell[0][1][int(z["step"][0][s, c])] for c in range(classes)})
        st = ot.ContextSubst()
        st.Format, st.Coverage = 3, [cover(means[0][s]), cover(all_han), cover(fresh)]
        st.SubstLookupRecord = call(2, step)
        st.GlyphCount, st.SubstCount = 3, 1
        inner[s] = lookup(5, [st], 0)
    state_of = {g: s for s, gs in means[0].items() for g in gs}
    look = {g: 1 for g in all_han} | {g: 2 for g in fresh}
    left = lookup(6, [by_class(state_of, {}, {g: s + 1 for g, s in state_of.items()}, look, {s + 1: [([], [], [1, 2], call(0, inner[s]))] for s in range(states)})], 0)
    # RIGHT
    parts = []
    for s in range(states):
        st = ot.ReverseChainSingleSubst()
        st.Format, st.Coverage = 1, cover(cell[1][0])
        st.BacktrackCoverage, st.LookAheadCoverage = [], [cover(all_han), cover(means[1][s])]
        st.BacktrackGlyphCount, st.LookAheadGlyphCount = 0, 2
        order = sorted(cell[1][0], key=rank.get)
        st.Substitute = [cell[1][1][int(z["step"][1][s, cell[1][0].index(g)])] for g in order]
        st.GlyphCount = len(order)
        parts.append(st)
    right = lookup(8, parts, 1)

    # ANSWER
    none, answers, lost = states, defaultdict(list), 0
    targets = defaultdict(dict)  # kanji -> glyph with ruby -> number of the lookup that writes it
    pairs = z["pairs"]
    for k, l, r in zip(*np.nonzero(z["answer"] >= 0)):
        p = str(pairs[z["answer"][k, l, r]])
        c, reading = p[0], p[1:]
        if c not in bare or reading not in glyphs[c]:
            lost += 1
            continue
        j = targets[c].setdefault(glyphs[c][reading], len(targets[c]))
        answers[(l == none) + 2 * (r == none), c].append((int(l), int(r), j))
    write = [single({b: g for c, t in targets.items() for g, n in t.items() if n == j for b in bare[c]}) for j in range(max(map(len, targets.values())))]
    L, R = cell[0][0] + cell[0][1], cell[1][0] + cell[1][1]
    back = {g: 1 for g in R} | {g: 2 + s for s, gs in means[0].items() for g in gs}
    look = {g: 1 for g in all_han} | {g: 2 for g in L} | {g: 3 + s for s, gs in means[1].items() for g in gs}
    parts, count = [], 0
    for side in (0, 2, 1):  # a kanji on both sides, only before, only after
        batch, size = [], 0
        todo = sorted(c for s, c in answers if s == side)
        for n, c in enumerate(todo):
            batch.append(c)
            size += len(answers[side, c])
            if size > PIECE or n == len(todo) - 1 or size + len(answers[side, todo[n + 1]]) > PIECE:
                first = {b: m + 3 for m, c in enumerate(batch) for b in bare[c]}
                rules = {m + 3: [([1, 2 + l] if side != 1 else [], [1, 2], [1, 2, 3 + r] if side != 2 else [], call(0, write[j])) for l, r, j in answers[side, c]] for m, c in enumerate(batch)}
                parts.append(by_class(first, back, first | {g: 1 for g in L} | {g: 2 for g in R}, look, rules))
                count += size
                batch, size = [], 0
        if side == 0:  # between two kanji and no answer: stop here
            st = ot.ChainContextSubst()
            st.Format = 3
            st.BacktrackCoverage, st.LookAheadCoverage = [cover(R), cover(L)], [cover(all_han)]
            st.InputCoverage = [cover(g for gs in bare.values() for g in gs), cover(L), cover(R)]
            st.SubstLookupRecord = []
            st.BacktrackGlyphCount, st.InputGlyphCount, st.LookAheadGlyphCount, st.SubstCount = 2, 3, 1, 0
            parts.append(st)
    answer = lookup(6, parts, 2)
    for rec in gsub.FeatureList.FeatureRecord:
        if rec.FeatureTag == "rclt":
            f = rec.Feature
            *keep, a, b = f.LookupListIndex  # SPREAD and PAIR
            break
    behind = []
    for i in (a, b):
        behind.append(len(lookups))
        lookups.append(lookups[i])
    for rec in gsub.FeatureList.FeatureRecord:
        if rec.FeatureTag == "rclt":
            rec.Feature.LookupListIndex = [*keep, left, right, answer, *behind]
            rec.Feature.LookupCount = len(rec.Feature.LookupListIndex)
    gsub.LookupList.LookupCount = len(lookups)
    font.save(out)
    shutil.copy(src + ".names.json", out + ".names.json")
    print(f"{done} characters with two more cells ({len(new)} glyphs); {count} answers for {len(targets)} kanji in {len(parts)} subtables, {lost} left out (no glyph); ttf {os.path.getsize(src)} -> {os.path.getsize(out)} bytes")


if __name__ == "__main__":
    main(*sys.argv[1:])
