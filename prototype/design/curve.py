"""Experiment: does the rule table fall behind as the training text grows? The table at every n-th training text.
Same split and tests as unseen.py; rnn.py takes the same EVERY.

usage: curve.py test.jsonl sentences_with_words.jsonl dictionary_words.jsonl every [every ...]
"""

import sys
import zlib
from collections import Counter

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/feasibility/distill")
import segmenter as sg
import word_track as wt

test_path, sent_path, dict_path, *everys = sys.argv[1:]
sents = wt.load(sent_path, 130000)
seen = {t[a:b] for t, _, st in sents if st for a, b in zip(sorted(st), sorted(st)[1:] + [len(t)])}
entries = wt.load(dict_path)
held = [e for e in entries if zlib.crc32(e[0].encode()) % 10 == 0 and e[0] not in seen]
held_set = {e[0] for e in held}
full = sents + [e for e in entries if e[0] not in held_set]
test = [(t, lab) for t, lab, _ in wt.load(test_path, 20000, 130000)]
unseen = [(t, lab) for t, lab, _ in held]
ORDER = [("raw", *t) for t in wt.TEMPLATES[:3]] + [("cut", *t) for t in wt.SEG] + [("raw", *t) for t in wt.TEMPLATES[3:]]
for every in map(int, everys):
    wdata = full[::every]
    words = Counter(t[a:b] for t, _, st in wdata if st for a, b in zip(sorted(st), sorted(st)[1:] + [len(t)]))
    cost, unknown = sg.costs(words)
    train = [(t, lab) for t, lab, _ in wdata]
    model, count = wt.learn(train, {id(t): sg.segment(t, cost, unknown) for t, _ in train}, ORDER, 1, (10, 0.9))
    out = []
    for data in (unseen, test):
        wrong = n = 0
        for text, labels in data:
            cut = sg.segment(text, cost, unknown)
            for i, lab in enumerate(labels):
                if lab is not None:
                    n += 1
                    wrong += (wt.predict(model, text, i, cut, ORDER) if text[i] in model else None) != lab
        out.append(f"{wrong} of {n} ({wrong / n:.2%})")
    print(f"every {every}: {len(train)} texts, {count} rules; held-out words {out[0]}; test sentences {out[1]}", flush=True)
