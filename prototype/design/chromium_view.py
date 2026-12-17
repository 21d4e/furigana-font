"""Throwaway: why do the cut-aware rules lose in Chromium, and does training on both views fix it?

Chromium hands the font a kanji run and a kana run separately (docs/design-stateful.md, 1); Safari hands it the line.
A rule set is scored in both views. "both views" in training = every sentence once whole and once as Chromium's runs.

usage: chromium_view.py labelled_with_words.jsonl dictionary_words.jsonl
"""

import sys
from collections import Counter

import segmenter as sg
import word_track as wt
from word_track import is_han


def script(c):
    return "han" if is_han(c) else "kana" if "ぁ" <= c <= "ヿ" else "latin" if c.isalpha() else None


def chromium_runs(text):
    s = [script(c) for c in text]
    for i in range(len(s)):
        if s[i] is None and i:
            s[i] = s[i - 1]
    nxt = next((x for x in s if x), "han")
    s = [x or nxt for x in s]
    cuts = [0] + [i for i in range(1, len(s)) if s[i] != s[i - 1]] + [len(s)]
    return list(zip(cuts, cuts[1:]))


def views(data, runs):
    out = [(t, lab) for t, lab, _ in data]
    if runs:
        out += [(t[a:b], lab[a:b]) for t, lab, _ in data for a, b in chromium_runs(t) if any(x is not None for x in lab[a:b])]
    return out


if __name__ == "__main__":
    train, test = wt.load(sys.argv[1], 130000), wt.load(sys.argv[1], 20000, 130000)
    dic = wt.load(sys.argv[2])
    words = Counter(t[a:b] for t, _, st in train + dic for a, b in zip(sorted(st), sorted(st)[1:] + [len(t)]))
    cost, unknown = sg.costs(words)
    raw = [("raw", *t) for t in wt.TEMPLATES]
    mixed = raw[:3] + [("cut", *t) for t in wt.SEG] + raw[3:]
    G = (10, 0.9)
    for label, order, runs in (("no cuts, trained on whole lines", raw, False), ("no cuts, trained on both views", raw, True),
                               ("cuts, trained on whole lines", mixed, False), ("cuts, trained on both views", mixed, True)):
        data = views(train + dic, runs)
        cut = (lambda t: sg.segment(t, cost, unknown)) if order is mixed else (lambda t: set())
        model, count = wt.learn(data, {id(t): cut(t) for t, _ in data}, order, 1, G)
        res = []
        for view in (False, True):
            bad = total = 0
            for text, lab in views(test, False) if not view else views(test, True)[len(test):]:
                c = cut(text)
                for i, want in enumerate(lab):
                    if want is not None:
                        total += 1
                        bad += wt.predict(model, text, i, c, order) != want
            res.append(f"{'Chromium runs' if view else 'whole line'}: {bad} wrong ({1 - bad / total:.2%} right of {total})")
        print(f"{label}: {count} rules; " + "; ".join(res), flush=True)
