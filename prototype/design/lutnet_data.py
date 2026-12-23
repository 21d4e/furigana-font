"""Every kanji of the texts as numbers for lutnet.py: the characters beside it, as a whole line and as Chromium hands it over.

usage: lutnet_data.py rules.pkl out.npz sentences.jsonl:start:end=train ... more.jsonl=test-name ...
rules.pkl: the rule table learned from the same training texts. Columns: win (4 characters before, itself, 4 after; 0 = none, 1 = unknown),
y (kanji+reading, -1 = not in training), rule (what the table shows, -1 = nothing), view (0 whole line, 1 Chromium).
"""

import multiprocessing as mp
import pickle
import sys
from collections import Counter

import numpy as np

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from chromium_view import chromium_runs
from distill import is_han, load, predict

W, TOP = 4, 24  # context on each side; readings per kanji the network can choose from
rules_path, out, *parts = sys.argv[1:]


def rows(texts):
    for text, labels in texts:
        for view, cuts in enumerate(([(0, len(text))], chromium_runs(text))):
            for a, b in cuts:
                for i in range(a, b):
                    if labels[i]:
                        yield view, text[a:b], i - a, labels[i]


def read(args):
    spec, name = args
    path, *cut = spec.split(":")
    texts = load(path)
    return name, texts[int(cut[0]) : int(cut[1])] if cut else texts


def encode(name, texts):
    win, y, rule, view = [], [], [], []
    for v, t, i, lab in rows(texts):
        k = t[i]
        win.append([chars.get(t[j], 1) if 0 <= j < len(t) else 0 for j in range(i - W, i + W + 1)])
        y.append(pairs.get((k, lab), -1))
        view.append(v)
        if name != "train":
            r = predict(idx, t, i, "any") if k in idx else None
            rule.append(-1 if r in (None, "?") else pairs.get((k, r), -2))  # -2: shown, but a reading the network does not have
    return [np.array(x, dtype) for x, dtype in ((win, np.int16), (y, np.int32), (rule, np.int32), (view, np.int8))]


def job(k):
    name, texts = todo[k]
    return name, encode(name, texts)


todo = []
for p in parts:
    name, texts = read(p.split("="))
    todo += [(name, texts[i : i + 20000]) for i in range(0, len(texts), 20000)]
train = [t for n, ts in todo if n == "train" for t in ts]
count = Counter(c for t, _ in train for c in t)
chars = {c: n + 2 for n, (c, _) in enumerate(count.most_common()) if n < 32000}
seen = Counter((c, lab) for t, ls in train for c, lab in zip(t, ls) if lab)
by = {}
for (c, r), n in seen.most_common():
    by.setdefault(c, []).append(r)
pairs, cand = {}, np.full((len(chars) + 2, TOP), -1, np.int32)
for c, rs in by.items():
    for j, r in enumerate(rs[:TOP]):
        cand[chars[c], j] = pairs.setdefault((c, r), len(pairs))
rules = pickle.load(open(rules_path, "rb"))
idx = {k: (rs[0][3], {(t, a, b): r for t, a, b, r in rs[1:]}) for k, rs in rules.items()}
del train, seen, rules
with mp.get_context("fork").Pool(3) as pool:
    got = {}
    for name, arrays in pool.imap(job, range(len(todo)), chunksize=1):
        got.setdefault(name, []).append(arrays)
res = {}
for name, xs in got.items():
    for key, col in zip(("win", "y", "rule", "view"), zip(*xs)):
        res[f"{name}.{key}"] = np.concatenate(col)
    print(name, len(res[f"{name}.y"]), "kanji; reading not in training", int((res[f"{name}.y"] < 0).sum()), "" if name == "train" else f"; rules show {np.mean(res[f'{name}.rule'] != -1):.1%}")
np.savez(out, cand=cand, kana=np.array([f"{k}{r}" for k, r in pairs]), chars=np.array(list(chars)), **res)
print(len(chars), "characters,", len(pairs), "kanji+reading")
