"""Reads the numbers in a text aloud, so that the kanji after a number gets the right reading: 3本 さんぼん, 1人 ひとり, 12345本.

The machine keeps its state in two invisible cells after every character (machine.py). Each pass is one GSUB lookup:
  BACK  right to left: how many digits follow, are they all zero, which kind of counter ends the number
  FWD   left to right, reads BACK's cells: what was pronounced last, has this group of four digits a non-zero digit
  OUT   picks the reading of the counter from its own two cells (make_font.py)

What is learned from the teacher's readings of "digits + next character":
  class_of   next character -> class; characters whose effect on the number is the same share a class (本 杯 匹 ...)
  digit      (last pronounced digit, its place, is it the only thing pronounced, class) -> how that digit is read
  counter    (kanji, last thing pronounced, is it the only thing pronounced) -> how the kanji is read

usage:  number_machine.py labelled.jsonl table.json     learn from the first 130,000 sentences, test on the next 20,000
        as a module: setup(table) before anything else
"""

import json
import sys
import unicodedata
from collections import Counter, defaultdict

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/common")
from rules import SENTENCES, is_han

DIGITS = "0123456789"
N = ["", "いち", "に", "さん", "よん", "ご", "ろく", "なな", "はち", "きゅう"]
UNIT = ["", "まん", "おく"]
MAXP = 12
EMPTY = {"class_of": {}, "digit": {}, "counter": {}, "counter_default": {}}


def setup(table):
    global T, CLASS_OF, CLASSES, COUNTERS, B_DIGIT, B_ALL, LASTS, F_DIGIT, F_COUNTER
    T = table
    CLASS_OF = T["class_of"]
    CLASSES = sorted(set(CLASS_OF.values()))
    COUNTERS = "".join(c for c in CLASS_OF if c in T["counter_default"])  # the ones the machine gives a reading
    B_DIGIT = sorted({(p, zr, s, t) for p in range(MAXP) for zr in (True, False) for s in (True, False) for t in [""] + CLASSES if p or zr})
    B_ALL = B_DIGIT + ["OV", "X"] + [("C", k) for k in CLASSES]
    LASTS = [None, *"123456789", *(u + d for u in "十百千" for d in "123456789"), "万", "億"]
    F_DIGIT = [(gz, last, solo) for gz in (True, False) for last in LASTS for solo in (True, False)] + ["OVF"]
    F_COUNTER = [("C", last, solo) for last in LASTS for solo in (True, False)] + [("C", "OVF", False)]


def group(pairs):
    """[(key, value)] -> {value: [keys]}"""
    g = defaultdict(list)
    for k, v in pairs:
        g[v].append(k)
    return g


def cell(track, state):
    """name of the glyph that holds this state"""
    return f"t{track}." + json.dumps(state, ensure_ascii=True).translate({ord(a): b for a, b in zip('[], "\\', ["", "", "_", "", "", "u"])})


def fsym(ch):
    return f"tF.sym.u{ord(ch):04X}" if ch in DIGITS else "tF.sym.K" if ch in COUNTERS else "tF.sym.X"


def back0(ch):
    if ch in DIGITS:
        return (0, True, ch == "0", "")
    return ("C", CLASS_OF[ch]) if ch in CLASS_OF else "X"


def back(ch, nxt):
    """(digits to the right, all of them zero, this digit is zero, class of what follows the number)"""
    if ch not in DIGITS or nxt == "X":
        return back0(ch)
    if nxt[0] == "C":
        return (0, True, ch == "0", nxt[1])
    if nxt == "OV" or nxt[0] + 1 >= MAXP:
        return "OV"
    p, zr, s, t = nxt
    return (p + 1, zr and s, ch == "0", t)


def fwd(prev, ch, b):
    """(group has a non-zero digit, last thing pronounced, it is the only thing pronounced so far)"""
    number = isinstance(prev, tuple) and prev[0] != "C"
    if ch in COUNTERS:
        if prev == "OVF":
            return ("C", "OVF", False)
        return ("C", prev[1], prev[2]) if number else None
    if ch not in DIGITS:
        return None
    if b == "OV" or prev == "OVF":
        return "OVF"
    gz, last, solo = prev if number else (False, None, True)
    pm, g, d = b[0] % 4, b[0] // 4, int(ch)
    gz = (gz and pm != 3) or d != 0
    if d:
        solo = last is None
        last = "十百千"[pm - 1] + ch if pm else (ch if g == 0 else "万億"[g - 1])
    elif pm == 0 and g and gz:
        last = "万億"[g - 1]
    return (gz, last, solo)


def plain(d, pm, g):
    if pm == 3:
        return {1: "いっせん" if g else "せん", 3: "さんぜん", 8: "はっせん"}.get(d, N[d] + "せん")
    if pm == 2:
        return {1: "ひゃく", 3: "さんびゃく", 6: "ろっぴゃく", 8: "はっぴゃく"}.get(d, N[d] + "ひゃく")
    return (N[d] if d > 1 else "") + "じゅう" if pm == 1 else N[d]


def read_digit(ch, f, b):
    if f == "OVF" or b == "OV":
        return ""
    (p, zr, _, t), (gz, last, solo), d = b, f, int(ch)
    pm, g = p % 4, p // 4
    if d == 0:
        if pm == 0 and g and gz:
            return UNIT[g]
        return T["digit"].get(f"0|0|1|{t}", "ゼロ") if p == 0 and last is None else ""
    r = plain(d, pm, g)
    if zr and g == 0:  # the last thing pronounced: its form depends on what follows the number
        r = T["digit"].get(f"{d}|{pm}|{int(solo)}|{t}", r)
    return r + (UNIT[g] if pm == 0 else "")


def read_counter(ch, f):
    if not (isinstance(f, tuple) and f[0] == "C"):
        return ""
    return T["counter"].get(f"{ch}|{f[1]}|{int(f[2])}") or T["counter_default"].get(ch, "")


def states(text):
    b = [None] * len(text)
    for i in range(len(text) - 1, -1, -1):
        b[i] = back(text[i], b[i + 1] if i + 1 < len(text) else "X")
    f, prev = [], None
    for i, ch in enumerate(text):
        prev = fwd(prev, ch, b[i])
        f.append(prev)
    return b, f


def run(text):
    b, f = states(text)
    return [read_digit(c, f[i], b[i]) if c in DIGITS else read_counter(c, f[i]) if c in COUNTERS else "" for i, c in enumerate(text)]


setup(EMPTY)

if __name__ == "__main__":
    path, out = sys.argv[1:3]

    def instances(skip, limit):
        for n, line in enumerate(open(path, encoding="utf-8")):
            if n < skip or n >= skip + limit:
                continue
            s = [seg[:2] for seg in json.loads(line)["s"]]  # newer files add a word-start flag
            text, pos = "".join(b for b, _ in s), 0
            for i, (b, r) in enumerate(s):
                if b.isascii() and b.isdigit() and (len(b) == 1 or b[0] != "0") and len(b) <= MAXP:
                    nxt = s[i + 1] if i + 1 < len(s) else ("", "")
                    yield {"digits": b, "R": unicodedata.normalize("NFKC", r).replace(" ", ""), "c": nxt[0][:1], "r": nxt[1] if len(nxt[0]) == 1 else None, "text": text, "at": pos}
                pos += len(b)

    def analyse(x):
        """key of the last pronounced digit, the form the teacher gave it, and the forward state a counter would see"""
        digits = x["digits"]
        b, f = states(digits)
        own = [read_digit(c, f[i], b[i]) for i, c in enumerate(digits)]
        j = max((i for i, c in enumerate(digits) if c != "0"), default=0)
        p = len(digits) - 1 - j
        prefix = "".join(own[:j])
        if p >= 4 or not x["R"].startswith(prefix):
            return None, None, f[-1]
        solo = f[j][2] if digits[j] != "0" else True
        return (int(digits[j]), p % 4, int(solo)), x["R"][len(prefix):], f[-1]

    setup(EMPTY)
    train, test = list(instances(0, SENTENCES)), list(instances(SENTENCES, 20000))
    forms, readings, seen, unaligned = defaultdict(lambda: defaultdict(Counter)), defaultdict(Counter), Counter(), 0
    for x in train:
        key, form, f = analyse(x)
        seen[x["c"]] += 1
        if key is None:
            unaligned += 1
            continue
        forms[x["c"]][key][form] += 1
        if x["r"] is not None and is_han(x["c"]):
            readings[x["c"], f[1], int(f[2])][x["r"]] += 1
            readings[x["c"]][x["r"]] += 1
    cands = [c for c, n in seen.most_common() if n >= 5 and c and not c.isspace() and c not in DIGITS]
    best = lambda c: {k: v.most_common(1)[0][0] for k, v in forms[c].items()}  # noqa: E731
    classes = []  # [members, {key: form}]
    for c in cands:
        m = best(c)
        for members, table in classes:
            shared = m.keys() & table.keys()
            if shared and all(m[k] == table[k] for k in shared):
                members.append(c)
                table.update(m)
                break
        else:
            classes.append([[c], m])
    rest = defaultdict(Counter)  # what follows is not a counter: the teacher's plain style
    for c in forms:
        if c not in cands:
            for k, v in forms[c].items():
                rest[k].update(v)
    table = {"class_of": {c: f"c{i}" for i, (members, _) in enumerate(classes) for c in members}, "digit": {}, "counter": {}, "counter_default": {}}
    for name, m in [(f"c{i}", t) for i, (_, t) in enumerate(classes)] + [("", {k: v.most_common(1)[0][0] for k, v in rest.items()})]:
        for (d, pm, solo), form in m.items():
            if form != (plain(d, pm, 0) if d else "ゼロ"):
                table["digit"][f"{d}|{pm}|{solo}|{name}"] = form
    for key, v in readings.items():
        if isinstance(key, tuple):
            if key[0] in table["class_of"]:
                table["counter"][f"{key[0]}|{key[1]}|{key[2]}"] = v.most_common(1)[0][0]
        elif key in table["class_of"]:
            table["counter_default"][key] = v.most_common(1)[0][0]
    json.dump(table, open(out, "w"), ensure_ascii=False, indent=0)
    print(f"{len(train)} numbers in training ({unaligned} not aligned); {len(cands)} characters after numbers in {len(classes)} classes; "
          f"{len(table['digit'])} digit forms, {len(table['counter'])} counter readings for {len(table['counter_default'])} kanji")
    for members, _ in classes[:12]:
        print("  class:", "".join(members[:30]))

    for label, tb in (("no table", EMPTY), ("learned table", table)):
        setup(tb)
        num = kan = kan_ok = covered = 0
        for x in test:
            out_ = run(x["text"])
            at, n = x["at"], len(x["digits"])
            num += "".join(out_[at : at + n]) == x["R"]
            if x["r"] is not None and is_han(x["c"]):
                kan += 1
                covered += bool(out_[at + n])
                kan_ok += out_[at + n] == x["r"]
        print(f"{label}: number read like the teacher {num / len(test):.1%} of {len(test)}; kanji after it: machine speaks for {covered / kan:.1%}, right {kan_ok / kan:.1%} of {kan}")
