"""Teaches a copy of gsub/ml/adding (make_font.py, check_font.py) the list of listed.py.  usage: patch_font.py copy-of-gsub
The list is then given to both as LIST=list.json. EDGE=1 of listed.py: a name of two characters counts only where no other kanji touches it."""

import sys

gsub = sys.argv[1]


def change(name, pairs):
    path = f"{gsub}/ml/adding/{name}"
    s = open(path, encoding="utf-8").read()
    for a, b in pairs:
        assert s.count(a) == 1, (s.count(a), a)
        s = s.replace(a, b)
    open(path, "w", encoding="utf-8").write(s)


change("make_font.py", [
    ('wanted = {k: {j for j', '''char = {c: i + 2 for i, c in enumerate(chars)}
listed = {}  # name -> [(place, kanji, slot)]
for t, r in json.load(open(os.environ["LIST"], encoding="utf-8")).items():
    listed[t] = [(i, k := char[c], next(j for j, p in enumerate(cand[k].tolist()) if p >= 0 and kana[p] == x)) for i, (c, x) in enumerate(zip(t, r)) if x is not None]
said = defaultdict(set)
for v in listed.values():
    for _, k, j in v:
        said[k].add(j)
wanted = {k: said[k] | {j for j'''),
    ('''        if j < top and j not in number[k]:
            number[k][j] = max([5, *number[k].values()]) + 1
''', '''        if j < top and j not in number[k]:
            number[k][j] = max([5, *number[k].values()]) + 1
    for j in sorted(said[k]):
        if j not in number[k]:
            number[k][j] = max([5, *number[k].values()]) + 1
'''),
    ('''steps = [todo.add(6, parts, mark_set=every_cell)]
''', '''# ---- LIST: whole names, before the scores are added; a kanji that has its reading is left alone by all that follows
BEFORE, AFTER = set("都道府県市区郡町村字"), set("都道府県市区郡町村〇一二三四五六七八九十大字内駅")
from rules import is_han

long, short, left_out = defaultdict(list), defaultdict(list), 0
for t, v in listed.items():
    gs, recs = [cmap.get(ord(c)) for c in t], []
    for i, k, j in v:
        if None in gs or k not in number or not by[ch(k)].get(kana[cand[k][j]]):
            break
        recs += C.call(reads[number[k][j]], i)
    else:
        (long if len(t) > 2 else short)[gs[0]].append((gs[1:], recs))
        continue
    left_out += 1


def whole_names(rules):
    """{first glyph: [(the others, records)]} -> subtables, the longest name first"""
    parts, batch, size = [], {}, 0

    def flush():
        st = ot.ContextSubst()
        st.Format, st.Coverage, st.SubRuleSet = 1, todo.cover(batch), []
        for g in sorted(batch, key=todo.rank.get):
            rs = ot.SubRuleSet()
            rs.SubRule = []
            for others, recs in batch[g]:
                r = ot.SubRule()
                r.Input, r.SubstLookupRecord, r.GlyphCount, r.SubstCount = others, recs, len(others) + 1, len(recs)
                rs.SubRule.append(r)
            rs.SubRuleCount = len(rs.SubRule)
            st.SubRuleSet.append(rs)
        st.SubRuleSetCount = len(st.SubRuleSet)
        parts.append((5, st))

    for g in sorted(rules, key=todo.rank.get):
        for others, recs in sorted(rules[g], key=lambda x: -len(x[0])):
            need = 6 + 2 * len(others) + 4 * len(recs) + 8 * (g not in batch)
            if size + need > 50000:
                flush()
                batch, size = {}, 0
            batch.setdefault(g, []).append((others, recs))
            size += need
    flush()
    return parts


hans = {g for c, g in cmap.items() if is_han(chr(c))}
stops = [sorted(hans - {cmap.get(ord(c)) for c in x}, key=todo.rank.get) for x in (BEFORE, AFTER)]
stops[1] = sorted({*stops[1], *(cmap[ord(c)] for c in "るりすしせくけきっらめれろむみつぐげぎぶべびうえい")}, key=todo.rank.get)
firsts = sorted(short, key=todo.rank.get)
parts_of = [*whole_names(long), (6, todo.by_cover([stops[0]], [firsts], [], [])), (6, todo.by_cover([], [firsts], [every, stops[1]], [])), *whole_names(short)]
# subtables of one lookup are all of one kind: write the names as chained rules with nothing around them
as_chain = []
for kind, st in parts_of:
    if kind == 5:
        x = ot.ChainContextSubst()
        x.Format, x.Coverage, x.ChainSubRuleSet = 1, st.Coverage, []
        for rs in st.SubRuleSet:
            y = ot.ChainSubRuleSet()
            y.ChainSubRule = []
            for r in rs.SubRule:
                z = C.rule(ot.ChainSubRule, [], [], r.SubstLookupRecord)
                z.Input, z.InputGlyphCount = r.Input, r.GlyphCount
                y.ChainSubRule.append(z)
            y.ChainSubRuleCount = len(y.ChainSubRule)
            x.ChainSubRuleSet.append(y)
        x.ChainSubRuleSetCount = len(x.ChainSubRuleSet)
        st = x
    as_chain.append(st)
steps = [todo.add(6, as_chain, C.SKIP_MARKS)]
print(f"{len(listed) - left_out} names listed, {left_out} left out, {len(as_chain)} subtables", flush=True)
steps.append(todo.add(6, parts, mark_set=every_cell))
'''),
])  # fmt: skip
change("check_font.py", [
    ("out, bad = Counter(), []\n", '''sys.path.insert(0, os.environ["PLACES"])
from listed import find

names = json.load(open(os.environ["LIST"], encoding="utf-8"))
longest = max(map(len, names))
out, bad = Counter(), []
'''),
    ("    for i, c in enumerate(t):\n        if is_han(c) and (w := reckon(t, i)) is not None:\n", '''    told = {i + j: r for i, n in find(names, longest, t) for j, r in enumerate(names[n]) if r is not None}
    out["of names on the list"] += len(told)
    for i, c in enumerate(t):
        if is_han(c) and (w := told.get(i, reckon(t, i))) is not None:
'''),
])  # fmt: skip
