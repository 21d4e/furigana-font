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
from machine import Read, Remap, Reverse, Step, Sweep, Track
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
STRIP = os.environ.get("STRIP")  # take the cells out again once the readings are chosen: "lig" (character + cells -> character) or "null" (delete them)
assert STRIP in (None, "", "lig", "null")
MARKS = bool(os.environ.get("MARKS"))  # a variation selector after a kanji names its reading (marks.py)
BARE = "?"  # the reading of a kanji shown without ruby because no rule is sure
HIDE = float(os.environ.get("HIDE") or 0.75)  # least score of a rule whose reading is shown: how often it is right in text it has not seen (crossfit.py); HIDE=0 shows every reading
SPREAD = os.environ.get("SPREAD") != "0"  # a reading of several kanji (はっとり/2 on 服) is drawn over all of them; 0 = squeezed onto the first
COMPLETE = os.environ.get("COMPLETE") != "0"  # teach known compounds the reading they lack on some kanji (complete.py)
PAIR = os.environ.get("PAIR") != "0"  # two kanji standing alone show ruby on both or on neither
DIGIT_RUBY = bool(os.environ.get("DIGIT_RUBY"))  # ruby on digits too (it opens gaps between them); without it the machine still reads them for the counters
SEGMENT = bool(os.environ.get("SEGMENT"))  # cut the text into words on the tape (segmenter.py) and let rules see the cuts
if SEGMENT:
    wdata = wt.load(train_paths[0], 130000) + [s for p in train_paths[1:] for s in wt.load(p)]
    train = [(t, lab) for t, lab, _ in wdata]
    if os.environ.get("BOTH_VIEWS"):  # learn from each sentence as a whole line and as the runs Chromium hands over (chromium_view.py)
        from chromium_view import views

        train = views(wdata, True)
    in_font = set(map(chr, TTFont(base_path).getBestCmap()))
    words = Counter(t[a:b] for t, _, st in wdata if st for a, b in zip(sorted(st), sorted(st)[1:] + [len(t)]))
    lex_min = int(os.environ.get("LEX_MIN", 1))  # keep only the words the teacher cut out this often (fewer words to look up)
    cost, unknown = sg.costs(words, in_font)
    cost = {w: c for w, c in cost.items() if len(w) == 1 or words[w] >= lex_min}
    ORDER = [("raw", *t) for t in wt.TEMPLATES[:3]] + [("cut", *t) for t in wt.SEG] + [("raw", *t) for t in wt.TEMPLATES[3:]]
    wmodel, _ = wt.learn(train, {id(t): sg.segment(t, cost, unknown) for t, _ in train}, ORDER, int(min_gain), guard)
    rules = {k: [(-1, "", "", d)] + [(t, left, right, r) for (t, (left, right)), r in table.items()] for k, (d, table) in wmodel.items()}
else:
    train = load(train_paths[0], 130000) + [s for p in train_paths[1:] for s in load(p)]
    if HIDE and os.environ.get("BOTH_VIEWS"):
        from chromium_view import views
        from crossfit import confirm, crossfit, scorer

        assert min_gain == "1"
        model_, inside, own, like = crossfit([(t, lab, None) for t, lab in train], [("raw", *t) for t in wt.TEMPLATES], guard, procs=int(os.environ.get("PROCS") or 4))
        rules = {k: [(-1, "", "", d)] + [(t, a, b, r) for (t, (a, b)), r in table.items()] for k, (d, table) in model_.items()}
        surely = scorer(inside, own, like, "token", 2)
        known = confirm(views([(t, lab, None) for t, lab in train], True), model_, lambda key: surely(key) < HIDE, [("raw", *t) for t in wt.TEMPLATES])
    else:
        if os.environ.get("BOTH_VIEWS"):
            from chromium_view import views

            train = views([(t, lab, None) for t, lab in train], True)
        rules = learn(train, "any", int(min_gain), guard)
if HIDE:  # a rule (or default) that is right too seldom shows the bare kanji instead of its reading
    if SEGMENT or not os.environ.get("BOTH_VIEWS"):  # judged by the text it was learned from (docs/design-stateful.md, 24)
        from confidence import score, tally

        order, cut_of = (ORDER, lambda t: sg.segment(t, cost, unknown)) if SEGMENT else ([("raw", *t) for t in wt.TEMPLATES], lambda t: set())
        counts = tally(train, cut_of, {k: (rs[0][3], {(t, (a, b)): r for t, a, b, r in rs[1:]}) for k, rs in rules.items()}, order)
        surely = lambda key: score(counts[key], 0.5)  # noqa: E731
    unsure = lambda k, t, a, b: surely((k, None if t < 0 else (t, (a, b)))) < HIDE  # noqa: E731
    rules = {k: [(t, a, b, BARE if r != "~" and unsure(k, t, a, b) else r) for t, a, b, r in rs] for k, rs in rules.items()}
    if not SEGMENT and os.environ.get("BOTH_VIEWS"):  # the words we do know, that a hidden rule read right
        for (k, (t, (a, b))), r in known.items():
            rules[k] = [x for x in rules[k] if x[:3] != (t, a, b)] + [(t, a, b, r)]
        print(f"known words brought back: {len(known)} rules")
    print(f"hidden: {sum(r[3] == BARE for rs in rules.values() for r in rs[1:])} rules, {sum(rs[0][3] == BARE for rs in rules.values())} defaults")
def compounds(rules):
    """known compounds: teach the readings they lack, then let sentences decide how each is read (complete.py)"""
    from complete import complete

    order = [("raw", *t) for t in wt.TEMPLATES]
    table = {k: [rs[0][3], {(t, (a, b)): r for t, a, b, r in rs[1:]}] for k, rs in rules.items()}
    more = complete(views([(t, lab, None) for t, lab in train], True), table, order, purity=0.6)
    for (k, rule), r in more.items():
        table[k][1][rule] = r
    # a dictionary word cut at its kana (巻き寿司 ずし) must not outvote how sentences read the compound: sentences decide
    spoken = [d for d in train if len(d[0]) and d[0][-1] in "。！？!?．."]
    rest = [d for d in train if not (len(d[0]) and d[0][-1] in "。！？!?．.")]
    seen = views([(t, lab, None) for t, lab in spoken], True)
    firm = complete(seen + views([(t, lab, None) for t, lab in rest], True), table, order, least=3, purity=0.7, sentences=range(len(seen)))
    for (k, rule), r in firm.items():
        table[k][1][rule] = r
    print(f"known compounds completed: {len(more)} rules; read as sentences do: {len(firm)} rules", flush=True)
    return {k: [(-1, "", "", d)] + [(t, a, b, r) for (t, (a, b)), r in rs.items()] for k, (d, rs) in table.items()}


if COMPLETE and HIDE and not SEGMENT and os.environ.get("BOTH_VIEWS"):
    rules = compounds(rules)
if os.environ.get("NAMES"):  # a file of names, taught on top without touching what ordinary text gets (names.py)
    from names import teach

    from chromium_view import views

    named = views([(t, lab, None) for t, lab in load(os.environ["NAMES"])], True)
    for t, _ in named:
        for c in filter(is_han, t):
            rules.setdefault(c, [(-1, "", "", BARE)])
    table = {k: [rs[0][3], {(t, (a, b)): r for t, a, b, r in rs[1:]}] for k, rs in rules.items()}
    order = [("raw", *t) for t in wt.TEMPLATES]
    more = teach(views([(t, lab, None) for t, lab in train], True), named, table, order, int(os.environ.get("NAME_SUPPORT") or 1))
    for (k, rule), r in more.items():
        table[k][1][rule] = r
    rules = {k: [(-1, "", "", d)] + [(t, a, b, r) for (t, (a, b)), r in rs.items()] for k, (d, rs) in table.items()}
    print(f"names: {len(more)} rules")
    if os.environ.get("REAL_NAMES"):  # how names are really read (jmnedict.py) corrects what the rules do beside a kanji (doubt.py, doubt_wide.py)
        from crossfit import confirm
        from doubt import doubt
        from doubt_wide import reliance, widen

        real, ordinary = load(os.environ["REAL_NAMES"]), views([(t, lab, None) for t, lab in train], True) + named
        ((beside, done),) = doubt(ordinary, real, table, [(0.75, 2, 0.75, 2)])
        for (k, rule), r in beside.items():
            table[k][1][rule] = r
        careful, doubted = widen(table, reliance(real, table), 0.5)
        returned = confirm(ordinary, careful, doubted.__contains__, order)
        for k, rule in doubted:
            careful[k][1][rule] = BARE
        for (k, rule), r in returned.items():
            careful[k][1][rule] = r
        rules = {k: [(-1, "", "", d)] + [(t, a, b, r) for (t, (a, b)), r in rs.items()] for k, (d, rs) in careful.items()}
        print(f"real names: beside one kanji {dict(done)}; {len(doubted)} wide readings doubted, {len(returned)} rules bring known words back")
        del real, ordinary
        rules = compounds(rules)  # 流行, 包丁: common words the correction hid
print(f"learned {sum(len(v) - 1 for v in rules.values())} rules for {len(rules)} kanji from {len(train)} sentences in {time.time() - t0:.0f}s")

font = TTFont(base_path)
cmap = dict(font.getBestCmap())
glyf, hmtx, GS = font["glyf"], font["hmtx"], font.getGlyphSet()
base_glyphs = list(font.getGlyphOrder())
EM, RUBY, RUBY_Y, ASCENT = 1000, 0.5, 940, 1400
u = lambda c: f"u{ord(c):04X}"  # noqa: E731
kana = lambda reading: "" if reading in ("~", BARE) else reading.split("/")[0]  # noqa: E731


def add(name, glyph, adv):
    glyf[name] = glyph
    hmtx[name] = (adv, 0)
    if "vmtx" in font:
        font["vmtx"][name] = (EM, 0)


def make(name, ch, ruby, widen=False, over=1):
    """Base glyph with ruby above. Kanji keep their width and squeeze the kana; digits grow to fit them. over: kanji the ruby lies on."""
    g, n = cmap[ord(ch)], len(ruby)
    w = hmtx[g][0]
    room = w * over
    k = 0.34 if widen else min(RUBY, room / (max(n, 1) * EM))
    adv = max(w, round(n * EM * k) + 40) if widen else w
    pen = TTGlyphPen(GS)
    pen.addComponent(g, (1, 0, 0, 1, (adv - w) // 2, 0))
    room = adv if widen else room
    step = max(k * EM, room / n) if n > 1 and not widen else k * EM
    if over > 1:
        step = min(step, 1.6 * k * EM)  # もず on 百舌鳥 stays one word in the middle
    x0 = (room - (step * (n - 1) + k * EM)) / 2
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
if MARKS:  # every reading the teacher ever gave, and no reading at all
    seen_readings = defaultdict(Counter)
    for t, lab in train:
        for c, r in zip(t, lab):
            if r is not None:
                seen_readings[c][r] += 1
    for k in inv:
        inv[k] += [r for r, _ in seen_readings[k].most_common() if r not in inv[k] and all(ord(c) in cmap for c in kana(r))]
        inv[k] += [BARE] * (BARE not in inv[k])
span = lambda reading: int(reading.split("/")[1]) if "/" in reading else 1  # noqa: E731
if SPREAD:  # a reading of several kanji that finds no kanji after it is not shown
    for rs in inv.values():
        rs += [BARE] * (BARE not in rs and any(span(r) > 1 for r in rs))
if HIDE and PAIR:
    for rs in inv.values():
        rs += [BARE] * (BARE not in rs)
over = lambda r: span(r) if SPREAD else 1  # noqa: E731
names = {}
for k, rs in inv.items():
    for i, r in enumerate(rs):
        g = f"{u(k)}.def" if i == 0 else f"{u(k)}.r{i}"
        make(g, k, kana(r), over=over(r))
        names[g] = r
    if MARKS or k in COUNTERS or any(r[3] == rs[0] for r in rules[k][1:]):
        make(f"{u(k)}.keep", k, kana(rs[0]), over=over(rs[0]))  # same look as the default, but later rules leave it alone
        names[f"{u(k)}.keep"] = rs[0]
cmap_plain = {chr(c): g for c, g in cmap.items() if is_han(chr(c))}  # every kanji without ruby
for t in font["cmap"].tables:
    if t.isUnicode():
        for k in inv:
            if ord(k) in t.cmap:
                t.cmap[ord(k)] = f"{u(k)}.def"
first = lambda c: f"{u(c)}.def" if c in inv else cmap[ord(c)]  # noqa: E731
cells = [nm("B", s) for s in B_ALL] + [nm("F", s) for s in F_DIGIT + F_COUNTER] + sorted({fsym(c) for c in DIGITS + COUNTERS + "x"})
num = lambda v: str(v).replace("-", "m")  # noqa: E731
x_all = []
if SEGMENT:
    # three cells per character, in this order: X3, X2 (cost of the 3- and 2-character word ending here), X1 (cost of the character alone).
    # The left-to-right pass turns them into: X3 = cost of the best cut ending with that 3-character word, X2 = the cheaper of
    # that and the same for the 2-character word, X1 = (d: best cut up to the previous character minus best cut up to here, k: length of the last word).
    lv = [sorted({c for w, c in cost.items() if len(w) == k}) for k in (1, 2, 3)]
    lv[0] = sorted(set(lv[0]) | {unknown})
    D = sorted({st[0] for st in sg.closure(list(itertools.product(lv[0], [None] + lv[1], [None] + lv[2]))) if st[0] < sg.INF})
    Bv = sorted({d + e + c for d in D for e in D for c in lv[2]})
    Av = sorted({d + c for d in D for c in lv[1]} | set(Bv))
    X3 = Track("X3", lambda v: "tX3.n" if v == "n" else f"tX3.{v[0]}{num(v[1])}").add(["n"] + [("w", c) for c in lv[2]])
    X2 = Track("X2", lambda v: "tX2.n" if v == "n" else f"tX2.w{v[1]}" if v[0] == "w" else f"tX2.a{num(v[1])}.k{v[2]}").add(["n"] + [("w", c) for c in lv[1]])
    X1 = Track("X1", lambda v: f"tX1.w{v[1]}" if v[0] == "w" else f"tX1.d{num(v[1])}.k{v[2]}" if v[0] == "d" else f"tX.{v[0]}{v[1]}").add([("w", c) for c in lv[0]])
    dD = [("d", d, k) for d in D for k in (1, 2, 3)]

    def best2(own, d, x3):  # the cheaper of the 3-character word and the 2-character word (the shorter on a tie)
        if own == "n":
            return ("a", x3[1], 3) if x3 != "n" else None
        return ("a", x3[1], 3) if x3 != "n" and x3[1] < d[1] + own[1] else ("a", d[1] + own[1], 2)

    def best1(own, x2):  # the cheaper of that and the character alone: (best cut before this character minus best cut here, length of the last word)
        return ("d", -x2[1], x2[2]) if x2 != "n" and x2[1] < own[1] else ("d", -own[1], 1)

    def cut(own, nxt):  # E = a word ends here, I = inside a word, Z = the text ends here; the number counts down to the word's first character
        if nxt is None:
            return ("Z", own[1] - 1)
        return ("I", nxt[1] - 1) if nxt[1] else ("E", own[1] - 1)

    seg_passes = [
        Sweep("XDP", [X3, X2, X1], [
            Step(X3, [("w", c) for c in lv[2]], [Read(X1, 2, dD), Read(X1, 1, dD)], lambda own, a, b: ("b", a[1] + b[1] + own[1])),  # best cut two characters back + this word
            Step(X2, ["n"] + [("w", c) for c in lv[1]], [Read(X1, 1, dD), Read(X3, 0, ["n"] + [("b", v) for v in Bv])], best2),
            Step(X1, [("w", c) for c in lv[0]], [Read(X2, 0, ["n"] + [("a", v, k) for v in Av for k in (2, 3)])], best1),
        ]),
    ]  # fmt: skip
    seg_fea = [seg_passes[0].fea()]
    seg_passes.append(Remap("XLEN", X1, [v for v in X1.values if v[0] == "d"], lambda v: ("k", v[2])))
    seg_fea.append(seg_passes[-1].fea())
    seg_passes.append(Reverse("XCUT", Step(X1, [("k", k) for k in (1, 2, 3)], [Read(X1, 1, [(a, r) for a in "EIZ" for r in (0, 1, 2)], optional=True)], cut)))
    seg_fea.append(seg_passes[-1].fea())
    x3, x2 = X3.glyphs(), X2.glyphs()
    x_all = x3 + x2 + X1.glyphs()
    cells += x_all
if STRIP == "lig":
    cells.append("tBLANK")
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
if MARKS:  # a marked kanji is no number and no counter to the machine
    for k in inv:
        for g in variants(k)[1:]:
            fea.append(f"  sub {g} by {g} {fsym('x')} {nm('B', back0('の'))}{f' tX3.n tX2.n tX1.w{cost.get(k, unknown)}' if SEGMENT else ''};")
fea.append("} EXPAND;")
SYM = lambda c: ("sym", fsym(c))  # noqa: E731  what a cell of the F track holds before the machine speaks
Bt = Track("B", lambda v: nm("B", v)).add(B_ALL)
Ft = Track("F", lambda v: v[1] if isinstance(v, tuple) and v[0] == "sym" else nm("F", v)).add([SYM(c) for c in DIGITS + COUNTERS + "x"] + F_DIGIT + F_COUNTER)
by_sym = {}
for ch in DIGITS + COUNTERS:
    by_sym.setdefault(SYM(ch), ch)
f_digit = set(F_DIGIT)
spoken = lambda prev: prev if prev in f_digit else None  # noqa: E731  the state of the digit before, if there is one
num_passes = [
    Reverse("BACK", Step(Bt, [back0("0"), back0("1")], [Read(Bt, 1, B_ALL)], lambda own, nxt: (lambda t: None if t == own else t)(back("0" if own == back0("0") else "1", nxt)))),
    Sweep("FWD", [Ft, Bt], [
        Step(Ft, [s for s, c in by_sym.items() if c in DIGITS], [Read(Ft, 1, Ft.values[:], optional=True), Read(Bt, 0, B_DIGIT + ["OV"])], lambda own, prev, b: fwd(spoken(prev), by_sym[own], b)),
        Step(Ft, [s for s, c in by_sym.items() if c in COUNTERS], [Read(Ft, 1, F_DIGIT)], lambda own, prev: fwd(prev, by_sym[own], None)),
    ]),
]  # fmt: skip
num_fea = [p.fea() for p in num_passes]
fea += [line for pre, _ in num_fea for line in pre]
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
        make(g, ch, ruby if DIGIT_RUBY else "", widen=DIGIT_RUBY)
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
seg_lookups, seg_stats = [], {}
if SEGMENT:
    fea.append(f"@X_ALL = {cls(x_all)};\n@X3 = {cls(x3)};\n@X2 = {cls(x2)};\n@X_CUT = [tX.E0 tX.E1 tX.E2];")
    g1 = lambda c: cmap[ord(c)] if c not in inv else f"{u(c)}.def"  # noqa: E731
    NG = 16
    fea.append(f"@CH_ALL = {cls({g1(chr(cp)) for cp in cmap})};")
    for h in range(NG):
        fea.append(f"@H{h} = {cls(sorted({g1(chr(cp)) for cp in cmap if cp % NG == h}))};")
    for n in (2, 3):  # write the cost of each listed word on a cell of its last character
        for c in lv[n - 1]:
            fea.append(f"lookup SET{n}_{c} useExtension {{ sub tX{n}.n by tX{n}.w{c}; }} SET{n}_{c};")
            fea.append(f"lookup GO{n}_{c} useExtension {{ lookupflag UseMarkFilteringSet @X{n}; sub {f"@CH_ALL' @X{n}' " * (n - 1)}@CH_ALL' tX{n}.n' lookup SET{n}_{c}; }} GO{n}_{c};")
        # Looking a word up is the dearest step, so it is done on the characters alone (the cells are skipped by their glyph
        # class, which costs the shaper nothing to check). The lookup in the feature sorts by the groups of the word's first
        # two characters; the lookup it calls is sorted by the first character itself and holds the words. Only the last
        # step, for a word that fits, looks at cells. A rule takes only the word's first character as its input and the
        # rest as what follows: the shaper moves on past a rule's input, and the next word may start inside this one.
        groups = defaultdict(list)
        for w, c in cost.items():
            if len(w) == n:
                groups[ord(w[0]) % NG, ord(w[1]) % NG].append(f"  sub {g1(w[0])}' lookup GO{n}_{c} " + " ".join(g1(ch) for ch in w[1:]) + ";")
        seg_stats[f"words of {n}"] = sum(map(len, groups.values()))
        for (a, b2), lines in sorted(groups.items()):
            fea.append(f"lookup LEX{n}_{a}_{b2} useExtension {{ lookupflag IgnoreMarks;\n" + "\n".join(sorted(lines)) + f"\n}} LEX{n}_{a}_{b2};")
        top = [f"  sub @H{a}' lookup LEX{n}_{a}_{b2} @H{b2};" for a, b2 in sorted(groups)]
        seg_lookups.append(f"  lookup LEX{n} useExtension {{ lookupflag IgnoreMarks;\n" + "\n".join(top) + f"\n  }} LEX{n};")
    fea += [line for pre, _ in seg_fea for line in pre]
    seg_lookups += [body for _, body in seg_fea]
    seg_stats.update(cells=len(x_all), **{p.name: p.stats for p in seg_passes})
everything = base_glyphs + list(names) + list(digit_ruby)
fea.append(f"table GDEF {{ GlyphClassDef {cls(everything)}, , {cls(cells)}, ; }} GDEF;")
spread, muted = [], {}  # muted: glyph without ruby -> "~", for kanji that lie under the ruby of the one before
if SPREAD and any(span(r) > 1 for r in names.values()):
    of = {g: k for k, rs in inv.items() for g in (f"{u(k)}.def", f"{u(k)}.keep", *(f"{u(k)}.r{i}" for i in range(1, len(rs)))) if g in names}
    muted = {cmap_plain[k]: "~" for k in inv}
    lead = defaultdict(list)
    for g, r in names.items():
        if span(r) > 1:
            lead[span(r)].append(g)
    fea.append("lookup MUTE useExtension {\n" + "\n".join(f"  sub {g} by {cmap_plain[of[g]]};" for g, r in names.items() if r != "~") + "\n} MUTE;")
    fea.append("lookup ALONE useExtension {\n" + "\n".join(f"  sub {g} by {u(of[g])}.{'r%d' % inv[of[g]].index(BARE) if inv[of[g]][0] != BARE else 'def'};" for gs in lead.values() for g in gs) + "\n} ALONE;")
    fea.append(f"@UNDER = {cls(sorted(set(names) | set(cmap_plain.values())))};")
    lines = [f"  sub {cls(gs)}' {' '.join([chr(64) + chr(85) + 'NDER' + chr(39) + ' lookup MUTE'] * (n - 1))};" for n, gs in sorted(lead.items(), reverse=True)]
    lines.append(f"  sub {cls(g for gs in lead.values() for g in gs)}' lookup ALONE;")
    spread = ["  lookup SPREAD useExtension { lookupflag IgnoreMarks;\n" + "\n".join(lines) + "\n  } SPREAD;"]


if HIDE and PAIR:
    bare_of = lambda k: f"{u(k)}.{'r%d' % inv[k].index(BARE) if inv[k][0] != BARE else 'def'}"  # noqa: E731
    owner = {g: k for k, rs in inv.items() for g in (f"{u(k)}.def", f"{u(k)}.keep", *(f"{u(k)}.r{i}" for i in range(1, len(rs)))) if g in names}
    ruby = [g for g, r in names.items() if kana(r)]
    fea.append("lookup UNRUBY useExtension {\n" + "\n".join(f"  sub {g} by {bare_of(owner[g])};" for g in ruby) + "\n} UNRUBY;")
    fea.append(f"@P_HAN = {cls(sorted(set(names) | set(cmap_plain.values())))};\n@P_RUBY = {cls(ruby)};")
    fea.append(f"@P_BARE = {cls([g for g, r in names.items() if r == BARE] + [g for k, g in cmap_plain.items() if k not in inv])};")
    spread.append("""  lookup PAIR useExtension { lookupflag IgnoreMarks;
  ignore sub @P_HAN @P_RUBY' @P_HAN, @P_RUBY' @P_HAN @P_HAN, @P_HAN @P_HAN @P_RUBY';
  sub @P_RUBY' lookup UNRUBY @P_BARE;
  sub @P_BARE @P_RUBY' lookup UNRUBY;
  } PAIR;""")


def settle(text, said_):
    """what SPREAD and PAIR do to a line of readings"""
    return paired(text, spread_out(text, said_))


def paired(text, out):
    if HIDE and PAIR:
        for a, b in wt.runs(text):
            if b - a == 2 and any(r in (None, BARE) for r in out[a:b]):
                out[a:b] = [BARE if r and kana(r) else r for r in out[a:b]]
    return out


def spread_out(text, said_):
    out, i = list(said_), 0
    while i < len(out) and muted:
        n = span(out[i] or "")
        if n > 1:
            if len(text) >= i + n and all(c in cmap_plain for c in text[i + 1 : i + n]):
                out[i + 1 : i + n] = [None if r is None else "~" for r in out[i + 1 : i + n]]
                i += n - 1
            else:
                out[i] = BARE
        i += 1
    return out


strip = []
if STRIP == "null":
    strip = ["  lookup STRIP useExtension { lookupflag 0;\n" + "\n".join(f"  sub {c} by NULL;" for c in cells) + "\n  } STRIP;"]
elif STRIP == "lig":  # every character has the same number of cells: all to one blank, the blanks to one, and that into the character
    per_char = 5 if SEGMENT else 2
    strip = [
        f"  lookup BLANK useExtension {{ lookupflag 0; sub {cls(c for c in cells if c != 'tBLANK')} by tBLANK; }} BLANK;",
        f"  lookup FOLD useExtension {{ lookupflag 0; sub {' '.join(['tBLANK'] * per_char)} by tBLANK; }} FOLD;",
        "  lookup STRIP useExtension { lookupflag 0;\n" + "\n".join(f"  sub {g} tBLANK by {g};" for g in everything) + "\n  } STRIP;",
    ]
fea.append("feature rclt {\n  lookup EXPAND;")
fea += seg_lookups
fea += [body for _, body in num_fea]
fea.append("  lookup OUT useExtension { lookupflag 0;\n" + "\n".join(out_rules) + "\n  } OUT;")
CHUNK = 500  # rules per subtable: a class-based subtable must stay under 64 KB
# One lookup per priority tier, cut into subtables: the first subtable that fits wins, as the first lookup did when every
# chunk was a lookup of its own, but the shaper now walks the text 3 times, not once per chunk.
nlookups = 0
for grp, flag in ((specific, "IgnoreMarks"), (cut_rules, "UseMarkFilteringSet @X_CUT"), (star, "IgnoreMarks")):  # high priority first
    if grp:
        nlookups += 1
        parts = ["\n".join(grp[at : at + CHUNK]) for at in range(0, len(grp), CHUNK)]
        fea.append(f"  lookup READINGS{nlookups} useExtension {{ lookupflag {flag};\n" + "\n  subtable;\n".join(parts) + f"\n  }} READINGS{nlookups};")
fea += spread
fea += strip
fea.append("} rclt;")
open(out_path + ".fea", "w").write("\n".join(fea))
font.tables.pop("GSUB", None)
t0 = time.time()
addOpenTypeFeaturesFromString(font, "\n".join(fea))
marks = {}
if MARKS:
    # Reading n of a kanji is chosen by the variation selector U+E01EF - n: from the far end, as the registered ideographic
    # variation sequences count up from U+E0100, so that another font is not asked for another shape.
    from fontTools.ttLib.tables._c_m_a_p import CmapSubtable

    uvs = defaultdict(list)
    for k, rs in inv.items():
        assert len(rs) <= 160, k
        marks[k] = {r: 0xE01EF - i for i, r in enumerate(rs)}
        for i in range(len(rs)):
            uvs[0xE01EF - i].append((ord(k), f"{u(k)}.keep" if i == 0 else f"{u(k)}.r{i}"))
    sub = CmapSubtable.newSubtable(14)
    sub.platformID, sub.platEncID, sub.language, sub.cmap, sub.uvsDict = 0, 5, 0xFF, {}, dict(uvs)
    font["cmap"].tables.append(sub)
sizes = sorted(((len(lk.SubTable), i) for i, lk in enumerate(font["GSUB"].table.LookupList.Lookup)), reverse=True)  # the lookup list has room for about 6,000 subtables in all
print(f"GSUB: {len(sizes)} lookups, {sum(n for n, _ in sizes)} subtables; largest: {sizes[:6]}", flush=True)
for g in [*names, *digit_ruby]:  # the left bearing must be the outline's own left edge, or renderers shift the glyph
    glyf[g].recalcBounds(glyf)
    hmtx[g] = (hmtx[g][0], glyf[g].xMin)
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
json.dump({"names": {**names, **muted}, "digits": digit_ruby, "marks": marks}, open(out_path + ".names.json", "w"), ensure_ascii=False)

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
    """What the font should show: the machine where it speaks, the rule table elsewhere, long readings over their kanji."""
    return settle(text, spoken(text))


def spoken(text):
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


said = lambda g: names.get(g) or muted.get(g) or digit_ruby.get(g, "")  # noqa: E731
test = [(t, lab) for t, lab in load(test_path, 20000, 130000) if all(ord(c) in cmap for c in t)]
same = total = 0
agree = {True: [0, 0], False: [0, 0]}
long_run = [0, 0]
bare = {True: 0, False: 0}
part = {True: [0, 0, 0], False: [0, 0, 0]}  # runs of 2+ kanji: all, with some but not all readings hidden, with all hidden
for text, labels in test:
    want = model(text)
    for whole in (True, False):
        got = shown(text, whole)
        for a, b in wt.runs(text):
            h = sum(said(g) == BARE for g in got[a:b])
            if b - a > 1:
                part[whole][0] += 1
                part[whole][1] += 0 < h < b - a
                part[whole][2] += h == b - a
        for i, c in enumerate(text):
            if whole and want[i] is not None:
                total += 1
                same += said(got[i]) == want[i]
            if labels[i] is not None and c in inv:
                agree[whole][1] += 1
                agree[whole][0] += said(got[i]) == labels[i]
                bare[whole] += said(got[i]) == BARE
                if whole and sum(1 for _ in itertools.takewhile(is_han, text[i::-1])) + sum(1 for _ in itertools.takewhile(is_han, text[i + 1 :])) >= 3:
                    long_run[1] += 1
                    long_run[0] += said(got[i]) == labels[i]
print(f"font == model (whole line): {same}/{total} characters in {len(test)} sentences")
print(f"font == Mecari on kanji: whole line {agree[True][0] / agree[True][1]:.1%}, Chromium runs {agree[False][0] / agree[False][1]:.1%} ({agree[True][1]} kanji)")
for whole, view in ((True, "whole line"), (False, "Chromium runs")):
    ok, n = agree[whole]
    print(f"{view}: reading shown on {1 - bare[whole] / n:.1%} of {n} kanji, {n - bare[whole] - ok} of them wrong ({(n - bare[whole] - ok) / (n - bare[whole]):.2%}); "
          f"runs of 2+ kanji: {part[whole][0]}, partly bare {part[whole][1]}, all bare {part[whole][2]}")  # fmt: skip
print(f"font == Mecari on kanji in runs of 3 or more (whole line): {long_run[0] / long_run[1]:.2%} of {long_run[1]}, {long_run[1] - long_run[0]} wrong")
for whole in (True, False):  # numbers: the teacher's reading of a run of digits, and of the kanji after it
    num = num_ok = kan = kan_ok = 0
    for n, line in enumerate(open(test_path, encoding="utf-8")):
        if n < 130000 or n >= 150000:
            continue
        toks = [seg[:2] for seg in json.loads(line)["s"]]  # newer files add a word-start flag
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
glyphs = 0
for t in lines:
    buf = hb.Buffer()
    buf.add_str(t)
    buf.guess_segment_properties()
    hb.shape(hbfont, buf)
    glyphs += len(buf.glyph_infos)
print(f"glyphs per character after shaping: {glyphs / sum(map(len, lines)):.3f}")
assert not STRIP or glyphs == sum(map(len, lines)), "cells are left"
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
