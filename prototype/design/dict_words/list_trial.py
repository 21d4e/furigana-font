"""Dictionary words kept whole in the font, like the place names: reckoned, without building a font.

usage: list_trial.py adding-folder readings.pkl names.json(.xz) picked.jsonl words.jsonl texts.jsonl[:n],...|- out-folder      (from prototype/)
picked.jsonl: pick.py. Sets of words: jm+su = in both dictionaries; jm|su = in either; all = also those only Mozc has.
Prints how the font reads the words now, and with each set: sentences people have read (wrong / bare), and what changes there."""

import json
import lzma
import os
import sys
from collections import Counter

sys.path.insert(0, "design")
folder, table, names, picked, ordinary, texts, out = sys.argv[1:]
sys.path[:0] = [folder, folder + "/../../common", folder + "/../../rule-ml"]
from other_text import KANA, chromium_runs, hira, is_han, spoken, teacher, verdict, words
from whole_names import Scores, differ, find, misread
from rules import load

S = Scores(table)
places = json.load((lzma.open if names.endswith("xz") else open)(names, "rt", encoding="utf-8"))
rows = [json.loads(x) for x in open(picked, encoding="utf-8")]
labels = dict(load(picked))
tag = lambda r: "jm+su" if {"words", "sudachi"} <= set(r["src"]) else "jm|su" if {"words", "sudachi"} & set(r["src"]) else "mozc"  # noqa: E731


def want(t):
    return tuple(x if is_han(c) else None for c, x in zip(t, labels[t]))


def report(title, rows, listed):
    for kind in ("jm+su", "jm|su", "mozc"):
        q = [r["t"] for r in rows if tag(r) == kind and not r.get("drop")]
        n = Counter()
        for t, x in zip(q, S.read(q, listed)):
            bad = differ(want(t), x)
            n["right" if not bad else "wrong" if any(x[j] != "?" for j in bad) else "bare"] += 1
        print(f"{title}, words of {kind}: {n.total():,}; " + ", ".join(f"{k} {n[k] / n.total():.1%}" for k in ("right", "wrong", "bare")))


report("now", rows, places)
usable = {r["t"]: want(r["t"]) for r in rows if not r.get("drop") and len(r["t"]) > 1 and is_han(r["t"][0]) and all(x != "?" for x in want(r["t"]))}
wrong = misread(S, {t: v for t, v in usable.items() if t not in places}, places)
kind = {r["t"]: tag(r) for r in rows}
sets = {"jm+su": {"jm+su"}, "jm|su": {"jm+su", "jm|su"}, "all": {"jm+su", "jm|su", "mozc"}}
lists = {k: {t: v for t, v in wrong.items() if kind[t] in v2} for k, v2 in sets.items()}
if texts != "-":  # drop words that are mostly something else where they would change a reading
    good, bad, longest = Counter(), Counter(), max(map(len, wrong))
    for spec in texts.split(","):
        path, _, n = spec.partition(":")
        hits = [(t, lab, h) for t, lab in load(path, int(n) if n else None) if (h := list(find(wrong, longest, t)))]
        for (_, lab, h), x in zip(hits, S.read([t for t, *_ in hits], places)):
            for i, name in h:
                j = [j for j in differ(wrong[name], x[i : i + len(name)]) if lab[i + j] not in (None, "?")]
                if j:
                    (good if all(lab[i + a] == wrong[name][a] for a in j) else bad)[name] += 1
    unfair = {t for t in bad if good[t] < 0.8 * (good[t] + bad[t])}
    print(f"in the checked sentences they would mend {sum(good.values()):,} places and spoil {sum(bad.values()):,}; {len(unfair)} words dropped, then {sum(v for t, v in good.items() if t not in unfair):,} / {sum(v for t, v in bad.items() if t not in unfair):,}")
    lists = {k: {t: v for t, v in x.items() if t not in unfair} for k, x in lists.items()}
for k, x in lists.items():
    print(k, len(x), "words,", sum(map(len, x)), "characters")
    json.dump(x, open(f"{out}/list-{k.replace('|', '-or-')}.json", "w", encoding="utf-8"), ensure_ascii=False)
for part, path in (("web", "build/web"), ("news", "build/genre/news-gsd")):
    T, W = [], []
    for g, toks in teacher(path):
        if toks is None:
            continue
        t, one = g["t"], []
        for a, b, gold, _ in words(g["g"], toks):
            s = t[a:b]
            if any(map(is_han, s)) and all(is_han(c) or KANA.fullmatch(hira(c)) for c in s) and gold and all(map(KANA.fullmatch, map(hira, gold))):
                one.append((a, b, gold))
        T.append(t), W.append(one)
    for view, cuts in (("line", [[(0, len(t))] for t in T]), ("Chromium", [chromium_runs(t) for t in T])):
        before = None
        for k, listed in {"now": places, **{k: x | places for k, x in lists.items()}}.items():
            v = iter(S.read([t[a:b] for t, c in zip(T, cuts) for a, b in c], listed))
            r = [[x for _ in c for x in next(v)] for c in cuts]
            got = [(t[a:b], spoken(t, x, a, b), gold, verdict(spoken(t, x, a, b), gold)) for t, x, w in zip(T, r, W) for a, b, gold in w]
            c = Counter(g[-1] for g in got)
            line = f"{part}, {view}, {k}: {c['wrong'] / c.total():.2%} / {c['bare'] / c.total():.2%} of {c.total():,}"
            if before:
                ch = Counter((p[-1], q[-1]) for p, q in zip(before, got) if p[1] != q[1])
                line += "  " + ", ".join(f"{a}->{b} {n}" for (a, b), n in sorted(ch.items()))
                if k == "all" and view == "line":
                    print("   changed:", " | ".join(f"{p[0]} {p[1]}->{q[1]} ({'/'.join(q[2])})" for p, q in zip(before, got) if p[1] != q[1])[:1800])
            before = before or got
            print(line, flush=True)
