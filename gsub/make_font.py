"""Turn the rules of learn.py into a font: one glyph for every kanji with a reading, and GSUB lookups that choose between them.

usage: make_font.py base.ttf rules.json numbers.json out.ttf        (numbers.json: number_machine.py)

Every character first gets two invisible cells for the number machine. The lookups, in the order they run (feature rclt, always on):
  EXPAND     adds the cells
  BACK, FWD  the number machine (number_machine.py)
  OUT        writes its result: the reading of a kanji after a number
  READINGS1  the word rules, longest context first; the first one that fits decides a kanji. They skip the cells
  READINGS2  the rules for "beside any kanji"
  SPREAD     a reading of several kanji (はっとり on 服部) lies over all of them; without the kanji it needs, it is not shown
  PAIR       two kanji standing alone show ruby on both or on neither
ruby_layout.py then sets the ruby. Beside the font this writes out.ttf.names.json: {"names": {glyph: reading}} for the checks.
"""

import itertools
import json
import os
import sys
import time
from collections import defaultdict

import number_machine as nm
from fontTools.feaLib.builder import Builder, addOpenTypeFeaturesFromString
from fontTools.otlLib.builder import ChainContextualBuilder, ChainContextualRule
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from machine import Read, Reverse, Step, Sweep, Track
from number_machine import DIGITS, cell, fsym, group
from rules import ANY, BARE, is_han

# fontTools picks whichever table format compiles smaller, and one table per rule (format 3) can be smaller than one class-based
# table (format 2). But the font has room for only about 6,000 tables, so prefer few tables over few bytes.
_size = ChainContextualBuilder.getCompiledSize_
ChainContextualBuilder.getCompiledSize_ = lambda self, subtables: _size(self, subtables) + (10**9 if len(subtables) > 8 else 0)
# feaLib merges two consecutive rules with the same context and lookups into one rule with a wider input class. That class
# then overlaps the single-glyph inputs of other rules, and the whole lookup falls back to one table per rule. Keep rules apart.
Builder._add_contextual_rule = staticmethod(lambda chain, prefix, glyphs, suffix, lookups: chain.rules.append(ChainContextualRule(prefix, glyphs, suffix, lookups)))

EM, RUBY, RUBY_Y, ASCENT = 1000, 0.5, 940, 1400  # ruby: half size, its baseline, and the line height it needs
CHUNK = 500  # rules per subtable: a class-based subtable must stay under 64 KB


def u(c):
    return f"u{ord(c):04X}"


def cls(names):
    return "[" + " ".join(sorted(names)) + "]"


def kana(reading):
    return "" if reading in ("~", BARE) else reading.split("/")[0]


def span(reading):
    """how many kanji the ruby lies over"""
    return int(reading.split("/")[1]) if "/" in reading else 1


class Glyphs:
    """The glyphs added to the base font, and which reading each stands for."""

    def __init__(self, font, rules):
        self.font, self.cmap = font, dict(font.getBestCmap())
        self.glyf, self.hmtx, self.outlines = font["glyf"], font["hmtx"], font.getGlyphSet()
        self.base = list(font.getGlyphOrder())
        self.inv = {}  # kanji -> its readings, the default first
        for k, (default, ruled) in rules.items():
            if ord(k) in self.cmap:
                self.inv[k] = [r for r in dict.fromkeys([default, *(r[3] for r in ruled)]) if self.can_draw(r)]
        for c in nm.COUNTERS:  # everything the number machine can say
            self.inv[c] += [r for r in sorted({nm.read_counter(c, f) for f in nm.F_COUNTER} - {""}) if r not in self.inv[c]]
        for rs in self.inv.values():  # SPREAD and PAIR may take the ruby away
            rs += [BARE] * (BARE not in rs)
        self.names = {}  # glyph -> reading. .def is what the character map gives, .r1 .r2 ... the other readings
        for k, rs in self.inv.items():
            for i, r in enumerate(rs):
                self.draw(k, f"{u(k)}.def" if i == 0 else f"{u(k)}.r{i}", r)
            if k in nm.COUNTERS or any(r[3] == rs[0] for r in rules[k][1]):
                self.draw(k, f"{u(k)}.keep", rs[0])  # same look as the default, but later rules leave it alone
        self.plain = {chr(c): g for c, g in self.cmap.items() if is_han(chr(c))}  # every kanji without ruby
        for t in font["cmap"].tables:
            if t.isUnicode():
                t.cmap.update({ord(k): f"{u(k)}.def" for k in self.inv if ord(k) in t.cmap})
        self.owner = {g: k for k in self.inv for g in self.variants(k)}
        self.digits = defaultdict(list)  # digit -> its glyphs once the machine has read it

    def can_draw(self, reading):
        return all(ord(c) in self.cmap for c in kana(reading))

    def add(self, name, glyph, advance):
        self.glyf[name] = glyph
        self.hmtx[name] = (advance, 0)
        if "vmtx" in self.font:
            self.font["vmtx"][name] = (EM, 0)

    def draw(self, ch, name, reading):
        """the character with its ruby above, squeezed into its width (ruby_layout.py takes the two apart again)"""
        g, ruby, over = self.cmap[ord(ch)], kana(reading), span(reading)
        w, n = self.hmtx[g][0], len(ruby)
        room = w * over
        k = min(RUBY, room / (max(n, 1) * EM))
        step = max(k * EM, room / n) if n > 1 else k * EM
        if over > 1:
            step = min(step, 1.6 * k * EM)  # もず on 百舌鳥 stays one word in the middle
        x0 = (room - (step * (n - 1) + k * EM)) / 2
        pen = TTGlyphPen(self.outlines)
        pen.addComponent(g, (1, 0, 0, 1, 0, 0))
        for i, c in enumerate(ruby):
            pen.addComponent(self.cmap[ord(c)], (k, 0, 0, RUBY, round(x0 + i * step), RUBY_Y))
        self.add(name, pen.glyph(), w)
        self.names[name] = reading

    def first(self, c):
        return f"{u(c)}.def" if c in self.inv else self.cmap[ord(c)]

    def variants(self, c):
        """every glyph that may stand for this character"""
        if c in DIGITS:
            return [self.cmap[ord(c)]] + self.digits[c]
        v = [self.first(c)] + [f"{u(c)}.r{i}" for i in range(1, len(self.inv.get(c, [])))]
        return v + [f"{u(c)}.keep"] * (f"{u(c)}.keep" in self.names)

    def bare(self, k):
        i = self.inv[k].index(BARE)
        return f"{u(k)}.r{i}" if i else f"{u(k)}.def"


def number_lookups(g, fea):
    """EXPAND, BACK, FWD and the rules of OUT; writes what must stand before the feature to fea, returns (passes, rules of OUT)"""
    fea.append("lookup EXPAND useExtension {")
    for ch in map(chr, sorted(g.cmap)):
        fea.append(f"  sub {g.first(ch)} by {g.first(ch)} {fsym(ch)} {cell('B', nm.back0(ch))};")
    fea.append("} EXPAND;")
    sym = lambda c: ("sym", fsym(c))  # noqa: E731  what a cell of the F track holds before the machine speaks
    B = Track("B", lambda v: cell("B", v)).add(nm.B_ALL)
    F = Track("F", lambda v: v[1] if isinstance(v, tuple) and v[0] == "sym" else cell("F", v)).add([sym(c) for c in DIGITS + nm.COUNTERS + "x"] + nm.F_DIGIT + nm.F_COUNTER)
    by_sym = {}
    for ch in DIGITS + nm.COUNTERS:
        by_sym.setdefault(sym(ch), ch)
    after_digit = set(nm.F_DIGIT)

    def back(own, nxt):
        new = nm.back("0" if own == nm.back0("0") else "1", nxt)
        return None if new == own else new

    passes = [
        Reverse("BACK", Step(B, [nm.back0("0"), nm.back0("1")], [Read(B, 1, nm.B_ALL)], back)),
        Sweep("FWD", [F, B], [
            Step(F, [s for s, c in by_sym.items() if c in DIGITS], [Read(F, 1, F.values[:], optional=True), Read(B, 0, nm.B_DIGIT + ["OV"])],
                 lambda own, prev, b: nm.fwd(prev if prev in after_digit else None, by_sym[own], b)),
            Step(F, [s for s, c in by_sym.items() if c in nm.COUNTERS], [Read(F, 1, nm.F_DIGIT)], lambda own, prev: nm.fwd(prev, by_sym[own], None)),
        ]),
    ]  # fmt: skip
    passes = [p.fea() for p in passes]
    fea += [line for before, _ in passes for line in before]

    out, single = [], []

    def becomes(src, dst):
        single.append(f"lookup RD_{len(single)} useExtension {{ sub {src} by {dst}; }} RD_{len(single)};")
        return f"RD_{len(single) - 1}"

    said = 0
    for ch in DIGITS:  # a digit shows no ruby (it would open gaps between the digits), but takes a glyph of its own once it is read
        table = defaultdict(lambda: defaultdict(set))
        for f, b in itertools.product(nm.F_DIGIT, nm.B_DIGIT + ["OV"]):
            if b == "OV" or b[2] == (ch == "0"):
                r = nm.read_digit(ch, f, b)
                if r:
                    table[r][f].add(cell("B", b))
        own = g.cmap[ord(ch)]
        for _, by_f in sorted(table.items()):
            pen = TTGlyphPen(g.outlines)
            pen.addComponent(own, (1, 0, 0, 1, 0, 0))
            g.add(f"{own}.r{said}", pen.glyph(), g.hmtx[own][0])
            g.digits[ch].append(f"{own}.r{said}")
            lk = becomes(own, f"{own}.r{said}")
            said += 1
            for bs, fs in group((f, frozenset(bs)) for f, bs in by_f.items()).items():
                out.append(f"  sub {own}' lookup {lk} {cls(cell('F', f) for f in fs)} {cls(bs)};")
    for ch in nm.COUNTERS:
        for r, fs in sorted(group((f, nm.read_counter(ch, f)) for f in nm.F_COUNTER).items()):
            i = g.inv[ch].index(r)
            lk = becomes(f"{u(ch)}.def", f"{u(ch)}.keep" if i == 0 else f"{u(ch)}.r{i}")
            out.append(f"  sub {u(ch)}.def' lookup {lk} {cls(cell('F', f) for f in fs)};")
    fea += single
    return [body for _, body in passes], out


def word_lookups(g, rules, fea):
    """READINGS1, READINGS2"""
    fea.append("@HAN_ALL = [" + " ".join(v for c in map(chr, g.cmap) if is_han(c) for v in g.variants(c)) + "];")
    for i in range(max(len(rs) for rs in g.inv.values())):  # lookup Ri: reading i of any kanji
        to = [(k, f"{u(k)}.keep" if i == 0 else f"{u(k)}.r{i}") for k in g.inv if i < len(g.inv[k])]
        fea.append(f"lookup R{i} useExtension {{ {' '.join(f'sub {u(k)}.def by {v};' for k, v in to if v in g.names)} }} R{i};")
    specific, wide, skipped = [], defaultdict(list), 0
    for k, readings in g.inv.items():
        for t, left, right, r in sorted(rules[k][1], key=lambda r: -r[0]):
            if r not in readings or any(c != ANY and ord(c) not in g.cmap for c in left + right):
                skipped += 1
            elif ANY in left + right:  # one rule for all kanji that take their reading of the same number in this context
                wide[t, left, right, readings.index(r)].append(f"{u(k)}.def")
            else:
                ctx = lambda s: " ".join("[" + " ".join(g.variants(c)) + "]" for c in s)  # noqa: E731
                specific.append(f"  sub {ctx(left)} {u(k)}.def' lookup R{readings.index(r)} {ctx(right)};")
    n = len(specific), sum(map(len, wide.values())), skipped
    any_kanji = lambda s: " ".join(["@HAN_ALL"] * len(s))  # noqa: E731
    wide = [f"  sub {any_kanji(left)} {cls(ks)}' lookup R{i} {any_kanji(right)};" for (t, left, right, i), ks in sorted(wide.items(), key=lambda kv: -kv[0][0])]
    # one lookup per kind of rule, cut into subtables: the first subtable that fits wins, and the shaper walks the text once per lookup
    out = []
    for j, rows in enumerate((specific, wide), 1):
        parts = ["\n".join(rows[at : at + CHUNK]) for at in range(0, len(rows), CHUNK)]
        out.append(f"  lookup READINGS{j} useExtension {{ lookupflag IgnoreMarks;\n" + "\n  subtable;\n".join(parts) + f"\n  }} READINGS{j};")
    return out, n


def neighbour_lookups(g, fea):
    """SPREAD, PAIR"""
    lead = defaultdict(list)  # number of kanji -> glyphs whose ruby lies over that many
    for v, r in g.names.items():
        if span(r) > 1:
            lead[span(r)].append(v)
    fea.append("lookup MUTE useExtension {\n" + "\n".join(f"  sub {v} by {g.plain[g.owner[v]]};" for v, r in g.names.items() if r != "~") + "\n} MUTE;")
    fea.append("lookup ALONE useExtension {\n" + "\n".join(f"  sub {v} by {g.bare(g.owner[v])};" for vs in lead.values() for v in vs) + "\n} ALONE;")
    han = cls(sorted(set(g.names) | set(g.plain.values())))
    fea.append(f"@UNDER = {han};")
    spread = [f"  sub {cls(vs)}' {' '.join(['@UNDER' + chr(39) + ' lookup MUTE'] * (n - 1))};" for n, vs in sorted(lead.items(), reverse=True)]
    spread.append(f"  sub {cls(v for vs in lead.values() for v in vs)}' lookup ALONE;")

    ruby = [v for v, r in g.names.items() if kana(r)]
    fea.append("lookup UNRUBY useExtension {\n" + "\n".join(f"  sub {v} by {g.bare(g.owner[v])};" for v in ruby) + "\n} UNRUBY;")
    fea.append(f"@P_HAN = {han};\n@P_RUBY = {cls(ruby)};")
    fea.append(f"@P_BARE = {cls([v for v, r in g.names.items() if r == BARE] + [v for k, v in g.plain.items() if k not in g.inv])};")
    return ["  lookup SPREAD useExtension { lookupflag IgnoreMarks;\n" + "\n".join(spread) + "\n  } SPREAD;", """  lookup PAIR useExtension { lookupflag IgnoreMarks;
  ignore sub @P_HAN @P_RUBY' @P_HAN, @P_RUBY' @P_HAN @P_HAN, @P_HAN @P_HAN @P_RUBY';
  sub @P_RUBY' lookup UNRUBY @P_BARE;
  sub @P_BARE @P_RUBY' lookup UNRUBY;
  } PAIR;"""]


def main(base_path, rules_path, numbers_path, out):
    t0 = time.time()
    rules = json.load(open(rules_path, encoding="utf-8"))
    nm.setup(json.load(open(numbers_path, encoding="utf-8")))
    font = TTFont(base_path)
    g = Glyphs(font, rules)
    cells = [cell("B", s) for s in nm.B_ALL] + [cell("F", s) for s in nm.F_DIGIT + nm.F_COUNTER] + sorted({fsym(c) for c in DIGITS + nm.COUNTERS + "x"})
    for c in cells:
        g.add(c, TTGlyphPen(None).glyph(), 0)

    fea = ["languagesystem DFLT dflt; languagesystem hani dflt; languagesystem kana dflt; languagesystem latn dflt;"]
    passes, out_rules = number_lookups(g, fea)
    words, (n_specific, n_wide, skipped) = word_lookups(g, rules, fea)
    digits = [v for vs in g.digits.values() for v in vs]
    fea.append(f"table GDEF {{ GlyphClassDef {cls(g.base + list(g.names) + digits)}, , {cls(cells)}, ; }} GDEF;")
    last = neighbour_lookups(g, fea)
    fea += ["feature rclt {\n  lookup EXPAND;", *passes, "  lookup OUT useExtension { lookupflag 0;\n" + "\n".join(out_rules) + "\n  } OUT;", *words, *last, "} rclt;"]
    with open(out + ".fea", "w") as f:
        f.write("\n".join(fea))

    font.tables.pop("GSUB", None)
    addOpenTypeFeaturesFromString(font, "\n".join(fea))
    for v in [*g.names, *digits]:  # the left bearing must be the outline's own left edge, or renderers shift the glyph
        g.glyf[v].recalcBounds(g.glyf)
        g.hmtx[v] = (g.hmtx[v][0], g.glyf[v].xMin)
    font["hhea"].ascent = font["OS/2"].sTypoAscender = font["OS/2"].usWinAscent = ASCENT
    for n in font["name"].names:
        if n.nameID in (1, 3, 4, 6):
            n.string = "FuriganaCombined"
    font["name"].names = [n for n in font["name"].names if n.nameID != 16]
    font.save(out)
    json.dump({"names": g.names | {g.plain[k]: "~" for k in g.inv}}, open(out + ".names.json", "w", encoding="utf-8"), ensure_ascii=False)
    lookups = font["GSUB"].table.LookupList.Lookup
    print(f"font: {len(g.inv)} kanji, {len(g.names)} glyphs with readings, {len(font.getGlyphOrder())} glyphs (at most 65,535); {n_specific} word rules and {n_wide} any-kanji rules, "
          f"{skipped} skipped (characters the base font lacks); {len(lookups)} lookups, {sum(len(lk.SubTable) for lk in lookups)} subtables; {os.path.getsize(out)} bytes; {time.time() - t0:.0f}s")  # fmt: skip


if __name__ == "__main__":
    main(*sys.argv[1:])
