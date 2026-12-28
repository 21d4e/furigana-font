"""Write the tables of tables.py into a font: GSUB alone then picks, for every kanji, the characters to look at, and reads it by them.

usage: to_font.py order base.ttf tables.pkl out.ttf           glyphs in the order of their token, so that a token is one range
       to_font.py attend bare.ttf tables out.ttf              tables: without .pkl/.json; bare.ttf: of gsub/ml/bare_font.py
       to_font.py check font.ttf tables.pkl texts.jsonl[:n]   does the font say what the tables say?

attend is gsub/rule-ml/correct.py with other lookups in the place of its SIDE:
  ATTEND 1, 2   the group of the kanji picks a list of rules, tried from the highest score down: "a character of token t stands at place p".
                The first that fits is what the head looks at. Next to the kanji the character itself then picks the state (TAKE);
                further away its group does, found in two steps of FAN sets each (TREE)."""

import json
import pickle
import sys
from collections import Counter, defaultdict

import numpy as np
from attention import ML, Attention

G = ML + "/.."
sys.path[:0] = [G + "/rule-ml", G + "/common", G + "/ml", G + "/check", G + "/rule"]
W = 4


def char_ids(chars, cmap):
    """glyph -> number of its character in the network, 1: unknown"""
    number, out = {c: i + 2 for i, c in enumerate(chars)}, {}
    for c, g in cmap.items():
        n = number.get(chr(c), 1)
        if out.get(g, 1) == 1:
            out[g] = n
    return out


def order(base, tables, out):
    from fontTools.ttLib import TTFont
    from fontTools.ttLib.reorderGlyphs import reorderGlyphs

    d, font = pickle.load(open(tables, "rb")), TTFont(base)
    for t in ("GSUB", "GPOS", "GDEF", "vmtx", "vhea", "VORG", "BASE"):
        if t in font and t != "BASE":
            del font[t]
    ids, tokens, far = char_ids(d["chars"], font.getBestCmap()), d["attention"]["tokens"], d["attention"]["far"]
    names = font.getGlyphOrder()
    key = {g: (1, tokens[ids[g]], far[1][ids[g]], i) if g in ids else (2, 0, 0, i) for i, g in enumerate(names)}
    key[names[0]] = (0, 0, 0, 0)
    reorderGlyphs(font, sorted(names, key=key.get))
    font.save(out)


def attend(d, todo, cells, every, glyph_of, table, call, rule, classes, class_set, ot, SKIP, MARK):
    """-> writes lookups 1 and 2. table: glyph -> number of the kanji"""
    a, P = d["attention"], 2 * d["attention"]["see"]
    see, FAR, n = a["see"], a["FAR"], len(d["cand"])
    ids = char_ids(d["chars"], glyph_of)
    ids = {g: ids[g] for g in every}
    by_token = defaultdict(list)
    for g, i in ids.items():
        by_token[a["tokens"][i]].append(g)
    kanji = sorted(table, key=todo.rank.get)
    total = Counter()

    def beside(p, sets, inp, recs):  # sets: glyphs at place p
        side, dist = divmod(p, see)
        ctx = [every] * dist + [sets]
        return todo.by_cover(ctx, [inp], [], recs) if side == 0 else todo.by_cover([], [inp], ctx, recs)

    def per_kanji(what):  # {kanji: records to call} as one subtable
        sorts = {}
        for g, w in what.items():
            sorts.setdefault(w, len(sorts) + 1)
        st = ot.ChainContextSubst()
        st.Format, st.Coverage = 2, todo.cover(what)
        st.BacktrackClassDef, st.InputClassDef, st.LookAheadClassDef = classes({}), classes({g: sorts[w] for g, w in what.items()}), classes({})
        st.ChainSubClassSet = [None] + [class_set([rule(ot.ChainSubClassRule, [], [], call(w))]) for w in sorts]
        st.ChainSubClassSetCount = len(st.ChainSubClassSet)
        return todo.add(6, [st], SKIP)

    def runs_of(rules):
        """rules next to each other in the list that all look at a neighbour of the kanji"""
        out = []
        for r in rules:
            if out and r[0] % see == 0 and out[-1][0][0] % see == 0:
                out[-1].append(r)
            else:
                out.append([r])
        return out

    def run_table(run, gs):
        if len(run) == 1:
            p, who = run[0]
            return [beside(p, who, gs, call(action[p]))]
        defs, rs = [{}, {}], []
        for i, (p, who) in enumerate(run):
            defs[p // see] |= dict.fromkeys(who, i + 1)
            rs.append(rule(ot.ChainSubClassRule, *(([i + 1], []) if p < see else ([], [i + 1])), call(action[p])))
        st = ot.ChainContextSubst()
        st.Format, st.Coverage = 2, todo.cover(gs)
        st.BacktrackClassDef, st.InputClassDef, st.LookAheadClassDef = classes(defs[0]), classes(dict.fromkeys(gs, 1)), classes(defs[1])
        st.ChainSubClassSet, st.ChainSubClassSetCount = [None, class_set(rs)], 2
        return [st]

    only_subtable = lambda i: todo.list[i].SubTable[0].ExtSubTable  # noqa: E731

    for h in (0, 1):
        cell, puts, beyond, sides = cells[h], {}, {}, {g: d["table"][k][h] for g, k in table.items()}
        code_group = d["groups"][h]

        def put(v):
            if v not in puts:
                says, st = todo.single({c: cell[v] for c in cell if c != cell[v]}), ot.ContextSubst()
                st.Format, st.Coverage, st.SubstLookupRecord = 3, [todo.cover(table), todo.cover(cell)], call(says, 1)
                st.GlyphCount, st.SubstCount = 2, 1
                puts[v] = todo.add(5, [st], mark_set=MARK[h])
            return puts[v]

        def write(exact, more):  # exact: the state if nothing stands on the side of this cell
            if exact == more:
                return (put(more),)
            if more not in beyond:
                beyond[more] = todo.add(6, [beside(h * see, every, kanji, call(put(more)))], SKIP)
            return put(exact), beyond[more]

        own = {g: write(*t["own"]) for g, t in sides.items() if t["own"] != (0, 0)}
        own = (per_kanji(own),) if own else ()  # first of all, if it is not 0
        none = {g: (put(v),) for g, t in sides.items() if (v := t["x1"].get(0, t["own"])[0]) != 0}
        none = (per_kanji(none),) if none else ()
        action = []
        for p in range(P):
            side, dist = divmod(p, see)
            sure = side == h  # then something does stand on this side
            if dist == 0:
                first = side * n
                group = {g: int(code_group[first + i]) for g, i in ids.items()}
                one, gen = defaultdict(lambda: defaultdict(list)), defaultdict(dict)
                back = defaultdict(list)
                for g, i in ids.items():
                    back[i].append(g)
                for g, t in sides.items():
                    for x, v in t["g1"].items():
                        if side * 64 <= x < side * 64 + 64:
                            gen[x][g] = write(v[1] if sure else v[0], v[1])
                    for c, v in t["x1"].items():
                        if c and c // n == side and c < 2 * n:
                            for q in back.get(c - first, ()):
                                one[int(code_group[c])][g].append(((([q], []) if side == 0 else ([], [q])) + (write(v[1] if sure else v[0], v[1]),)))
                                total["characters"] += 1
                inner = {x: todo.add(6, [*todo.by_glyph(one[x]), *([only_subtable(per_kanji(gen[x]))] if x in gen else [])], SKIP) for x in {*one, *gen}}
                if not inner:
                    action.append(own)
                    continue
                num = {x: i + 1 for i, x in enumerate(sorted(inner))}
                near, me = {g: num[x] for g, x in group.items() if x in num}, dict.fromkeys(kanji, 1)
                st = ot.ChainContextSubst()
                st.Format, st.Coverage = 2, todo.cover(kanji)
                defs = (near, me, {})
                st.BacktrackClassDef, st.InputClassDef, st.LookAheadClassDef = [classes(x) for x in (defs if side == 0 else defs[::-1])]
                st.ChainSubClassSet = [None, class_set([rule(ot.ChainSubClassRule, *(([i], []) if side == 0 else ([], [i])), call(inner[x])) for x, i in num.items()])]
                st.ChainSubClassSetCount = 2
                action.append((*own, todo.add(6, [st], SKIP)))
            else:
                first = 2 * n + (side * (see - 1) + dist - 1) * FAR
                leaf = {}
                for f in range(FAR):
                    what = {g: write(v[1] if sure else v[0], v[1]) for g, t in sides.items() if (v := t["x1"].get(first + f)) is not None}
                    if what:
                        leaf[f] = per_kanji(what)
                        total["far"] += len(what)
                chars = defaultdict(list)
                for g, i in ids.items():
                    if (f := int(a["far"][p][i])) in leaf:
                        chars[f].append(g)
                fs = sorted(chars, key=lambda f: -sum(1 for _ in chars[f]))
                FAN = max(1, int(len(fs) ** 0.5))
                nodes = []
                for i in range(0, len(fs), FAN):
                    part = fs[i : i + FAN]
                    low = todo.add(6, [beside(p, chars[f], kanji, call(leaf[f])) for f in part], SKIP)
                    nodes.append(beside(p, [g for f in part for g in chars[f]], kanji, call(low)))
                action.append((*own, todo.add(6, nodes, SKIP)) if nodes else own)
        top = defaultdict(list)
        for g, k in table.items():
            top[int(a["groups"][h][k])].append(g)
        by_edge = {}
        for e in (3, 1, 2):  # both sides, only the left, only the right
            lists = {}
            for j, gs in top.items():
                r, rules = a["rank"][h][e][j], []
                for v in range(P * len(by_token)):
                    p, t = np.nonzero(r == v)
                    if not len(p):
                        break
                    assert len(set(p)) == 1
                    who = [g for x in t for g in by_token.get(int(x), ())]
                    if who and rules and rules[-1][0] == p[0]:  # the same place again: one rule
                        rules[-1] = (rules[-1][0], rules[-1][1] + who)
                    elif who:
                        rules.append((int(p[0]), who))
                total["rules"] += len(rules)
                rules = [st for run in runs_of(rules) for st in run_table(run, gs)]
                total["subtables of rules"] += len(rules)
                lists[j] = todo.add(6, rules, SKIP)
            by_edge[e] = per_kanji({g: (lists[j],) for j, gs in top.items() for g in gs})
        ctx = {3: ([every], [every]), 1: ([every], []), 2: ([], [every])}
        first = [todo.by_cover(ctx[e][0], [kanji], ctx[e][1], call(i)) for e, i in by_edge.items()]
        todo.add(6, [*first, todo.by_cover([], [kanji], [], call(none) if none else [])], SKIP, at=1 + h)
    room = sum(12 + 10 * len(lk.SubTable) for lk in todo.list if lk)
    print(f"attention: {dict(total)}, {len(todo.list)} lookups; {room} bytes of the 65,536 within reach of the list, before ANSWER", flush=True)


def build(bare, tables, out):
    import correct

    src = open(correct.__file__, encoding="utf-8").read()
    a, b = src.index("    # ---- SIDE"), src.index("    # ---- ANSWER")
    call_us = """    every = sorted(set(cmap.values()), key=todo.rank.get)
    ATTEND(todo, cells, every, cmap, {g: NUMBER[c] for g, (c, _) in table.items()}, call, rule, classes, class_set, ot, SKIP_MARKS, (LEFT, RIGHT))

"""
    d = pickle.load(open(tables + ".pkl", "rb"))
    space = {"__name__": "correct_attend", "__file__": correct.__file__, "NUMBER": {c: i + 2 for i, c in enumerate(d["chars"])}, "ATTEND": lambda *x: attend(d, *x)}
    exec(compile(src[:a] + call_us + src[b:], correct.__file__, "exec"), space)
    space["main"](bare, tables + ".json", out)


def check(path, tables, spec):
    import tables as TB
    from reader import reader
    from rules import BARE, is_han, load, runs
    from views import chromium_runs

    d = pickle.load(open(tables, "rb"))
    TB.ATT = Attention(d["attention"])
    number, top = {c: i + 2 for i, c in enumerate(d["chars"])}, d["cand"].shape[1]
    says = {k: {(a, b): j for _, a, b, j in v[2]} for k, v in d["table"].items()}
    shape, _, have = reader(path)
    spec, *n = spec.split(":")
    lines = [t for t, _ in load(spec)[: int(n[0]) if n else None] if all(ord(c) in have for c in t)]
    lines = [p for t in lines for p in [t, *(t[a:b] for a, b in chromium_runs(t))]]
    wins, where = [], []
    for i, t in enumerate(lines):
        x = [0] * W + [number.get(c, 1) for c in t] + [0] * W
        for j, c in enumerate(t):
            if x[j + W] in says:
                wins.append(x[j : j + 2 * W + 1]), where.append((i, j))
    st = TB.states(d, np.array(wins)).tolist()
    want = [[BARE if is_han(c) else None for c in t] for t in lines]
    for (i, j), w, (a, b) in zip(where, wins, st):
        row = says[w[W]]
        r = row.get((a, b), row.get((a, -1), top))
        want[i][j] = BARE if r == top else d["kana"][d["cand"][w[W], r]]
    alike, bad = 0, Counter()
    for t, out in zip(lines, want):
        i = 0
        while i < len(out):
            m = int(out[i].split("/")[1]) if out[i] and "/" in out[i] else 1
            if m > 1 and len(t) >= i + m and all(map(is_han, t[i : i + m])):
                out[i + 1 : i + m] = ["~" if r else r for r in out[i + 1 : i + m]]
                i += m
            else:
                out[i] = BARE if m > 1 else out[i]
                i += 1
        for a, b in runs(t):
            if b - a == 2 and any(r in (None, BARE) for r in out[a:b]):
                out[a:b] = [BARE if r and r != "~" else r for r in out[a:b]]
        for c, x, y in zip(t, out, shape(t)):
            if x is not None:
                alike += x == (y or BARE)
                if x != (y or BARE):
                    bad[c, x, y] += 1
    print(f"font and tables alike at {alike} of {alike + sum(bad.values())} kanji; {bad.most_common(8)}")


if __name__ == "__main__":
    {"order": order, "attend": build, "check": check}[sys.argv[1]](*sys.argv[2:])
