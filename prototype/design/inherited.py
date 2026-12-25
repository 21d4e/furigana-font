"""How many of a font's misreadings come from its teaching data? Against readings given by people, word by word.
usage: inherited.py font.ttf prefix ...      (prefix: .gold.jsonl, .rs.jsonl; from prototype/)
same: Mecari, which read the teaching text, makes the very same mistake; both: Mecari is wrong too, but otherwise; own: Mecari is right."""

import sys
from collections import Counter

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from distill import is_han
from genre_text import hira
from kana import canon
from other_text import KANA, reader, spoken, teacher, verdict, words

font, *prefixes = sys.argv[1:]
whole, runs, _ = reader(font)
for p in prefixes:
    n, c, top = 0, {"whole line": Counter(), "Chromium": Counter()}, Counter()
    for g, toks in teacher(p):
        if toks is None:
            continue
        t = g["t"]
        w, r = whole(t), runs(t)
        for a, b, gold, said in words(g["g"], toks):
            s = t[a:b]
            if not any(map(is_han, s)) or not all(is_han(x) or KANA.fullmatch(hira(x)) for x in s) or not gold or not all(map(KANA.fullmatch, map(hira, gold))):
                continue
            n += 1
            mine = verdict(said if KANA.fullmatch(hira(said)) else None, gold)
            for k, x in (("whole line", w), ("Chromium", r)):
                shown = spoken(t, x, a, b)
                if verdict(shown, gold) == "wrong":
                    kind = "own" if mine != "wrong" else "same" if canon(hira(said)) == canon(hira(shown)) else "both"
                    c[k][kind] += 1
                    if kind == "same" and k == "whole line":
                        top[s, hira(said), min(map(hira, gold))] += 1
    print(f"== {p.rsplit('/', 1)[1]}: {n} words with kanji")
    for k, x in c.items():
        print(f"  {k}: {x.total()} wrong ({x.total() / n:.2%}); " + ", ".join(f"{q} {x[q]} ({x[q] / x.total():.0%})" for q in ("same", "both", "own")))
    print(f"  the same mistake as the teacher: {len(top)} kinds; the 60 commonest make up {sum(m for _, m in top.most_common(60)) / top.total():.0%}: " + "  ".join(f"{s} {x}(people {g}) {m}" for (s, x, g), m in top.most_common(60)))
