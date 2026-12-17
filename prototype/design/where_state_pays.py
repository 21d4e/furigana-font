"""Throwaway: where could state help? Errors of the kanji-only rule table by length of the kanji run and next to digits.
usage: where_state_pays.py labelled.jsonl  (130k train, last 20k test)"""
import sys
from collections import Counter

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/feasibility/distill")
from distill import index, is_han, learn, load, predict

train, test = load(sys.argv[1], 130000), load(sys.argv[1], 20000, 130000)
idx = index(learn(train, "han", 2))
tot, bad = Counter(), Counter()
for text, labels in test:
    i = 0
    while i < len(text):
        if not is_han(text[i]):
            i += 1
            continue
        j = i
        while j < len(text) and is_han(text[j]):
            j += 1
        n = min(j - i, 5)
        after_digit = i > 0 and text[i - 1] in "0123456789０１２３４５６７８９"
        for k in range(i, j):
            if labels[k] is None or labels[k] == "~":
                continue
            wrong = predict(idx, text, k, "han") != labels[k]
            for key in (("run", n), ("after digit", after_digit and k == i), ("kanji numeral in run", any(c in "一二三四五六七八九十百千万" for c in text[i:j]) and n > 1)):
                tot[key] += 1
                bad[key] += wrong
            tot["all"] += 1
            bad["all"] += wrong
        i = j
for key in sorted(tot, key=str):
    print(f"{key}: {tot[key]} kanji ({tot[key] / tot['all']:.1%}), wrong {bad[key] / tot[key]:.1%}, {bad[key] / bad['all']:.1%} of errors")
