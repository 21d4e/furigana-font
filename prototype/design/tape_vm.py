"""Throwaway: a finite-state machine that keeps its state on an invisible tape, not on the visible glyphs.

Every character gets two zero-width "cells" after it (one multiple substitution). Each pass is one
GSUB lookup that ignores the visible glyphs and rewrites one track of cells:
  BACK  right to left (reverse chaining): how many digits follow, are they all zero, which counter ends the number
  FWD   left to right, reads BACK's cells: what was pronounced last, has this 4-digit group a non-zero digit
  OUT   picks the ruby glyph of each digit and counter from its own two cells
The machine reads numbers aloud: 12345本 -> いちまん にせん さんびゃく よんじゅう ご ほん.

usage: tape_vm.py base.ttf out.ttf [check]
"""

import itertools
import json
import random
import sys
from collections import defaultdict

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools import subset

DIGITS, COUNTERS = "0123456789", "本円年人"
OTHER = "山と、。 aの"
N = ["", "いち", "に", "さん", "よん", "ご", "ろく", "なな", "はち", "きゅう"]
UNIT = ["", "まん", "おく"]
MAXP = 12  # digits the machine can read (up to 999,999,999,999)

# ---------------------------------------------------------------- the machine, as plain functions


def back0(ch):
    """State of a cell when nothing useful follows it. Written by the expansion itself."""
    if ch in DIGITS:
        return (0, True, ch == "0", "")
    return ("C", ch) if ch in COUNTERS else "X"


def back(ch, nxt):
    """(digits to the right, all of them zero, this digit is zero, counter after the number)"""
    if ch not in DIGITS or nxt == "X":
        return back0(ch)
    if nxt[0] == "C":
        return (0, True, ch == "0", nxt[1])
    if nxt == "OV" or nxt[0] + 1 >= MAXP:
        return "OV"
    p, zr, s, t = nxt
    return (p + 1, zr and s, ch == "0", t)


def fwd(prev, ch, b):
    """(group has a non-zero digit, last thing pronounced, nothing was pronounced before this digit)"""
    number = isinstance(prev, tuple) and prev[0] != "C"
    if ch in COUNTERS:
        if prev == "OVF":
            return ("C", "OVF", False)
        return ("C", prev[1], prev[2]) if number else None  # None: the cell keeps its symbol
    if ch not in DIGITS:
        return None
    if b == "OV" or prev == "OVF":
        return "OVF"
    gz, last = (prev[0], prev[1]) if number else (False, None)
    pm, g, d = b[0] % 4, b[0] // 4, int(ch)
    gz = (gz and pm != 3) or d != 0
    lead = last is None
    if d:
        last = "十百千"[pm - 1] if pm else (ch if g == 0 else "万億"[g - 1])
    elif pm == 0 and g and gz:
        last = "万億"[g - 1]
    return (gz, last, lead)


def read_digit(ch, f, b):
    if f == "OVF" or b == "OV":
        return ""
    (p, zr, _, t), (gz, last, lead), d = b, f, int(ch)
    pm, g = p % 4, p // 4
    if d == 0:
        if pm == 0 and g and gz:
            return UNIT[g]
        return "ゼロ" if p == 0 and last is None else ""
    if pm == 3:
        r = {1: "いっせん" if g else "せん", 3: "さんぜん", 8: "はっせん"}.get(d, N[d] + "せん")
    elif pm == 2:
        r = {1: "ひゃく", 3: "さんびゃく", 6: "ろっぴゃく", 8: "はっぴゃく"}.get(d, N[d] + "ひゃく")
    elif pm == 1:
        r = (N[d] if d > 1 else "") + "じゅう"
    else:
        r = N[d]
    if zr and g == 0 and t:
        if t == "本":
            r = {0: {1: "いっ", 6: "ろっ", 8: "はっ"}.get(d, r), 1: r[:-1] + "っ", 2: r[:-1] + "っ", 3: r}[pm]
        elif pm == 0 and d == 4:
            r = "よ"
        elif pm == 0 and t == "人" and lead and d in (1, 2):
            r = "ひと" if d == 1 else "ふた"
    return r + (UNIT[g] if pm == 0 else "")


def read_counter(ch, f):
    if not (isinstance(f, tuple) and f[0] == "C"):
        return ""
    _, last, lead = f
    if ch == "本":
        return "ぽん" if last in ("1", "6", "8", "十", "百") else "ぼん" if last in ("3", "千", "万") else "ほん"
    if ch == "人":
        return "り" if last in ("1", "2") and lead else "にん"
    return {"円": "えん", "年": "ねん"}[ch]


def run(text):
    """Reference: ruby of every character, computed with the three passes."""
    b = [None] * len(text)
    for i in range(len(text) - 1, -1, -1):
        b[i] = back(text[i], b[i + 1] if i + 1 < len(text) else "X")
    f, out, prev = [], [], None
    for i, ch in enumerate(text):
        prev = fwd(prev, ch, b[i])
        f.append(prev)
        out.append(read_digit(ch, prev, b[i]) if ch in DIGITS else read_counter(ch, prev) if ch in COUNTERS else "")
    return out


def say(n, counter=""):
    """Independent check, written by value and without states: the whole number as one string."""
    if n == 0:
        s, last = "ゼロ", None
    else:
        s = ""
        for g in (2, 1, 0):
            v = n // 10 ** (4 * g) % 10000
            if not v:
                continue
            th, h, t, o = v // 1000, v // 100 % 10, v // 10 % 10, v % 10
            if th:
                s += {1: "いっせん" if g else "せん", 3: "さんぜん", 8: "はっせん"}.get(th, N[th] + "せん")
            if h:
                s += {1: "ひゃく", 3: "さんびゃく", 6: "ろっぴゃく", 8: "はっぴゃく"}.get(h, N[h] + "ひゃく")
            if t:
                s += (N[t] if t > 1 else "") + "じゅう"
            s += N[o] + UNIT[g]
        last = (str(n % 10) if n % 10 else "十" if n % 100 else "百" if n % 1000 else "千" if n % 10000
                else "万" if n % 10**8 else "億")  # fmt: skip
    if counter == "本":
        if last in ("1", "6", "8"):
            s = s[: -len(N[int(last)])] + N[int(last)][0] + "っ"
        elif last in ("十", "百"):
            s = s[:-1] + "っ"
        return s + ("ぽん" if last in ("1", "6", "8", "十", "百") else "ぼん" if last in ("3", "千", "万") else "ほん")
    if counter and n % 10 == 4:
        s = s[:-2] + "よ"
    if counter == "人":
        return {1: "ひとり", 2: "ふたり"}.get(n, s + "にん")
    return s + {"": "", "円": "えん", "年": "ねん"}[counter]


# ---------------------------------------------------------------- reachable states and glyph names

B_DIGIT = sorted({(p, zr, s, t) for p in range(MAXP) for zr in (True, False) for s in (True, False)
                  for t in [""] + list(COUNTERS) if p or zr})  # fmt: skip
B_ALL = B_DIGIT + ["OV", "X"] + [("C", c) for c in COUNTERS]
LASTS = [None, *"123456789十百千万億"]
F_DIGIT = [(gz, last, lead) for gz in (True, False) for last in LASTS for lead in (True, False)] + ["OVF"]
F_COUNTER = [("C", last, lead) for last in LASTS + ["OVF"] for lead in (True, False)]


def nm(track, state):
    return f"t{track}." + json.dumps(state, ensure_ascii=True).translate(
        {ord(a): b for a, b in zip('[], "\\', ["", "", "_", "", "", "u"])})  # fmt: skip


def fsym(ch):
    return f"tF.sym.u{ord(ch):04X}" if ch in DIGITS + COUNTERS else "tF.sym.X"


def cls(names):
    return "[" + " ".join(sorted(names)) + "]"


def group(pairs):
    """{key: value} -> {value: [keys]}"""
    g = defaultdict(list)
    for k, v in pairs:
        g[v].append(k)
    return g


# ---------------------------------------------------------------- build

if __name__ == "__main__":
    base_path, out_path = sys.argv[1:3]
    opts = subset.Options()
    opts.layout_features, opts.glyph_names, opts.notdef_outline = [], True, True
    font = TTFont(base_path)
    sub = subset.Subsetter(opts)
    kana = set("".join(N + UNIT) + "ゼロせんぜひゃくびぴじゅうっよとふたぽぼほえねにり")
    sub.populate(text=DIGITS + COUNTERS + OTHER + "".join(kana))
    sub.subset(font)
    cmap = dict(font.getBestCmap())
    glyf, hmtx, GS = font["glyf"], font["hmtx"], font.getGlyphSet()
    base_glyphs = list(font.getGlyphOrder())

    def add(name, glyph, adv):
        glyf[name] = glyph
        hmtx[name] = (adv, 0)
        if "vmtx" in font:
            font["vmtx"][name] = (1000, 0)

    cells = [nm("B", s) for s in B_ALL] + [nm("F", s) for s in F_DIGIT + F_COUNTER]
    cells += sorted({fsym(c) for c in DIGITS + COUNTERS + "x"})
    for c in cells:
        add(c, TTGlyphPen(None).glyph(), 0)

    ruby_of, K = {}, 0.34  # glyph name -> ruby string

    def ruby_glyph(ch, ruby):
        name = f"{cmap[ord(ch)]}.r{len(ruby_of)}"
        w = hmtx[cmap[ord(ch)]][0]
        adv = max(w, round(len(ruby) * 1000 * K) + 40)
        adv = -(-adv // 100) * 100 + len(ruby_of)  # unique advance: a page can tell the reading from the width alone
        pen = TTGlyphPen(GS)
        pen.addComponent(cmap[ord(ch)], (1, 0, 0, 1, (adv - w) // 2, 0))
        x0 = (adv - len(ruby) * 1000 * K) / 2
        for i, k in enumerate(ruby):
            pen.addComponent(cmap[ord(k)], (K, 0, 0, K, round(x0 + i * 1000 * K), 900))
        add(name, pen.glyph(), adv)
        ruby_of[name] = ruby
        return name

    fea = ["languagesystem DFLT dflt; languagesystem hani dflt; languagesystem kana dflt; languagesystem latn dflt;"]
    # 1. tape: every character is followed by an F cell (its symbol) and a B cell (its state if nothing follows)
    fea.append("lookup EXPAND {")
    for cp, g in sorted(cmap.items()):
        fea.append(f"  sub {g} by {g} {fsym(chr(cp))} {nm('B', back0(chr(cp)))};")
    fea.append("} EXPAND;")

    # 2. BACK: one reverse rule per (cell, state of the cell to its right)
    back_rules = []
    for ch, start in (("0", back0("0")), ("1", back0("1"))):
        for target, nxts in group((n, back(ch, n)) for n in B_ALL).items():
            if target != start:
                back_rules.append(f"  rsub {nm('B', start)}' {cls(nm('B', n) for n in nxts)} by {nm('B', target)};")

    # 3. FWD: default rule (start of a number) after the rules that look at the previous F cell
    b_class = group((b, "OV" if b == "OV" else b[0]) for b in B_DIGIT + ["OV"])
    to, fwd_rules, fwd_defaults = set(), [], []
    ball = cls(nm("B", b) for b in B_ALL)
    for (key, bs), ch in itertools.product(b_class.items(), DIGITS):
        rep, look = bs[0], cls(nm("B", b) for b in bs)
        default = fwd(None, ch, rep)
        fwd_defaults.append(f"  sub {fsym(ch)}' lookup TO_{nm('F', default)} {look};")
        to.add(default)
        for target, prevs in group((p, fwd(p, ch, rep)) for p in F_DIGIT).items():
            if target != default:
                fwd_rules.append(f"  sub {cls(nm('F', p) for p in prevs)} {ball} {fsym(ch)}' lookup TO_{nm('F', target)} {look};")
                to.add(target)
    for ch in COUNTERS:
        for target, prevs in group((p, fwd(p, ch, None)) for p in F_DIGIT).items():
            fwd_rules.append(f"  sub {cls(nm('F', p) for p in prevs)} {ball} {fsym(ch)}' lookup TO_{nm('F', target)};")
            to.add(target)
    syms = cls(fsym(c) for c in DIGITS + COUNTERS)
    for t in sorted(to, key=str):
        fea.append(f"lookup TO_{nm('F', t)} {{ sub {syms} by {nm('F', t)}; }} TO_{nm('F', t)};")

    # 4. OUT: reading of a character from its own cells
    out_rules, rd = [], []

    def reading_lookup(ch, ruby):
        g = ruby_glyph(ch, ruby)
        rd.append(f"lookup RD_{len(rd)} {{ sub {cmap[ord(ch)]} by {g}; }} RD_{len(rd)};")
        return f"RD_{len(rd) - 1}"

    for ch in DIGITS:
        table = defaultdict(lambda: defaultdict(set))  # ruby -> f -> {b}
        for f, b in itertools.product(F_DIGIT, B_DIGIT + ["OV"]):
            if b == "OV" or b[2] == (ch == "0"):
                r = read_digit(ch, f, b)
                if r:
                    table[r][f].add(nm("B", b))
        for ruby, by_f in sorted(table.items()):
            lk = reading_lookup(ch, ruby)
            for bset, fs in group((f, frozenset(bs)) for f, bs in by_f.items()).items():
                out_rules.append(f"  sub {cmap[ord(ch)]}' lookup {lk} {cls(nm('F', f) for f in fs)} {cls(bset)};")
    for ch in COUNTERS:
        for ruby, fs in sorted(group((f, read_counter(ch, f)) for f in F_COUNTER).items()):
            out_rules.append(f"  sub {cmap[ord(ch)]}' lookup {reading_lookup(ch, ruby)} {cls(nm('F', f) for f in fs)};")
    fea += rd

    tape_b = cls(nm("B", s) for s in B_ALL)
    bases = cls(base_glyphs + list(ruby_of))
    fea.append(f"@TAPE_B = {tape_b};")
    fea.append(f"table GDEF {{ GlyphClassDef {bases}, , {cls(cells)}, ; }} GDEF;")
    fea.append("feature rclt {\n  lookup EXPAND;")
    fea.append("  lookup BACK { lookupflag IgnoreBaseGlyphs UseMarkFilteringSet @TAPE_B;\n" + "\n".join(back_rules) + "\n  } BACK;")
    fea.append("  lookup FWD { lookupflag IgnoreBaseGlyphs;\n" + "\n".join(fwd_rules + fwd_defaults) + "\n  } FWD;")
    fea.append("  lookup OUT { lookupflag 0;\n" + "\n".join(out_rules) + "\n  } OUT;\n} rclt;")
    open(out_path + ".fea", "w").write("\n".join(fea))
    font.tables.pop("GSUB", None)
    addOpenTypeFeaturesFromString(font, "\n".join(fea))
    font["hhea"].ascent = font["OS/2"].usWinAscent = font["OS/2"].sTypoAscender = 1300
    for n in font["name"].names:
        if n.nameID in (1, 3, 4, 6):
            n.string = "TapeVM"
    font["name"].names = [n for n in font["name"].names if n.nameID != 16]
    font.save(out_path)
    json.dump(ruby_of, open(out_path + ".ruby.json", "w"), ensure_ascii=False)
    sizes = {t: len(font.getTableData(t)) for t in ("GSUB", "GDEF")}
    print(f"cells: {len(cells)} glyphs ({len(B_ALL)} back states, {len(F_DIGIT) + len(F_COUNTER)} forward states)")
    print(f"reading glyphs: {len(ruby_of)}; rules: back {len(back_rules)}, forward {len(fwd_rules) + len(fwd_defaults)}, out {len(out_rules)}")
    print(f"GSUB {sizes['GSUB']} bytes, GDEF {sizes['GDEF']} bytes, glyphs {len(font.getGlyphOrder())}")

    if len(sys.argv) > 3:
        import uharfbuzz as hb

        hbfont = hb.Font(hb.Face(hb.Blob.from_file_path(out_path)))

        def shape(text):
            buf = hb.Buffer()
            buf.add_str(text)
            buf.guess_segment_properties()
            hb.shape(hbfont, buf)
            per = defaultdict(str)
            for info in buf.glyph_infos:
                per[info.cluster] += ruby_of.get(hbfont.glyph_to_string(info.codepoint), "")
            return [per[i] for i in range(len(text))], sum(p.x_advance for p in buf.glyph_positions)

        rnd = random.Random(1)
        # (a) font == the three passes, on arbitrary strings (leading zeros, overflow, several numbers in a row)
        alphabet = DIGITS * 3 + COUNTERS + OTHER
        tests = ["".join(rnd.choice(alphabet) for _ in range(rnd.randint(1, 40))) for _ in range(20000)]
        bad = [(t, shape(t)[0], run(t)) for t in tests if shape(t)[0] != run(t)]
        print(f"font == passes: {len(tests) - len(bad)}/{len(tests)} strings", bad[:2])
        # (b) font == number read by value, with and without a counter
        nums = list(range(0, 2000)) + [rnd.randrange(10**k) for k in range(1, 13) for _ in range(1500)]
        nums += [d * 10**k for d in range(1, 10) for k in range(12)]
        cases = [(n, c) for n in nums for c in [""] + list(COUNTERS)]
        bad = [(n, c, "".join(shape(f"{n}{c}")[0]), say(n, c)) for n, c in cases if "".join(shape(f"{n}{c}")[0]) != say(n, c)]
        print(f"font == number by value: {len(cases) - len(bad)}/{len(cases)} numbers", bad[:5])
        samples = ["12345本", "1本と6本と3本、10本。", "100本 1000本 10000本", "2026年 4円 14人 1人 2人 12人", "30000000円 100000000", "0 007 1234567890123"]
        picked = rnd.sample(cases, 300)
        texts = [(t, "見本") for t in samples] + [(f"{n}{c}", "行頭") for n, c in picked]
        texts += [(f"{a}{n}{c}{z}", k) for n, c in picked[:60] for a, z, k in (("山", "", "漢字のあと"), ("の", "。", "仮名のあと"), ("山、", "と", "漢字と読点のあと"))]
        advances = {hmtx[g][0]: r for g, r in ruby_of.items()}
        assert len(advances) == len(ruby_of) and not set(advances) & {hmtx[g][0] for g in base_glyphs}
        json.dump({"advances": advances, "tests": [[t, shape(t)[0], k] for t, k in texts]}, open(out_path + ".expect.json", "w"), ensure_ascii=False)
        for t in samples:
            print(" ", t, "->", " ".join(r or "·" for r in shape(t)[0]))
