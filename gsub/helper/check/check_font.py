"""Do the numbers choose the readings, and does the font read as before without them?

usage: check_font.py numbered.ttf original.ttf pairs.json text.jsonl[:from:to]
1. every number of every kanji, one kanji at a time; 2. the same glyphs as the original font for whole texts without a number;
3. how many kanji of the texts, cut into Chromium's runs, read as in the whole line: before, and with the helper's table.
"""

import json
import os
import sys
from collections import Counter

import uharfbuzz as hb

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../common"))
from rules import is_han, load  # noqa: E402
from views import chromium_runs  # noqa: E402

path, original, table, texts = sys.argv[1:]
names = json.load(open(path + ".names.json"))["names"]
number = json.load(open(path + ".numbers.json"))
table = json.load(open(table))


def font(p):
    f = hb.Font(hb.Face(hb.Blob.from_file_path(p)))
    return f, [f.glyph_to_string(i) for i in range(f.face.glyph_count)]


def shape(font, t, features=None):
    b = hb.Buffer()
    b.add_str(t)
    b.guess_segment_properties()
    hb.shape(font[0], b, features or {})
    return [(font[1][g.codepoint], g.cluster) for g in b.glyph_infos]


def help_for(t, a, b):
    """what helper.js does: {place: number} for the run of kanji at a"""
    e = a
    while e < b and is_han(t[e]):
        e += 1
    m, kana = table.get(t[a:e]), ""
    while e == b and len(kana) < 4 and "ぁ" <= t[e + len(kana) : e + len(kana) + 1] <= "ゖ":
        kana += t[e + len(kana)]
    if not m:
        return {}
    left = t[a - 1 : a] + "|"
    says = next((m[x + kana[:k]] for k in range(len(kana), -1, -1) for x in (left, "") if x + kana[:k] in m), ())
    return {a + i: n for i, n in enumerate(says) if n}


new, old = font(path), font(original)
want = {}
for g, n in number.items():
    c = int(g[1:].split(".")[0], 16)
    if n and c in new[0].face.unicodes:
        want.setdefault((chr(c), n), set()).add(names[g])
count, bad = Counter(), []
for (c, n), readings in want.items():
    got = [g for g, _ in shape(new, c, {"salt": n})]
    ruby, says = any(g.startswith("ruby") for g in got), [names[g] for g in got if g in names]
    ok = ruby and says and says[-1] in readings if n > 1 else not ruby
    count["as asked" if ok else "not"] += 1
    if not ok:
        bad.append(f"{c}{n}")
print("numbers:", dict(count), *bad)

p, *cut = texts.split(":")
data = [t for t, _ in load(p, None)][slice(*map(int, cut))] if cut else [t for t, _ in load(p, None)]
print("same glyphs without a number:", sum(shape(new, t) == shape(old, t) for t in data), "of", len(data), "texts")

total = Counter()
for t in data:
    whole = {i: names[g] for g, i in shape(new, t) if g in names}
    for a, b in chromium_runs(t):
        if not is_han(t[a]):
            continue
        helped = help_for(t, a, b)
        cuts = sorted({a, b, *helped, *(i + 1 for i in helped)})  # a kanji in an element is shaped by itself
        for way, parts, numbers in (("before", [(a, b)], {}), ("with the table", list(zip(cuts, cuts[1:])), helped)):
            for x, y in parts:
                for g, i in shape(new, t[x:y], {"salt": numbers[x]} if x in numbers else None):
                    if g in names and is_han(t[x + i]):
                        total[way] += names[g] == whole.get(x + i)
                        total["kanji"] += way == "before"
print("read as in the whole line:", ", ".join(f"{w} {total[w]}" for w in ("before", "with the table")), "of", total["kanji"], "kanji")
