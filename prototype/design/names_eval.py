"""Names learned with everything else, or taught afterwards (names.py)?  usage: names_eval.py labelled.jsonl words.jsonl sudachi.jsonl units.txt <names> [cache]

J+C (sources_eval.py) is the base; <names> are taught on top, once for each support. cache: a file to keep the base in between runs.

sources, joined by +: J (JMdict words), C (SudachiDict's common words), P / N / O (its places, persons, other names), p / n / o (only the undivided ones, units.txt).
Only words whose reading by the teacher is one of the dictionary's are learned. One word in ten is kept out of every source and scored by its dictionary;
none of them occurs in the training sentences. Readings are hidden and brought back as build_combined.py does (HIDE=0.75).
"""

import json
import os
import pickle
import random
import sys
import time
import zlib

import word_track as wt
from chromium_view import views
from confidence import winner
from crossfit import confirm, crossfit, scorer
from kana import canon
from names import BARE, finish, teach

t0 = time.time()
data, jm, su, units, names = sys.argv[1:6]
cache = sys.argv[6] if len(sys.argv) > 6 else None
train, test = wt.load(data, 130000), wt.load(data, 20000, 130000)
grams = {t[a:b][i : i + n] for t, _, _ in train for a, b in wt.runs(t) for n in range(2, 9) for i in range(b - a - n + 1)}
units = set(open(units, encoding="utf-8").read().split("\n"))
KIND = {"common": "C", "place": "P", "person": "N", "other": "O"}
held, extra, taught = {}, {}, {}
for path in (jm, su):
    for line in open(path, encoding="utf-8"):
        d = json.loads(line)
        t, k = d["t"], KIND[d["kind"]] if "kind" in d else "J"
        if zlib.crc32(t.encode()) % 10 == 0 and all(map(wt.is_han, t)) and t not in grams:
            if all(t not in h for h in held.values()):  # JMdict's own come first
                held.setdefault(k if k in "JC" or t not in units else k.lower(), {})[t] = d["gold"]
        elif d["same"] and t not in extra and (k in "JC" or k in names or k.lower() in names and t in units):
            lab = []
            for base, r, *_ in d["s"]:
                lab += [None if not wt.is_han(c) else r if len(base) == 1 else f"{r}/{len(base)}" if j == 0 else "~" for j, c in enumerate(base)]
            (extra if k in "JC" else taught)[t] = (t, lab, None)
extra = list(extra.values())
taught = list(taught.values())
order = [("raw", *t) for t in wt.TEMPLATES]
ordinary = views(train + extra, True)
if cache and os.path.exists(cache):
    base = pickle.load(open(cache, "rb"))
else:
    model, inside, own, like = crossfit(train + extra, order, (10, 0.9))
    sure = scorer(inside, own, like, "token", 2)
    base = finish(model, sure, confirm(ordinary, model, lambda key: sure(key) < 0.75, order), 0.75)
    if cache:
        pickle.dump(base, open(cache, "wb"))
print(f"J+C {len(extra)} words; {names}: {len(taught)} names; {time.time() - t0:.0f} s", flush=True)
both = views(test, True)
NAMES = {"J": "JMdict", "C": "common", "p": "place, undivided", "P": "place, compound", "n": "person, undivided", "N": "person, compound", "o": "other, undivided", "O": "other, compound"}


def report(title, table):
    def read(text, i):
        if text[i] not in table:
            return BARE
        default, rules = table[text[i]]
        k = winner(rules, text, i, set(), order)
        return default if k is None else rules[k]

    print(f"== {title}: {sum(len(r) for _, r in table.values())} rules, {len({(k, r) for k, (d, t) in table.items() for r in (d, *t.values())})} kanji-reading pairs")
    for view, part in (("whole line", both[: len(test)]), ("Chromium runs", both[len(test) :])):
        got = [(read(t, i), x) for t, lab in part for i, x in enumerate(lab) if x is not None]
        shown = [r == x for r, x in got if r != BARE]
        print(f"  sentences, {view}: shown {len(shown) / len(got):.1%} wrong {shown.count(False) / len(shown):.2%}")
    for k in "JCpPnNoO":
        words = sorted(held.get(k, {}).items())
        words = random.Random(1).sample(words, min(len(words), 5000))
        right = bad = 0
        for t, gold in words:
            got = [read(t, i) for i in range(len(t))]
            if BARE not in got:
                ok = canon("".join("" if r == "~" else r.split("/")[0] for r in got)) in {canon(g) for g in gold}
                right, bad = right + ok, bad + (not ok)
        n = len(words)
        print(f"  new words, {NAMES[k]} ({n}): right {right / n:.1%} wrong {bad / n:.1%} bare {1 - (right + bad) / n:.1%}")
    some = random.Random(1).sample(taught, min(len(taught), 5000))
    print(f"  names it was taught: {sum(all(x is None or read(t, i) == x for i, x in enumerate(lab)) for t, lab, _ in some) / len(some):.1%} as the teacher reads; {time.time() - t0:.0f} s", flush=True)


report("J+C alone", base)
name_views = views(taught, True)
for support in (1, 3):
    added = teach(ordinary, name_views, base, order, support)
    table = {k: [d, dict(r)] for k, (d, r) in base.items()}
    for (k, rule), r in added.items():
        table[k][1][rule] = r
    report(f"{names} taught, support {support}, {len(added)} rules", table)
