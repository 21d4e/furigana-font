"""Experiment: how much could a model in the style of an input method gain (words that carry their reading, chosen with
the word before in view)? An upper bound, read off the teacher's own word boundaries on the test sentences.

  table          the rule table of the font, with the cuts of segmenter.py (what the font does now)
  word           each word of the teacher takes the reading it most often had in training; the table reads the rest
  word + both    the reading that scores best when the counts with the word before and with the word after are added
  word + before  the same as word, but the reading it most often had after the same word before, when that pair was seen
Both word models are given the teacher's cuts, which a font would have to find itself: real results would be lower.

usage: wordlm.py sentences_with_words.jsonl dictionary_words.jsonl
"""

import sys
from collections import Counter, defaultdict

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/feasibility/distill")
import segmenter as sg
import word_track as wt

sent_path, dict_path = sys.argv[1:]
wdata = wt.load(sent_path, 130000) + wt.load(dict_path)
test = wt.load(sent_path, 20000, 130000)
words = Counter(t[a:b] for t, _, st in wdata if st for a, b in zip(sorted(st), sorted(st)[1:] + [len(t)]))
cost, unknown = sg.costs(words)
ORDER = [("raw", *t) for t in wt.TEMPLATES[:3]] + [("cut", *t) for t in wt.SEG] + [("raw", *t) for t in wt.TEMPLATES[3:]]
train = [(t, lab) for t, lab, _ in wdata]
model, count = wt.learn(train, {id(t): sg.segment(t, cost, unknown) for t, _ in train}, ORDER, 1, (10, 0.9))


def spans(text, starts):
    s = sorted(starts)
    return list(zip(s, s[1:] + [len(text)]))


uni, bi, nx = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
for text, labels, starts in wdata:
    prev = "^"
    sp = spans(text, starts)
    for k, (a, b) in enumerate(sp):
        w = text[a:b]
        uni[w][tuple(labels[a:b])] += 1
        bi[prev, w][tuple(labels[a:b])] += 1
        nx[w, text[slice(*sp[k + 1])] if k + 1 < len(sp) else "$"][tuple(labels[a:b])] += 1
        prev = w
wrong = Counter()
n = by_word = by_pair = ambiguous = 0
for text, labels, starts in test:
    cut = sg.segment(text, cost, unknown)
    table = [wt.predict(model, text, i, cut, ORDER) if c in model else None for i, c in enumerate(text)]
    got = {"table": table, "word": list(table), "word + before": list(table), "word + both": list(table)}
    prev = "^"
    sp = spans(text, starts)
    for k, (a, b) in enumerate(sp):
        w = text[a:b]
        both = bi.get((prev, w), Counter()) + nx.get((w, text[slice(*sp[k + 1])] if k + 1 < len(sp) else "$"), Counter())
        if w in uni:
            got["word"][a:b] = got["word + before"][a:b] = uni[w].most_common(1)[0][0]
            got["word + both"][a:b] = (both or uni[w]).most_common(1)[0][0]
            by_word += sum(x is not None for x in labels[a:b])
            ambiguous += sum(x is not None for x in labels[a:b]) * (len(uni[w]) > 1)
        if (prev, w) in bi:
            got["word + before"][a:b] = bi[prev, w].most_common(1)[0][0]
            by_pair += sum(x is not None for x in labels[a:b])
        prev = w
    for i, lab in enumerate(labels):
        if lab is not None:
            n += 1
            for name, g in got.items():
                wrong[name] += g[i] != lab
print(f"{count} rules; {len(uni)} words, {len(bi)} pairs of words; {n} kanji in {len(test)} test sentences")
print(f"kanji inside a word seen in training: {by_word / n:.1%} (in a word with more than one reading: {ambiguous / n:.1%}); inside a pair seen in training: {by_pair / n:.1%}")
for name in ("table", "word", "word + before", "word + both"):
    print(f"{name}: {wrong[name]} wrong ({wrong[name] / n:.2%})")
