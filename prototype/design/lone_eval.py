"""A table of its own for kanji the font sees alone (Chromium cuts 食べる into 食 + べる): which way of making it holds on other text?

usage: lone_eval.py font.ttf labelled.jsonl wikipedia.jsonl words.jsonl web.jsonl wiki.jsonl
Compared at the lone kanji of three texts the table was not made from. now: what the font shows. pooled t: the commonest reading in all
sentences if its share is at least t. both t: the same reading must reach t in conversation and in written text (a side with fewer than
LEAST places has no say; the kanji stays as now if neither has enough). always: the commonest reading, never bare. The share is
(times + 1) / (places + 2). ceiling: the best single reading per kanji, chosen on the test text itself.
"""

import sys
from collections import Counter, defaultdict

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
import other_text
from chromium_view import chromium_runs
from distill import is_han, load

LEAST = 10


def lone(data):
    c = defaultdict(Counter)
    for t, lab in data:
        for a, b in chromium_runs(t):
            if b - a == 1 and is_han(t[a]) and lab[a]:
                c[t[a]][lab[a]] += 1
    return c


font, tat, wik, words, web, wiki = sys.argv[1:]
talk, written = lone(load(tat, 130000)), lone(load(wik))
tests = {"Tatoeba": lone(load(tat, 20000, 130000)), "web": lone(load(web)), "wiki": lone(load(wiki))}
_, read, have = other_text.reader(font)
share = lambda c, r: (c[r] + 1) / (c.total() + 2)
kanji = {k for c in tests.values() for k in c if ord(k) in have}
now = {k: None if (r := read(k)[0]) in (None, "?") else r for k in kanji}


def pooled(t):
    def f(k):
        c = talk[k] + written[k]
        if c.total() < LEAST:
            return now[k]
        r = c.most_common(1)[0][0]
        return r if share(c, r) >= t else None
    return f


def both(t):
    def f(k):
        sides = [c for c in (talk[k], written[k]) if c.total() >= LEAST]
        if not sides:
            return now[k]
        r = sum(sides, Counter()).most_common(1)[0][0]
        return r if min(share(c, r) for c in sides) >= t else None
    return f


def always(k):
    c = talk[k] + written[k]
    return c.most_common(1)[0][0] if c else now[k]


ways = {"now": now.get, "always": always}
ways |= {f"{n} {t}": w(t) for t in (0.6, 0.7, 0.75, 0.8, 0.9) for n, w in (("pooled", pooled), ("both", both))}
print("lone kanji: right% / wrong% / bare% of the places, and wrong% of the ruby shown")
for w, f in ways.items():
    out = []
    for n, c in tests.items():
        s = Counter()
        for k, v in c.items():
            if k in now:
                r = f(k)
                for lab, m in v.items():
                    s["bare" if r is None else "right" if r == lab else "wrong"] += m
        T = s.total()
        out.append(f"{n} {s['right']/T:5.1%} /{s['wrong']/T:5.1%} /{s['bare']/T:5.1%} ({s['wrong']/(s['right']+s['wrong']):5.1%})")
    print(f"  {w:12}", " | ".join(out))
print("  ceiling     ", " | ".join(f"{n} {sum(v.most_common(1)[0][1] for k, v in c.items() if k in now)/sum(v.total() for k, v in c.items() if k in now):.1%} right" for n, c in tests.items()))
for name in ("pooled 0.75", "both 0.75"):
    f, d = ways[name], []
    for k in kanji:
        if f(k) != now[k]:
            g = [sum(m * ((f(k) == lab) - (now[k] == lab)) for lab, m in c[k].items()) for c in tests.values()]
            h = [sum(m * ((f(k) not in (None, lab)) - (now[k] not in (None, lab))) for lab, m in c[k].items()) for c in tests.values()]
            d.append((sum(c[k].total() for c in tests.values()), k, now[k], f(k), "right %+d %+d %+d wrong %+d %+d %+d" % (*g, *h)))
    print(f"{name}: {len(d)} kanji change;", *(f"{k} {a}→{b} ({x});" for _, k, a, b, x in sorted(d, reverse=True)[:22]))
