"""What the font was taught, and where it fails for want of examples.

usage: data_balance.py font.ttf names-test.json name=texts.jsonl[:start:end]=train|test ...
Per source: texts, kanji, share of all; how much of the kanji the 100 commonest take. For test texts: whether the run of kanji was taught;
for names: how usual the needed readings of the kanji are; and how the font does in each group.
"""

import json
import sys
from collections import Counter

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from distill import is_han, load
from kana import canon
from other_text import reader

font, names, *parts = sys.argv[1:]
shape = reader(font)[0]


def runs(t):
    a = 0
    for i in range(len(t) + 1):
        if i == len(t) or not is_han(t[i]):
            if i > a:
                yield a, i
            a = i + 1


def groups(rows):
    out = {}
    for g, v in rows:
        out.setdefault(g, [0, 0, 0])[v] += 1
    n = sum(map(sum, out.values()))
    for g in sorted(out):
        a = out[g]
        print(f"   {g[1]:42} {sum(a) / n:6.1%} of all: {a[0] / sum(a):6.1%} right {a[1] / sum(a):6.1%} wrong {a[2] / sum(a):6.1%} bare   {a[1]:6} wrong {a[2]:6} bare", flush=True)


def told(c):
    return f"{len(c)} different; the commonest 100 take {sum(n for _, n in c.most_common(100)) / sum(c.values()):.0%}"


one, words, tests, lines = Counter(), Counter(), [], []
for p in parts:  # one source at a time, so that memory stays small
    name, spec, use = p.split("=")
    path, *cut = spec.split(":")
    texts = load(path)[slice(*[int(x) if x else None for x in cut or ("", "")])]
    pairs = Counter((k, r) for t, lab in texts for k, r in zip(t, lab) if r)
    c = Counter()
    for (k, _), n in pairs.items():
        c[k] += n
    if use == "train":
        one.update(pairs)
        words.update(t[a:b] for t, _ in texts for a, b in runs(t))
        lines.append((name, len(texts), c))
    else:
        tests.append((name, texts))
        print(f"{name:12} test  {len(texts):8} texts {sum(c.values()):9} kanji; {told(c)}")
total = sum(sum(c.values()) for _, _, c in lines)
for name, n, c in lines:
    print(f"{name:12} train {n:8} texts {sum(c.values()):9} kanji {sum(c.values()) / total:6.1%} of the teaching; {told(c)}")
kanji = Counter()
for (k, r), n in one.items():
    kanji[k] += n
print(f"taught: {len(kanji)} kanji, {len(one)} kanji+reading; seen under 10 times: {sum(n < 10 for n in kanji.values())} kanji, {sum(n < 10 for n in one.values())} kanji+reading")
for name, texts in tests:
    rows, alone = [], []
    for t, lab in texts:
        g = shape(t)
        for a, b in runs(t):
            n = words[t[a:b]]
            for i in range(a, b):
                if lab[i]:
                    v = 2 if g[i] in ("?", None) else int(g[i] != lab[i])
                    why = (0, "the kanji never had this reading") if not one[t[i], lab[i]] else (1, "a kanji alone between kana") if b - a == 1 else (2, "kanji run never taught") if not n else (3, "kanji run taught 1 to 9 times") if n < 10 else (4, "kanji run taught 10 times or more")
                    rows.append((why, v))
    print(name + ", whole line, by kanji")
    groups(rows)

by = {}  # can a name's reading be put together from readings of its kanji that were taught?
for (k, r), n in one.items():
    by.setdefault(k, {}).setdefault("" if r == "~" else r.split("/")[0], 0)
    by[k]["" if r == "~" else r.split("/")[0]] += n
rows = []
for n, gold, *_ in json.load(open(names)):
    g = shape(n)
    v = 2 if any(x in ("?", None) for x in g) else int(canon("".join(x.split("/")[0] for x in g if x != "~")) not in {canon(x) for x in gold})
    best = 0  # over the ways to cut the reading, the least usual kanji reading in it (share of that kanji's places), at its best
    for x in gold:
        at = {0: 1.0}
        for k in n:
            step, s = {}, sum(by.get(k, {}).values())
            for r, m in by.get(k, {}).items():
                for p, q in at.items():
                    if x.startswith(r, p):
                        step[p + len(r)] = max(step.get(p + len(r), 0), min(q, m / s))
            at = step
        best = max(best, at.get(len(x), 0))
    rows.append(((0, "needs a kanji reading never taught") if not best else (1, "needs a reading under 1% of its kanji") if best < 0.01 else (2, "needs a reading of 1 to 10%") if best < 0.1 else (3, "only readings over 10%"), v))
print("names, whole")
groups(rows)
