"""Review of the architecture: is the word-cut layer worth its price as the text grows, how honest is the test, what would
abstaining buy, and how many ruby glyphs are really different? Everything is the Python model, trained on both views.

usage: review.py labelled_with_words.jsonl cuts|plain every
"""

import sys
from collections import Counter, defaultdict

import segmenter as sg
import word_track as wt
from chromium_view import chromium_runs, views

path, mode, every = sys.argv[1], sys.argv[2], int(sys.argv[3])
train, test = wt.load(path, 130000)[::every], wt.load(path, 20000, 130000)
raw = [("raw", *t) for t in wt.TEMPLATES]
order = raw[:3] + [("cut", *t) for t in wt.SEG] + raw[3:] if mode == "cuts" else raw
if mode == "cuts":
    cost, unknown = sg.costs(Counter(t[a:b] for t, _, st in train for a, b in zip(sorted(st), sorted(st)[1:] + [len(t)])))
cut = (lambda t: sg.segment(t, cost, unknown)) if mode == "cuts" else (lambda t: set())
data = views(train, True)
model, count = wt.learn(data, {id(t): cut(t) for t, _ in data}, order, 1, (10, 0.9))


def rule(text, i, c):  # (id of the winning rule, reading)
    k = text[i]
    if k not in model:
        return None, None
    default, table = model[k]
    m = [(t, key) for t, key in wt.keys(text, i, c, order) if (t, key) in table]
    return ((k, max(m)), table[max(m)]) if m else ((k, None), default)


def score(text, lab, run):
    for a, b in chromium_runs(text) if run else [(0, len(text))]:
        s = text[a:b]
        c = cut(s)
        for i in range(a, b):
            if lab[i] is not None:
                yield i, *rule(s, i - a, c)


seen = {t for t, _, _ in train}
grams = {t[i : i + 5] for t in seen for i in range(len(t) - 4)}
purity = defaultdict(lambda: [0, 0])
if mode == "plain" and every == 1:
    for run in (False, True):
        for t, lab, _ in train:
            for i, r, got in score(t, lab, run):
                purity[r][0] += got == lab[i]  # both views together: a font cannot know which one it is in
                purity[r][1] += 1
head = f"{mode}, {len(train)} sentences, {count} rules"
for run in (False, True):
    view = "Chromium runs" if run else "whole line"
    n = bad = 0
    nov, alone, conf = defaultdict(lambda: [0, 0]), [0, 0], []
    for t, lab, _ in test:
        for i, r, got in score(t, lab, run):
            ok = got == lab[i]
            n += 1
            bad += not ok
            w = "\0\0" + t + "\0\0"
            known = t[max(0, i - 2) : i + 3] in grams if 2 <= i < len(t) - 2 else None
            nov["5-character window around the kanji is " + ("in" if known else "not in") + " the training text" if known is not None else "at the edge of the sentence"][ok] += 1
            single = not (i and wt.is_han(t[i - 1])) and not (i + 1 < len(t) and wt.is_han(t[i + 1]))
            alone[0] += single
            alone[1] += single and not ok
            if purity:
                h, m = purity[r]
                conf.append(((h + 1) / (m + 2), ok))
    print(f"{head}; {view}: {bad} of {n} wrong ({bad / n:.2%}); of these {alone[1]} on a kanji with no kanji beside it ({alone[0]} such)", flush=True)
    if purity:
        for k, (w, g) in nov.items():
            print(f"    {k}: {w} of {w + g} wrong ({w / (w + g):.2%})")
        for th in (0.5, 0.7, 0.8, 0.9, 0.95):
            kept = [ok for p, ok in conf if p >= th]
            print(f"    show a reading only if its rule was right {th:.0%} of the time in training: {len(kept) / n:.1%} shown, {kept.count(False)} wrong shown ({kept.count(False) / len(kept):.2%})")
if purity:
    pairs = {(k, r) for k, (d, tab) in model.items() for r in [d, *tab.values()]}
    print(f"ruby: {len(pairs)} (kanji, reading) pairs, {len({r for _, r in pairs})} different readings")
    dup = Counter(t in seen for t, _, _ in test)
    print("test sentences also in the training text:", dup[True], "of", len(test))
