"""Compares ways to tell how sure a reading is, at the same share of readings shown in Chromium's runs.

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
from crossfit import crossfit, scorer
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
model, inside, own, like = crossfit(train + extra, order, (10, 0.9))
print(f"{sum(k in own for k in inside)} of {len(inside)} rules in use were tried on unseen text; {time.time() - t0:.0f} s", flush=True)


def read(text, i):
    if text[i] not in model:
        return None, (text[i], "unknown")
    default, table = model[text[i]]
    k = winner(table, text, i, set(), order)
    return (default if k is None else table[k]), (text[i], k)


both = views(test, True)
sent = {}
for name, part in (("whole line", both[: len(test)]), ("Chromium runs", both[len(test) :])):
    sent[name] = [(key, r == x, r == "~") for t, lab in part for i, x in enumerate(lab) if x is not None for r, key in [read(t, i)]]
word = []
for d in held:
    got = [read(d["t"], i) for i in range(len(d["t"]))]
    kana = "".join("" if r in (None, "~") else r.split("/")[0] for r, _ in got)
    word.append(([k for r, k in got if r != "~"], canon(kana) in {canon(g) for g in d["gold"]}))
ways = {"training text, s = 0.5 (now)": lambda key: old_score(inside.get(key, (0, 0)), 0.5)}
for kind in ("token", "type"):
    for m in (0.5, 2, 5):
        ways[f"unseen text, by {kind}, m = {m}"] = scorer(inside, own, like, kind, m)
for name, fn in ways.items():
    memo = {}

    def f(key):
        if key not in memo:
            memo[key] = fn(key) if key[1] != "unknown" else 0.0  # noqa: B023
        return memo[key]  # noqa: B023

    print(name)
    ranked = sorted((f(k) for k, _, tilde in sent["Chromium runs"] if not tilde), reverse=True)
    for share in (0.942, 0.92, 0.90, None):
        if share is None and name != "unseen text, by token, m = 2":
            continue
        th = ranked[int(share * len(ranked))] if share else 0.75  # what build_combined.py uses
        out = []
        for v, rows in sent.items():
            shown = [ok for k, ok, tilde in rows if tilde or f(k) >= th]
            out.append(f"{v} shown {len(shown) / len(rows):.1%} wrong {shown.count(False) / len(shown):.2%}")
        full = [ok for ks, ok in word if all(f(k) >= th for k in ks)]
        out.append(f"new words right {full.count(True) / len(word):.1%} wrong {full.count(False) / len(word):.1%} bare {1 - len(full) / len(word):.1%}")
        print(f"   at {th:.3f}: " + "; ".join(out), flush=True)
