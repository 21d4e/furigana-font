"""Throwaway: one font with the distilled word rules and the number machine on the same tape.

Order inside rclt: EXPAND (cells after every character) -> BACK -> FWD -> OUT (digits, and counters after a number)
-> word rules, which skip the cells (IgnoreMarks) and leave alone what the machine already decided.

usage: build_combined.py base.ttf out.ttf min_gain test.jsonl train.jsonl [more_train.jsonl ...] [--stations stations.json]
"""

import itertools
import json
import os
import unicodedata
import sys
import time
from collections import Counter, defaultdict

import uharfbuzz as hb
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/feasibility/distill")
from distill import ANY, index, is_han, learn, load, predict
import segmenter as sg
import word_track as wt
from kana import canon
if os.environ.get("NUMBER_TABLE"):  # the machine whose counters were learned (number_machine.py); otherwise the four hand-written ones
    from number_machine import B_ALL, B_DIGIT, COUNTERS, DIGITS, F_COUNTER, F_DIGIT, back, back0, cls, fsym, fwd, group, nm, read_counter, read_digit, run
else:
    from tape_vm import B_ALL, B_DIGIT, COUNTERS, DIGITS, F_COUNTER, F_DIGIT, back, back0, cls, fsym, fwd, group, nm, read_counter, read_digit, run

# fontTools picks whichever table format compiles smaller, and one table per rule (format 3) can be smaller than one class-based
# table (format 2). But the font has room for only about 6,000 tables, so prefer few tables over few bytes.
from fontTools.otlLib.builder import ChainContextualBuilder  # noqa: E402

_size = ChainContextualBuilder.getCompiledSize_
ChainContextualBuilder.getCompiledSize_ = lambda self, subtables: _size(self, subtables) + (10**9 if len(subtables) > 8 else 0)

# feaLib merges two consecutive rules with the same context and lookups into one rule with a wider input class. That class
# then overlaps the single-glyph inputs of other rules, and the whole lookup falls back to one table per rule. Keep rules apart.
from fontTools.feaLib.builder import Builder  # noqa: E402
from fontTools.otlLib.builder import ChainContextualRule  # noqa: E402

Builder._add_contextual_rule = staticmethod(lambda chain, prefix, glyphs, suffix, lookups: chain.rules.append(ChainContextualRule(prefix, glyphs, suffix, lookups)))

args = sys.argv[1:]
probe = "--probe" in args  # give every reading glyph its own advance, so a page can tell readings from widths
args = [x for x in args if x != "--probe"]
stations = args.pop(args.index("--stations") + 1) if "--stations" in args else None
args = [a for a in args if a != "--stations"]
base_path, out_path, min_gain, test_path, *train_paths = args
t0 = time.time()
guard = tuple(map(float, os.environ["GUARD"].split(","))) if os.environ.get("GUARD") else None  # support,purity (word_track.py)
SEGMENT = bool(os.environ.get("SEGMENT"))  # cut the text into words on the tape (segmenter.py) and let rules see the cuts
if SEGMENT:
    wdata = wt.load(train_paths[0], 130000) + [s for p in train_paths[1:] for s in wt.load(p)]
    train = [(t, lab) for t, lab, _ in wdata]
    if os.environ.get("BOTH_VIEWS"):  # learn from each sentence as a whole line and as the runs Chromium hands over (chromium_view.py)
        from chromium_view import views

        train = views(wdata, True)
    in_font = set(map(chr, TTFont(base_path).getBestCmap()))
    words = Counter(t[a:b] for t, _, st in wdata if st for a, b in zip(sorted(st), sorted(st)[1:] + [len(t)]))
    cost, unknown = sg.costs(words, in_font)
    ORDER = [("raw", *t) for t in wt.TEMPLATES[:3]] + [("cut", *t) for t in wt.SEG] + [("raw", *t) for t in wt.TEMPLATES[3:]]
    wmodel, _ = wt.learn(train, {id(t): sg.segment(t, cost, unknown) for t, _ in train}, ORDER, int(min_gain), guard)
    rules = {k: [(-1, "", "", d)] + [(t, left, right, r) for (t, (left, right)), r in table.items()] for k, (d, table) in wmodel.items()}
else:
    train = load(train_paths[0], 130000) + [s for p in train_paths[1:] for s in load(p)]
    rules = learn(train, "any", int(min_gain), guard)
print(f"learned {sum(len(v) - 1 for v in rules.values())} rules for {len(rules)} kanji from {len(train)} sentences in {time.time() - t0:.0f}s")

font = TTFont(base_path)
cmap = dict(font.getBestCmap())
glyf, hmtx, GS = font["glyf"], font["hmtx"], font.getGlyphSet()
base_glyphs = list(font.getGlyphOrder())
EM, RUBY, RUBY_Y, ASCENT = 1000, 0.5, 940, 1400
u = lambda c: f"u{ord(c):04X}"  # noqa: E731
kana = lambda reading: "" if reading == "~" else reading.split("/")[0]  # noqa: E731


def add(name, glyph, adv):
    glyf[name] = glyph
    hmtx[name] = (adv, 0)
    if "vmtx" in font:
        font["vmtx"][name] = (EM, 0)


def make(name, ch, ruby, widen=False):
    """Base glyph with ruby above. Kanji keep their width and squeeze the kana; digits grow to fit them."""
    g, n = cmap[ord(ch)], len(ruby)
    w = hmtx[g][0]
    k = 0.34 if widen else min(RUBY, w / (max(n, 1) * EM))
    adv = max(w, round(n * EM * k) + 40) if widen else w
    pen = TTGlyphPen(GS)
    pen.addComponent(g, (1, 0, 0, 1, (adv - w) // 2, 0))
    step = max(k * EM, adv / n) if n > 1 and not widen else k * EM
    x0 = (adv - (step * (n - 1) + k * EM)) / 2
    for i, c in enumerate(ruby):
        pen.addComponent(cmap[ord(c)], (k, 0, 0, RUBY if not widen else k, round(x0 + i * step), RUBY_Y))
    add(name, pen.glyph(), adv)


# ---- reading glyphs
inv = {}  # kanji -> readings, index 0 = default
for k in rules:
    if ord(k) in cmap:
        inv[k] = []
        for *_, reading in rules[k]:
            if reading not in inv[k] and all(ord(c) in cmap for c in kana(reading)):
                inv[k].append(reading)
for c in COUNTERS:  # everything the machine can say
    for r in sorted({read_counter(c, f) for f in F_COUNTER} - {""}):
        if r not in inv[c]:
            inv[c].append(r)
names = {}
for k, rs in inv.items():
    for i, r in enumerate(rs):
        g = f"{u(k)}.def" if i == 0 else f"{u(k)}.r{i}"
        make(g, k, kana(r))
        names[g] = r
    if k in COUNTERS or any(r[3] == rs[0] for r in rules[k][1:]):
        make(f"{u(k)}.keep", k, kana(rs[0]))  # same look as the default, but later rules leave it alone
        names[f"{u(k)}.keep"] = rs[0]
for t in font["cmap"].tables:
    if t.isUnicode():
        for k in inv:
            if ord(k) in t.cmap:
                t.cmap[ord(k)] = f"{u(k)}.def"
first = lambda c: f"{u(c)}.def" if c in inv else cmap[ord(c)]  # noqa: E731
cells = [nm("B", s) for s in B_ALL] + [nm("F", s) for s in F_DIGIT + F_COUNTER] + sorted({fsym(c) for c in DIGITS + COUNTERS + "x"})
num = lambda v: str(v).replace("-", "m")  # noqa: E731
x_all = x_end = []
if SEGMENT:
    # three cells per character, in this order: X3, X2 (cost of the 3- and 2-character word ending here), X1 (cost of the character alone).
    # The left-to-right pass turns them into: X3 = cost of the best cut ending with that 3-character word, X2 = the cheaper of
    # that and the same for the 2-character word, X1 = (d: best cut up to the previous character minus best cut up to here, k: length of the last word).
    lv = [sorted({c for w, c in cost.items() if len(w) == k}) for k in (1, 2, 3)]
    lv[0] = sorted(set(lv[0]) | {unknown})
    D = sorted({st[0] for st in sg.closure(list(itertools.product(lv[0], [None] + lv[1], [None] + lv[2]))) if st[0] < sg.INF})
    Bv = sorted({d + e + c for d in D for e in D for c in lv[2]})
    Av = sorted({d + c for d in D for c in lv[1]} | set(Bv))
    D1 = sorted(set(D) | {-v for v in Av} | {-c for c in lv[0]})
    x3 = ["tX3.n"] + [f"tX3.w{c}" for c in lv[2]] + [f"tX3.b{num(v)}" for v in Bv]
    x2 = ["tX2.n"] + [f"tX2.w{c}" for c in lv[1]] + [f"tX2.a{num(v)}.k{k}" for v in Av for k in (2, 3)]
    x1 = [f"tX1.w{c}" for c in lv[0]] + [f"tX1.d{num(d)}.k{k}" for d in D1 for k in (1, 2, 3)]
    x_end = [f"tX.{a}{r}" for a in "EIZ" for r in (0, 1, 2)] + ["tX.k1", "tX.k2", "tX.k3"]  # E = a word ends here, Z = the text ends here, I = inside
    x_all = x3 + x2 + x1 + x_end
    cells += x_all
for c in cells:
    add(c, TTGlyphPen(None).glyph(), 0)
digit_ruby = {}  # glyph -> ruby
digit_variants = defaultdict(list)


def variants(c):  # every glyph a position may hold
    if c in digit_variants:
        return [cmap[ord(c)]] + digit_variants[c]
    v = [first(c)] + [f"{u(c)}.r{i}" for i in range(1, len(inv.get(c, [])))]
    return v + ([f"{u(c)}.keep"] if f"{u(c)}.keep" in names else [])


# ---- the number machine (same passes as tape_vm.py)
fea = ["languagesystem DFLT dflt; languagesystem hani dflt; languagesystem kana dflt; languagesystem latn dflt;"]
fea.append("lookup EXPAND useExtension {")
for cp in sorted(cmap):
    x = f" tX3.n tX2.n tX1.w{cost.get(chr(cp), unknown)}" if SEGMENT else ""
    fea.append(f"  sub {first(chr(cp))} by {first(chr(cp))} {fsym(chr(cp))} {nm('B', back0(chr(cp)))}{x};")
fea.append("} EXPAND;")
back_rules = []
for ch, start in (("0", back0("0")), ("1", back0("1"))):
    for target, nxts in group((n, back(ch, n)) for n in B_ALL).items():
        if target != start:
            back_rules.append(f"  rsub {nm('B', start)}' {cls(nm('B', n) for n in nxts)} by {nm('B', target)};")
b_class = group((b, "OV" if b == "OV" else b[0]) for b in B_DIGIT + ["OV"])
to, fwd_rules, fwd_defaults = set(), [], []
ball = cls(nm("B", b) for b in B_ALL)
# One subtable per input cell, and previous states grouped by what they lead to for that cell: each subtable then
# compiles to one class-based table (a rule of its own per state set would be a table of its own, and the font has room for about 6,000)
by_sym = {}
for ch in DIGITS + COUNTERS:
    by_sym.setdefault(fsym(ch), ch)
for sym, ch in by_sym.items():
    cases = [(cls(nm("B", b) for b in bs), bs[0]) for bs in b_class.values()] if ch in DIGITS else [("", None)]
    for prevs in group((p, tuple(fwd(p, ch, rep) for _, rep in cases)) for p in F_DIGIT).values():
        for look, rep in cases:
            target = fwd(prevs[0], ch, rep)
            if ch not in DIGITS or target != fwd(None, ch, rep):
                fwd_rules.append(f"  sub {cls(nm('F', p) for p in prevs)} {ball} {sym}' lookup TO_{nm('F', target)} {look};")
                to.add(target)
    if ch in DIGITS:
        for look, rep in cases:
            fwd_rules.append(f"  sub {sym}' lookup TO_{nm('F', fwd(None, ch, rep))} {look};")
            to.add(fwd(None, ch, rep))
    fwd_rules.append("  subtable;")
fwd_rules.pop()
syms = cls(fsym(c) for c in DIGITS + COUNTERS)
for t in sorted(to, key=str):
    fea.append(f"lookup TO_{nm('F', t)} useExtension {{ sub {syms} by {nm('F', t)}; }} TO_{nm('F', t)};")
out_rules, rd = [], []


def single(src, dst):
    rd.append(f"lookup RD_{len(rd)} useExtension {{ sub {src} by {dst}; }} RD_{len(rd)};")
    return f"RD_{len(rd) - 1}"


for ch in DIGITS:
    table = defaultdict(lambda: defaultdict(set))
    for f, b in itertools.product(F_DIGIT, B_DIGIT + ["OV"]):
        if b == "OV" or b[2] == (ch == "0"):
            r = read_digit(ch, f, b)
            if r:
                table[r][f].add(nm("B", b))
    for ruby, by_f in sorted(table.items()):
        g = f"{cmap[ord(ch)]}.r{len(digit_ruby)}"
        make(g, ch, ruby, widen=True)
        digit_ruby[g] = ruby
        digit_variants[ch].append(g)
        lk = single(cmap[ord(ch)], g)
        for bset, fs in group((f, frozenset(bs)) for f, bs in by_f.items()).items():
            out_rules.append(f"  sub {cmap[ord(ch)]}' lookup {lk} {cls(nm('F', f) for f in fs)} {cls(bset)};")
for ch in COUNTERS:
    for ruby, fs in sorted(group((f, read_counter(ch, f)) for f in F_COUNTER).items()):
        i = inv[ch].index(ruby)
        lk = single(f"{u(ch)}.def", f"{u(ch)}.keep" if i == 0 else f"{u(ch)}.r{i}")
        out_rules.append(f"  sub {u(ch)}.def' lookup {lk} {cls(nm('F', f) for f in fs)};")
fea += rd
if probe:
    for k, rs in inv.items():
        for i in range(1, len(rs)):
            hmtx[f"{u(k)}.r{i}"] = (EM + i, 0)
        if f"{u(k)}.keep" in names:
            hmtx[f"{u(k)}.keep"] = (EM + 500, 0)
    for n, g in enumerate(digit_ruby):
        hmtx[g] = (-(-hmtx[g][0] // 100) * 100 + n, 0)
    assert not {hmtx[g][0] for g in digit_ruby} & {hmtx[cmap[ord(d)]][0] for d in DIGITS}

# ---- word rules (layout as in feasibility/distill/build_distilled.py), skipping the cells
han_in_font = [c for c in map(chr, cmap) if is_han(c)]
fea.append("@HAN_ALL = [" + " ".join(g for c in han_in_font for g in variants(c)) + "];")
for i in range(max(len(rs) for rs in inv.values())):
    pairs = [(k, f"{u(k)}.keep" if i == 0 else f"{u(k)}.r{i}") for k in inv if i < len(inv[k])]
    subs = " ".join(f"sub {u(k)}.def by {g};" for k, g in pairs if g in names)
    fea.append(f"lookup R{i} useExtension {{ {subs} }} R{i};")
specific, star, cut_rules, skipped = [], [], [], 0
star_groups = defaultdict(list)
emitted = defaultdict(dict)  # what the font holds, for the model in the checks
for k in inv:
    for t, left, right, reading in sorted(rules[k][1:], key=lambda r: -r[0]):
        if reading not in inv[k] or any(c not in (ANY, wt.CUT) and ord(c) not in cmap for c in left + right):
            skipped += 1
            continue
        ctx = lambda s: " ".join("@HAN_ALL" if c == ANY else "@X_CUT" if c == wt.CUT else "[" + " ".join(variants(c)) + "]" for c in s)  # noqa: E731
        line = f"  sub {ctx(left)} {u(k)}.def' lookup R{inv[k].index(reading)} {ctx(right)};"
        if ANY in left + right:  # one rule for all kanji that take their reading of the same number in this context
            star_groups[t, left, right, inv[k].index(reading)].append(f"{u(k)}.def")
        else:
            (cut_rules if wt.CUT in left + right else specific).append(line)
        emitted[k][t, (left, right)] = reading

n_star = sum(map(len, star_groups.values()))
for (t, left, right, i), ks in sorted(star_groups.items(), key=lambda kv: -kv[0][0]):
    star.append(f"  sub {' '.join(['@HAN_ALL'] * len(left))} {cls(ks)}' lookup R{i} {' '.join(['@HAN_ALL'] * len(right))};")
fea.append(f"@TAPE_B = {cls(nm('B', s) for s in B_ALL)};")
fea.append(f"@TAPE_FB = {cls([nm('B', s) for s in B_ALL] + [nm('F', s) for s in F_DIGIT + F_COUNTER] + sorted({fsym(c) for c in DIGITS + COUNTERS + 'x'}))};")
seg_lookups, seg_stats = [], {}
if SEGMENT:
    d1 = lambda d: "[" + " ".join(f"tX1.d{num(d)}.k{k}" for k in (1, 2, 3)) + "]"  # noqa: E731
    fea.append(f"@X_ALL = {cls(x_all)};\n@X3 = {cls(x3)};\n@X2 = {cls(x2)};\n@X_END = {cls(x_end)};\n@X_CUT = [tX.E0 tX.E1 tX.E2];")
    g1 = lambda c: cmap[ord(c)] if c not in inv else f"{u(c)}.def"  # noqa: E731
    NG = 16
    fea.append(f"@CH_ALL = {cls({g1(chr(cp)) for cp in cmap})};")
    for n in (2, 3):  # write the cost of each listed word on a cell of its last character
        for c in lv[n - 1]:
            fea.append(f"lookup SET{n}_{c} useExtension {{ sub tX{n}.n by tX{n}.w{c}; }} SET{n}_{c};")
        # Three steps, so that a character does not try every word that ends with it: the lookup in the feature sorts by the
        # word's first character into NG groups, that group's lookup sorts into NG again, and the last one holds the words.
        groups = defaultdict(list)
        for w, c in cost.items():
            if len(w) == n:
                groups[ord(w[0]) % NG, ord(w[0]) // NG % NG].append(f"  sub {f' @X{n} '.join(g1(ch) for ch in w[:-1])} @X{n} {g1(w[-1])}' tX{n}.n' lookup SET{n}_{c};")
        seg_stats[f"words of {n}"] = sum(map(len, groups.values()))
        ctx = f"{f'@X{n} @CH_ALL ' * (n - 2)}@X{n} @CH_ALL'"
        mid = defaultdict(list)
        for (a1, a2), lines in sorted(groups.items()):
            fea.append(f"lookup LEX{n}_{a1}_{a2} useExtension {{ lookupflag UseMarkFilteringSet @X{n};\n" + "\n".join(sorted(lines)) + f"\n}} LEX{n}_{a1}_{a2};")
            mid[a1].append((cls({ln.split()[1] for ln in lines}), f"LEX{n}_{a1}_{a2}"))
        top = []
        for a1, parts in sorted(mid.items()):
            fea.append(f"lookup LEX{n}_{a1} useExtension {{ lookupflag UseMarkFilteringSet @X{n};\n" + "\n".join(f"  sub {firsts} {ctx} lookup {name};" for firsts, name in parts) + f"\n}} LEX{n}_{a1};")
            top.append(f"  sub {cls({g for firsts, _ in parts for g in firsts.strip('[]').split()})} {ctx} lookup LEX{n}_{a1};")
        seg_lookups.append(f"  lookup LEX{n} useExtension {{ lookupflag UseMarkFilteringSet @X{n};\n" + "\n".join(top) + f"\n  }} LEX{n};")
    for v in Bv:
        fea.append(f"lookup TO3_{num(v)} useExtension {{ sub {cls(x3[1 : 1 + len(lv[2])])} by tX3.b{num(v)}; }} TO3_{num(v)};")
    for v in Av:
        for k in (2, 3):
            fea.append(f"lookup TO2_{num(v)}_{k} useExtension {{ sub {cls(x2[: 1 + len(lv[1])])} by tX2.a{num(v)}.k{k}; }} TO2_{num(v)}_{k};")
    for d in D1:
        for k in (1, 2, 3):
            fea.append(f"lookup TO1_{num(d)}_{k} useExtension {{ sub {cls(x1[: len(lv[0])])} by tX1.d{num(d)}.k{k}; }} TO1_{num(d)}_{k};")
    # rules that compile to class-based tables: no group may name
    # a glyph both alone and inside a wider class, so "anything" is spelled out
    r3, r2, r1 = [], [], []
    for c in lv[2]:  # X3: best cut two characters back + this word
        r3 += [f"  sub {d1(d)} @X3 @X2 {d1(e)} tX3.w{c}' lookup TO3_{num(d + e + c)};" for d in D for e in D]
    for v in Bv:  # X2: the cheaper of the 3-character word and the 2-character word (the shorter on a tie)
        r2.append(f"  sub tX3.b{num(v)} tX2.n' lookup TO2_{num(v)}_3;")
    for c in lv[1]:
        for d in D:
            r2 += [f"  sub {d1(d)} tX3.b{num(v)} tX2.w{c}' lookup TO2_{num(v)}_3;" for v in Bv if v < d + c]
            r2 += [f"  sub {d1(d)} {x} tX2.w{c}' lookup TO2_{num(d + c)}_2;" for x in ["tX3.n"] + [f"tX3.b{num(v)}" for v in Bv if v >= d + c]]
    for c in lv[0]:  # X1: the cheaper of that and the character alone
        r1 += [f"  sub tX2.a{num(v)}.k{k} tX1.w{c}' lookup TO1_{num(-v)}_{k};" for v in Av if v < c for k in (2, 3)]
        r1 += [f"  sub {x} tX1.w{c}' lookup TO1_{num(-c)}_1;" for x in ["tX2.n"] + [f"tX2.a{num(v)}.k{k}" for v in Av if v >= c for k in (2, 3)]]
    dp, late = [], []
    for line in r3 + r2 + r1:  # one subtable per input cell: a class-based subtable holds about 3,500 rules at most (64 KB)
        key = line.split("' lookup")[0].split()[-1]
        if dp and key != dp[-1].split("' lookup")[0].split()[-1]:
            dp.append("  subtable;")
        dp.append(line)
    seg_stats.update(cells=len(x_all), rules=len(dp) + len(late))
    seg_lookups.append("  lookup XDP useExtension { lookupflag IgnoreBaseGlyphs UseMarkFilteringSet @X_ALL;\n" + "\n".join(dp + late) + "\n  } XDP;")
    seg_lookups.append("  lookup XLEN useExtension { lookupflag 0; " + " ".join(f"sub {cls(f'tX1.d{num(d)}.k{k}' for d in D1)} by tX.k{k};" for k in (1, 2, 3)) + " } XLEN;")
    seg_lookups.append("""  lookup XCUT useExtension { lookupflag IgnoreBaseGlyphs UseMarkFilteringSet @X_END;
    rsub [tX.k1 tX.k2 tX.k3]' [tX.E1 tX.I1 tX.Z1] by [tX.I0 tX.I0 tX.I0];
    rsub [tX.k1 tX.k2 tX.k3]' [tX.E2 tX.I2 tX.Z2] by [tX.I1 tX.I1 tX.I1];
    rsub [tX.k1 tX.k2 tX.k3]' [tX.E0 tX.I0 tX.Z0] by [tX.E0 tX.E1 tX.E2];
    rsub [tX.k1 tX.k2 tX.k3]' by [tX.Z0 tX.Z1 tX.Z2];
  } XCUT;""")
everything = base_glyphs + list(names) + list(digit_ruby)
fea.append(f"table GDEF {{ GlyphClassDef {cls(everything)}, , {cls(cells)}, ; }} GDEF;")
fea.append("feature rclt {\n  lookup EXPAND;")
fea += seg_lookups
fea.append("  lookup BACK useExtension { lookupflag IgnoreBaseGlyphs UseMarkFilteringSet @TAPE_B;\n" + "\n".join(back_rules) + "\n  } BACK;")
fea.append("  lookup FWD useExtension { lookupflag IgnoreBaseGlyphs UseMarkFilteringSet @TAPE_FB;\n" + "\n".join(fwd_rules + fwd_defaults) + "\n  } FWD;")
fea.append("  lookup OUT useExtension { lookupflag 0;\n" + "\n".join(out_rules) + "\n  } OUT;")
nlookups = 0
CHUNK = 500  # rules per lookup: a lookup packs into one class-based table only while that table stays under 64 KB
for grp, flag in ((specific, "IgnoreMarks"), (cut_rules, "UseMarkFilteringSet @X_CUT"), (star, "IgnoreMarks")):  # high priority first
    for at in range(0, len(grp), CHUNK):
        nlookups += 1
        fea.append(f"  lookup READINGS{nlookups} useExtension {{ lookupflag {flag};\n" + "\n".join(grp[at : at + CHUNK]) + f"\n  }} READINGS{nlookups};")
fea.append("} rclt;")
open(out_path + ".fea", "w").write("\n".join(fea))
font.tables.pop("GSUB", None)
t0 = time.time()
addOpenTypeFeaturesFromString(font, "\n".join(fea))
sizes = sorted(((len(lk.SubTable), i) for i, lk in enumerate(font["GSUB"].table.LookupList.Lookup)), reverse=True)  # the lookup list has room for about 6,000 subtables in all
print(f"GSUB: {len(sizes)} lookups, {sum(n for n, _ in sizes)} subtables; largest: {sizes[:6]}", flush=True)
font["hhea"].ascent = font["OS/2"].sTypoAscender = font["OS/2"].usWinAscent = ASCENT
for n in font["name"].names:
    if n.nameID in (1, 3, 4, 6):
        n.string = "FuriganaCombined"
font["name"].names = [n for n in font["name"].names if n.nameID != 16]
font.save(out_path)
build = time.time() - t0
f2 = TTFont(out_path)
f2.flavor = "woff2"
f2.save(out_path + ".woff2")

if SEGMENT:
    print(f"segmenter: {len(cost)} words, {seg_stats}, {len(cut_rules)} rules that look at cuts")
print(f"font: {len(inv)} kanji, {len(names)} reading glyphs, {len(cells)} cells, {len(f2.getGlyphOrder())} glyphs; word rules {len(specific) + len(cut_rules) + n_star} "
      f"({n_star} any-kanji) in {nlookups} lookups, skipped {skipped}; GSUB {len(f2.reader['GSUB']) if False else len(TTFont(out_path).reader['GSUB'])} bytes, "
      f"ttf {os.path.getsize(out_path)} bytes, woff2 {os.path.getsize(out_path + '.woff2')} bytes; compile {build:.0f}s")  # fmt: skip
json.dump({"names": names, "digits": digit_ruby}, open(out_path + ".names.json", "w"), ensure_ascii=False)

# ---- checks
hbfont = hb.Font(hb.Face(hb.Blob.from_file_path(out_path)))
idx = index({k: rules[k] for k in inv})
held = {k: (inv[k][0], emitted[k]) for k in inv}


def shape(s, feats=None):
    buf = hb.Buffer()
    buf.add_str(s)
    buf.guess_segment_properties()
    hb.shape(hbfont, buf, feats or {})
    out = [None] * len(s)
    for info in buf.glyph_infos:
        if out[info.cluster] is None:
            out[info.cluster] = hbfont.glyph_to_string(info.codepoint)
    return out


def model(text):
    """What the font should show: the machine where it speaks, the rule table elsewhere."""
    machine = run(text)
    if SEGMENT:
        cut = sg.segment(text, cost, unknown)
        return [machine[i] if c in DIGITS else (machine[i] or wt.predict(held, text, i, cut, ORDER)) if c in inv else None for i, c in enumerate(text)]
    return [machine[i] if c in DIGITS else (machine[i] or predict(idx, text, i, "any")) if c in inv else None for i, c in enumerate(text)]


def script(c):
    return "han" if is_han(c) else "kana" if "ぁ" <= c <= "ヿ" else "latin" if c.isalpha() else None


def chromium_runs(text):
    """Runs as measured with the probe: common characters follow the script before them (after them at the start)."""
    s = [script(c) for c in text]
    for i in range(len(s)):
        if s[i] is None and i:
            s[i] = s[i - 1]
    nxt = next((x for x in s if x), "han")
    s = [x or nxt for x in s]
    cuts = [0] + [i for i in range(1, len(s)) if s[i] != s[i - 1]] + [len(s)]
    return list(zip(cuts, cuts[1:]))


def shown(text, whole):
    return shape(text) if whole else [g for a, b in chromium_runs(text) for g in shape(text[a:b])]


said = lambda g: names.get(g, digit_ruby.get(g, ""))  # noqa: E731
test = [(t, lab) for t, lab in load(test_path, 20000, 130000) if all(ord(c) in cmap for c in t)]
same = total = 0
agree = {True: [0, 0], False: [0, 0]}
long_run = [0, 0]
for text, labels in test:
    want = model(text)
    for whole in (True, False):
        got = shown(text, whole)
        for i, c in enumerate(text):
            if whole and want[i] is not None:
                total += 1
                same += said(got[i]) == want[i]
            if labels[i] is not None and c in inv:
                agree[whole][1] += 1
                agree[whole][0] += said(got[i]) == labels[i]
                if whole and sum(1 for _ in itertools.takewhile(is_han, text[i::-1])) + sum(1 for _ in itertools.takewhile(is_han, text[i + 1 :])) >= 3:
                    long_run[1] += 1
                    long_run[0] += said(got[i]) == labels[i]
print(f"font == model (whole line): {same}/{total} characters in {len(test)} sentences")
print(f"font == Mecari on kanji: whole line {agree[True][0] / agree[True][1]:.1%}, Chromium runs {agree[False][0] / agree[False][1]:.1%} ({agree[True][1]} kanji)")
print(f"font == Mecari on kanji in runs of 3 or more (whole line): {long_run[0] / long_run[1]:.2%} of {long_run[1]}, {long_run[1] - long_run[0]} wrong")
for whole in (True, False):  # numbers: the teacher's reading of a run of digits, and of the kanji after it
    num = num_ok = kan = kan_ok = 0
    for n, line in enumerate(open(test_path, encoding="utf-8")):
        if n < 130000 or n >= 150000:
            continue
        toks = json.loads(line)["s"]
        text = "".join(b for b, _ in toks)
        if not any(c in DIGITS for c in text) or any(ord(c) not in cmap for c in text):
            continue
        got, pos = [said(g) for g in shown(text, whole)], 0
        for i, (b, r) in enumerate(toks):
            if b.isascii() and b.isdigit():
                num += 1
                num_ok += "".join(got[pos : pos + len(b)]) == unicodedata.normalize("NFKC", r).replace(" ", "")
                if i + 1 < len(toks) and len(toks[i + 1][0]) == 1 and toks[i + 1][0] in inv:
                    kan += 1
                    kan_ok += got[pos + len(b)] == toks[i + 1][1]
            pos += len(b)
    print(f"numbers like Mecari ({'whole line' if whole else 'Chromium runs'}): {num_ok / num:.1%} of {num}; kanji after a number {kan_ok / kan:.1%} of {kan}")
if stations:
    gold = defaultdict(set)
    for name, reading, *_ in json.load(open(stations)):
        if any(is_han(c) for c in name) and all(ord(c) in cmap for c in name):
            gold[name].add(canon(reading))
    for whole in (True, False):
        ok = sum(canon("".join(kana(said(g)) or c for g, c in zip(shown(n + "駅に着いた。", whole), n))) in r for n, r in gold.items())
        print(f"station names right ({'whole line' if whole else 'Chromium runs'}): {ok / len(gold):.1%} of {len(gold)} names the base font can show")
lines = [t for t, _ in test[:3000]]
for label, feats in (("rules on", {}), ("rules off", {"rclt": False})):
    bufs = []
    t0 = time.perf_counter()
    for t in lines:
        buf = hb.Buffer()
        buf.add_str(t)
        buf.guess_segment_properties()
        hb.shape(hbfont, buf, feats)
    print(f"HarfBuzz {label}: {1e6 * (time.perf_counter() - t0) / sum(map(len, lines)):.2f} us/char")

if probe:  # data for the browser page: what each test line should show when the whole line is visible, and with Chromium's runs
    END = "の"  # the page appends it: Safari misreports the width of the last character of a line
    extra = ["相内駅で降りた。厚岸駅に着いた。", "12345本の木と、3人の学生。", "山3本、川1本。今日は2026年です。", "東京の大人は一人で上手に生きる。", "手を上げる。山に上る。下りる。"]
    extra += [t for t, _ in load(train_paths[-1], 400)][::2] if len(train_paths) > 1 else []
    texts = extra + [t for t, _ in test[:600]]
    keep = lambda t, got: [kana(said(g)) if c in inv or c in DIGITS else None for c, g in zip(t, got)]  # noqa: E731
    # Safari sizes a line by measuring its characters one by one and reports no width past that, so wider probe
    # glyphs push the last kanji out of the measured box: one more character of room for each character of the line
    PAD = "。"
    tests = [[t, keep(t, shown(t + END + PAD * len(t), True)), keep(t, shown(t + END + PAD * len(t), False))] for t in texts]
    used = {c for t in texts for c in t if c in inv}
    data = {"end": END, "pad": PAD, "tests": tests, "samples": len(extra[:5]), "lines": [t for t, _ in test[:2000]],
            "kanji": {c: {str(i): kana(r) for i, r in enumerate(inv[c])} | ({"500": kana(inv[c][0])} if f"{u(c)}.keep" in names else {}) for c in used},
            "digits": {str(hmtx[g][0]): r for g, r in digit_ruby.items()}}
    json.dump(data, open(out_path + ".page.json", "w"), ensure_ascii=False)
    print("page data:", len(tests), "test lines,", os.path.getsize(out_path + ".page.json"), "bytes")
