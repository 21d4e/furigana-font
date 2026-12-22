"""Compounds where only some kanji get ruby: hide the rest too, or fill the gap with the hidden guess?

usage: part_eval.py rules.pkl labelled.jsonl held-out-words.jsonl held-out-names.jsonl      rules.pkl: (rules, {(kanji, template, left, right): (reading, score)})
Sentences are cut as Chromium cuts them (runs of kanji alone); words are whole kanji compounds the rules were not learned from.
policies: now; all = a run with a bare kanji loses all its ruby; pair = only when the run is two kanji; near = only the kanji touching a bare one do;
fill x = a bare kanji with ruby beside it shows the hidden guess if its score is at least x; then + all / near for what is still partly bare
"""
import pickle
import sys
from collections import Counter

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
import word_track as wt
from distill import is_han, keys, load

rules, under = pickle.load(open(sys.argv[1], "rb"))
idx = {k: (rs[0][3], {(t, a, b): r for t, a, b, r in rs[1:]}) for k, rs in rules.items()}


def look(text, i):
    """-> reading shown, hidden guess, its score"""
    if text[i] not in idx:
        return "?", None, 0
    d, table = idx[text[i]]
    best = (-1, "", "")
    for t, key in keys(text, i, "any"):
        if t > best[0] and (t, *key) in table:
            best = (t, *key)
    r = d if best[0] < 0 else table[best]
    return (r, *(under.get((text[i], *best), (None, 0)) if r == "?" else (None, 0)))


def group(rs):
    """long readings over their kanji: what SPREAD does"""
    out, i = list(rs), 0
    while i < len(out):
        n = int(out[i][0].split("/")[1]) if "/" in out[i][0] else 1
        if n > 1 and i + n <= len(out):
            out[i + 1 : i + n] = [("~", None, 0)] * (n - 1)
            i += n - 1
        elif n > 1:
            out[i] = ("?", None, 0)
        i += 1
    return out


def data(path, words, whole=False, **kw):
    out = []
    for text, lab in load(path, **kw):
        for a, b in wt.runs(text):
            if b - a > 1 and (not words or b - a == len(text)) and None not in lab[a:b]:
                out.append((group([look(text, i) if whole else look(text[a:b], i - a) for i in range(a, b)]), lab[a:b], text[a:b]))
    return out


def apply(rs, fill, rest):
    out = [r for r, _, _ in rs]
    if fill is not None:
        for i, (r, g, s) in enumerate(rs):
            near = [rs[j][0] for j in (i - 1, i + 1) if 0 <= j < len(rs)]
            if r == "?" and g and g != "~" and "/" not in g and s >= fill and any(x != "?" for x in near):
                out[i] = g
    if "?" in out and (rest == "all" or rest == "pair" and len(out) == 2):
        return ["?"] * len(out)
    if rest == "near":  # a group reading goes or stays as one
        kill = {j for i, r in enumerate(out) if r == "?" for j in (i - 1, i + 1) if 0 <= j < len(out)}
        for j in sorted(kill):
            a = j
            while out[a] == "~" and a:
                a -= 1
            out[a] = "?"
            while a + 1 < len(out) and out[a + 1] == "~":
                a += 1
                out[a] = "?"
    return out


sets = {"sentences": data(sys.argv[2], False, limit=20000, skip=130000), "sentences, whole lines": data(sys.argv[2], False, True, limit=20000, skip=130000), "new words": data(sys.argv[3], True), "new names": data(sys.argv[4], True)}
for name, items in sets.items():
    print(f"{name}: {len(items)} compounds, {sum(len(x[1]) for x in items)} kanji")
    print(f"  {'':16}{'whole right':>12}{'some wrong':>12}{'partly bare':>12}{'all bare':>10}   kanji: right / wrong / bare")
    for fill, rest in [(None, ""), (None, "pair"), (None, "near"), (None, "all"), (0.6, ""), (0.5, ""), (0.4, ""), (0, ""), (0.6, "all"), (0.5, "all"), (0.4, "all"), (0.5, "near")]:
        c, k = Counter(), Counter()
        for rs, lab, _ in items:
            out = apply(rs, fill, rest)
            m = ["bare" if o == "?" else "right" if o == g else "wrong" for o, g in zip(out, lab)]
            k.update(m)
            c["wrong"] += "wrong" in m
            c["right"] += all(x == "right" for x in m)
            c["part"] += "bare" in m and m.count("bare") < len(m)
            c["bare"] += all(x == "bare" for x in m)
        n = len(items)
        label = " + ".join(x for x in ("" if fill is None else f"fill {fill}", rest) if x) or "now"
        print(f"  {label:16}" + "".join(f"{c[x]:>6}{c[x] / n:6.1%}" for x in ("right", "wrong", "part", "bare")) + f"   {k['right']} / {k['wrong']} / {k['bare']}")
if len(sys.argv) > 5:
    seen = Counter()
    for rs, lab, t in sets["sentences"]:
        if 0 < sum(r == "?" for r, _, _ in rs) < len(rs):
            seen[t + " " + "|".join(r if r != "?" else f"?({g} {s:.2f})" for r, g, s in rs) + "  teacher " + "|".join(lab)] += 1
    for t, n in seen.most_common(45):
        print(n, t)
