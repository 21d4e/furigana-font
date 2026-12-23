"""Adds names with their real readings to lutnet_data.py's arrays.  usage: zoo_data.py data.npz rules.pkl jamdict.db labelled.jsonl jmnedict-test.json out.npz

Names of JMnedict that have one reading only, split into kanji by it (dictionary.py); the first half of the held-back names.
"""

import json
import pickle
import sqlite3
import sys
from collections import Counter

import numpy as np

import dictionary as d
from distill import load, predict

data, rules, db, labelled, names, out = sys.argv[1:]
z = dict(np.load(data))
for t, lab in load(labelled, 130000):
    for c, x in zip(t, lab):
        if x is not None:
            d.freq.setdefault(c, Counter())[x] += 1
split = d.splitter(d.freq, d.kanjidic(sqlite3.connect(f"file:{db}?mode=ro", uri=True)))
chars = {c: i + 2 for i, c in enumerate(z["chars"])}
pairs = {k: i for i, k in enumerate(z["kana"])}
idx = {k: (rs[0][3], {(t, a, b): r for t, a, b, r in rs[1:]}) for k, rs in pickle.load(open(rules, "rb")).items()}
win, y, rule = [], [], []
for n, gold, _ in json.load(open(names))[:13000]:
    lab = split(n, gold[0]) if len(gold) == 1 else None
    for i, r in enumerate(lab or ()):
        win.append([chars.get(n[j], 1) if 0 <= j < len(n) else 0 for j in range(i - 4, i + 5)])
        y.append(pairs.get(n[i] + r, -1))
        got = predict(idx, n, i, "any") if n[i] in idx else None
        rule.append(-1 if got in (None, "?") else pairs.get(n[i] + got, -2))
for k, v, t in (("win", win, np.int16), ("y", y, np.int32), ("rule", rule, np.int32), ("view", np.zeros(len(y)), np.int8)):
    z[f"real-names.{k}"] = np.array(v, t)
np.savez(out, **z)
print(len(y), "kanji of real names")
