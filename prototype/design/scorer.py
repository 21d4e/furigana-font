"""Experiment: choose a kanji's reading by adding up scores (a linear model), not by the first rule that fits.

Same contexts as the rule table (word_track.keys with the cuts of segmenter.py). Each context of a kanji holds a
whole-number score per reading; the reading with the largest sum wins. Trained as an averaged perceptron, then rounded to
-Q..Q and pruned. Compared with the rule table at the same number of contexts, on the test sentences the table is scored on.

usage: scorer.py test.jsonl train_with_words.jsonl [more_train.jsonl ...]
"""

import sys
from collections import Counter, defaultdict

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/feasibility/distill")
import segmenter as sg
import word_track as wt
from distill import load

test_path, *train_paths = sys.argv[1:]
wdata = wt.load(train_paths[0], 130000) + [s for p in train_paths[1:] for s in wt.load(p)]
words = Counter(t[a:b] for t, _, st in wdata if st for a, b in zip(sorted(st), sorted(st)[1:] + [len(t)]))
cost, unknown = sg.costs(words)
ORDER = [("raw", *t) for t in wt.TEMPLATES[:3]] + [("cut", *t) for t in wt.SEG] + [("raw", *t) for t in wt.TEMPLATES[3:]]
train = [(t, lab) for t, lab, _ in wdata]
test = load(test_path, 20000, 130000)


def items(data):
    out = defaultdict(list)
    for text, labels in data:
        cut = sg.segment(text, cost, unknown)
        for i, lab in enumerate(labels):
            if lab is not None:
                out[text[i]].append((lab, list(keys) if (keys := list(wt.keys(text, i, cut, ORDER))) else []))
    return out


tr, te = items(train), items(test)
n_test = sum(map(len, te.values()))
print(f"{sum(map(len, tr.values()))} kanji to learn from, {n_test} to test on")

cuts = {id(t): sg.segment(t, cost, unknown) for t, _ in train}
tables = {}
for gain in (1, 2, 3, 5):
    model, count = wt.learn(train, cuts, ORDER, gain, (10, 0.9))
    tables[gain] = {k: set(tb) for k, (_, tb) in model.items()}
    wrong = sum(wt.predict(model, text, i, sg.segment(text, cost, unknown), ORDER) != lab for text, labels in test for i, lab in enumerate(labels) if lab is not None and text[i] in model)
    wrong += sum(1 for text, labels in test for i, lab in enumerate(labels) if lab is not None and text[i] not in model)
    print(f"rule table, gain >= {gain}: {count} rules, {wrong} wrong ({wrong / n_test:.2%})")

EPOCHS = 6


def fit(allowed=None):
    """kanji -> (default, readings, {context: [score per reading]}); allowed = {kanji: contexts}, to score only those"""
    weights = {}
    for kanji, its in tr.items():
        readings = [r for r, _ in Counter(lab for lab, _ in its).most_common()]
        if len(readings) == 1:
            weights[kanji] = (readings[0], readings, {})
            continue
        ok = None if allowed is None else allowed.get(kanji, set())
        ix = {r: n for n, r in enumerate(readings)}
        w, total, stamp, step = defaultdict(lambda: [0.0] * len(readings)), defaultdict(lambda: [0.0] * len(readings)), {}, 0
        for _ in range(EPOCHS):
            for lab, keys in its:
                step += 1
                if ok is not None:
                    keys = [k for k in keys if k in ok]
                score = [0.0] * len(readings)
                for k in keys:
                    if k in w:
                        for n, v in enumerate(w[k]):
                            score[n] += v
                guess = max(range(len(readings)), key=lambda n: (score[n], -n))
                if guess != ix[lab]:
                    for k in keys:
                        for n in range(len(readings)):  # bring the running total up to date before the weight changes
                            total[k][n] += w[k][n] * (step - stamp.get(k, step))
                        stamp[k] = step
                        w[k][ix[lab]] += 1
                        w[k][guess] -= 1
        for k in w:
            for n in range(len(readings)):
                total[k][n] += w[k][n] * (step + 1 - stamp.get(k, step))
        weights[kanji] = (readings[0], readings, {k: [v / (step + 1) for v in total[k]] for k in w})
    return weights


weights = fit()


def evaluate(q, floor):
    """round every kanji's scores to -q..q, drop contexts whose largest rounded score is below floor"""
    kept = wrong = 0
    for kanji, (_, readings, table) in weights.items():
        top = max((abs(v) for vs in table.values() for v in vs), default=0) or 1
        small = {k: r for k, vs in table.items() if max(map(abs, r := [round(q * v / top) for v in vs])) >= floor}
        kept += len(small)
        for lab, keys in te.get(kanji, ()):
            score = [0] * len(readings)
            for k in keys:
                for n, v in enumerate(small.get(k, ())):
                    score[n] += v
            wrong += readings[max(range(len(readings)), key=lambda n: (score[n], -n))] != lab
    return kept, wrong + sum(len(its) for kanji, its in te.items() if kanji not in weights)


print(f"scores before rounding: {sum(len(t) for _, _, t in weights.values())} contexts, {evaluate(10**6, 1)[1]} wrong")
for q in (3, 7, 15, 31):
    for floor in (1, 2):
        kept, wrong = evaluate(q, floor)
        print(f"scores rounded to -{q}..{q}, kept from {floor}: {kept} contexts, {wrong} wrong ({wrong / n_test:.2%})")

for gain in (1, 2):  # the same contexts as the rule table, but with scores that add up
    weights = fit(tables[gain])
    for q in (7, 31):
        kept, wrong = evaluate(q, 1)
        print(f"only the contexts of the rule table (gain >= {gain}), scores rounded to -{q}..{q}: {kept} contexts, {wrong} wrong ({wrong / n_test:.2%})")
