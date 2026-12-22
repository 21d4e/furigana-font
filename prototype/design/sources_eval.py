"""Which dictionaries are worth learning?  usage: sources_eval.py labelled.jsonl words.jsonl sudachi.jsonl units.txt <sources> [procs]

sources, joined by +: J (JMdict words), C (SudachiDict's common words), P / N / O (its places, persons, other names), p / n / o (only the undivided ones, units.txt).
Only words whose reading by the teacher is one of the dictionary's are learned. One word in ten is kept out of every source and scored by its dictionary;
none of them occurs in the training sentences. Readings are hidden and brought back as build_combined.py does (HIDE=0.75).
"""

import json
import random
import sys
import time
import zlib

import word_track as wt
from chromium_view import views
from confidence import winner
from crossfit import confirm, crossfit, scorer
from kana import canon

t0 = time.time()
data, jm, su, units, sources = sys.argv[1:6]
procs = int(sys.argv[6]) if len(sys.argv) > 6 else 4
train, test = wt.load(data, 130000), wt.load(data, 20000, 130000)
grams = {t[a:b][i : i + n] for t, _, _ in train for a, b in wt.runs(t) for n in range(2, 9) for i in range(b - a - n + 1)}
units = set(open(units, encoding="utf-8").read().split("\n"))
KIND = {"common": "C", "place": "P", "person": "N", "other": "O"}
held, extra = {}, {}
for path in (jm, su):
    for line in open(path, encoding="utf-8"):
        d = json.loads(line)
        t, k = d["t"], KIND[d["kind"]] if "kind" in d else "J"
        if zlib.crc32(t.encode()) % 10 == 0 and all(map(wt.is_han, t)) and t not in grams:
            if all(t not in h for h in held.values()):  # JMdict's own come first
                held.setdefault(k if k in "JC" or t not in units else k.lower(), {})[t] = d["gold"]
        elif d["same"] and t not in extra and (k in sources or k.lower() in sources and t in units):
            lab = []
            for base, r, *_ in d["s"]:
                lab += [None if not wt.is_han(c) else r if len(base) == 1 else f"{r}/{len(base)}" if j == 0 else "~" for j, c in enumerate(base)]
            extra[t] = (t, lab, None)
extra = list(extra.values())
order = [("raw", *t) for t in wt.TEMPLATES]
model, inside, own, like = crossfit(train + extra, order, (10, 0.9), procs=procs)
sure = scorer(inside, own, like, "token", 2)
added = confirm(views(train + extra, True), model, lambda key: sure(key) < 0.75, order)
back = {}
for (k, rule), r in added.items():
    back.setdefault(k, {})[rule] = r
rules = sum(len(t) for _, t in model.values()) + sum(rule not in model[k][1] for k, rule in added)
glyphs = len({(k, r) for k, (d, t) in model.items() for r in (d, *t.values())})
print(f"== {sources}: {len(extra)} words, {rules} rules, {len(model)} kanji, {glyphs} kanji-reading pairs; {time.time() - t0:.0f} s")


def read(text, i):  # (reading, shown)
    if text[i] not in model:
        return None, False
    default, table = model[text[i]]
    a, b = winner(table, text, i, set(), order), winner(back.get(text[i], {}), text, i, set(), order)
    if b is not None and (a is None or b[0] >= a[0]):
        return back[text[i]][b], True
    r = default if a is None else table[a]
    return r, r == "~" or sure((text[i], a)) >= 0.75


both = views(test, True)
for view, part in (("whole line", both[: len(test)]), ("Chromium runs", both[len(test) :])):
    n = shown = wrong = 0
    for t, lab in part:
        for i, x in enumerate(lab):
            if x is not None:
                r, s = read(t, i)
                n, shown, wrong = n + 1, shown + s, wrong + (s and r != x)
    print(f"  sentences, {view}: shown {shown / n:.1%} wrong {wrong / shown:.2%}")
NAMES = {"J": "JMdict", "C": "common", "p": "place, undivided", "P": "place, compound", "n": "person, undivided", "N": "person, compound", "o": "other, undivided", "O": "other, compound"}
for k in "JCpPnNoO":
    words = sorted(held.get(k, {}).items())
    words = random.Random(1).sample(words, min(len(words), 10000))
    right = bad = 0
    for t, gold in words:
        got = [read(t, i) for i in range(len(t))]
        if all(s for _, s in got):
            ok = canon("".join("" if r in (None, "~") else r.split("/")[0] for r, _ in got)) in {canon(g) for g in gold}
            right, bad = right + ok, bad + (not ok)
    n = len(words)
    print(f"  new words, {NAMES[k]} ({n}): right {right / n:.1%} wrong {bad / n:.1%} bare {1 - (right + bad) / n:.1%}")
print(f"  {time.time() - t0:.0f} s", flush=True)
