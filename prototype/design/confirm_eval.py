"""What confirming known words adds (crossfit.confirm), for several thresholds.  usage: confirm_eval.py labelled.jsonl words.jsonl

Set-up as in crossfit_eval.py:
Compares ways to tell how sure a reading is, at the same share of readings shown in Chromium's runs.

usage: crossfit_eval.py labelled.jsonl words.jsonl
Words: dict_eval.py's held-out ones, scored by the dictionary; sentences scored by the teacher. Words that agree with the dictionary are learned.
"""

import json
import sys
import time
import zlib

import word_track as wt
from chromium_view import views
from confidence import score as old_score
from confidence import winner
from crossfit import confirm, crossfit, scorer
from kana import canon

t0 = time.time()
data, words_path = sys.argv[1:]
train, test = wt.load(data, 130000), wt.load(data, 20000, 130000)
grams = {t[a:b][i : i + n] for t, _, _ in train for a, b in wt.runs(t) for n in range(2, 9) for i in range(b - a - n + 1)}
held, extra = [], []
for line in open(words_path, encoding="utf-8"):
    d = json.loads(line)
    t = d["t"]
    if all(map(wt.is_han, t)) and t not in grams and zlib.crc32(t.encode()) % 10 == 0:
        held.append(d)
    elif d["same"]:
        lab = []
        for base, r, *_ in d["s"]:
            lab += [None if not wt.is_han(c) else r if len(base) == 1 else f"{r}/{len(base)}" if k == 0 else "~" for k, c in enumerate(base)]
        extra.append((t, lab, None))
order = [("raw", *t) for t in wt.TEMPLATES]
import os  # noqa: E402
import pickle  # noqa: E402

CACHE = os.environ.get("CROSSFIT_CACHE")  # the slow step, kept between runs on the same data
if CACHE and os.path.exists(CACHE):
    model, inside, own, like = pickle.load(open(CACHE, "rb"))
else:
    model, inside, own, like = crossfit(train + extra, order, (10, 0.9))
    if CACHE:
        pickle.dump((model, inside, own, like), open(CACHE, "wb"))
print(f"{sum(k in own for k in inside)} of {len(inside)} rules in use were tried on unseen text; {time.time() - t0:.0f} s", flush=True)


surely = scorer(inside, own, like, "token", 2)
both = views(test, True)
sentences, everything = views(train, True), views(train + extra, True)
common = {json.loads(x)["t"] for x in open(words_path, encoding="utf-8") if '"common": true' in x}
some = sentences + views([e for e in extra if e[0] in common], True)


def report(name, th, added):
    tables = {}
    for (k, rule), r in added.items():
        tables.setdefault(k, {})[rule] = r

    def read(text, i):  # (reading, shown)
        if text[i] not in model:
            return None, False
        default, table = model[text[i]]
        a, b = winner(table, text, i, set(), order), winner(tables.get(text[i], {}), text, i, set(), order)
        if b is not None and (a is None or b[0] >= a[0]):
            return tables[text[i]][b], True
        r = default if a is None else table[a]
        return r, r == "~" or surely((text[i], a)) >= th

    out = []
    for view, part in (("whole line", both[: len(test)]), ("Chromium runs", both[len(test) :])):
        n = shown = wrong = runs = partly = 0
        for t, lab in part:
            got = [read(t, i) if x is not None else None for i, x in enumerate(lab)]
            for g, x in zip(got, lab):
                if g:
                    n, shown, wrong = n + 1, shown + g[1], wrong + (g[1] and g[0] != x)
            for a, b in wt.runs(t):
                if b - a > 1:
                    runs += 1
                    partly += 0 < sum(not g[1] for g in got[a:b] if g) < b - a
        out.append(f"{view} shown {shown / n:.1%} wrong {wrong / shown:.2%} partly bare {partly / runs:.1%}")
    right = bad = 0
    for d in held:
        got = [read(d["t"], i) for i in range(len(d["t"]))]
        if all(s for _, s in got):
            ok = canon("".join("" if r in (None, "~") else r.split("/")[0] for r, _ in got)) in {canon(g) for g in d["gold"]}
            right, bad = right + ok, bad + (not ok)
    out.append(f"new words right {right / len(held):.1%} wrong {bad / len(held):.1%} bare {1 - (right + bad) / len(held):.1%}")
    return f"{name}, {len(added)} more rules: " + "; ".join(out)


def job(a):
    th, name = a
    unsure = lambda key: surely(key) < th  # noqa: E731
    src = some if "common" in name else None
    return report(f"hide below {th}, {name}", th, {} if name == "none" else confirm(everything, model, unsure, order, src, itself=True, repair=float(name.split()[-1]) if "repair" in name else 0.0))


import multiprocessing as mp  # noqa: E402

with mp.get_context("fork").Pool(4) as pool:
    for line in pool.imap(job, [(th, n) for th in (0.75,) for n in ("none", "all words", "all words, repair 0.5", "sentences and common words, repair 0.5")], chunksize=1):
        print(line, flush=True)
print(f"{time.time() - t0:.0f} s")
