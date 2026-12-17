"""Throwaway: can the cheapest-cut word segmenter (word_track.py, "unigram") run on a tape of cells?

On a tape, the left-to-right pass can only carry a state from a finite set. For the cheapest cut that state is how much
cheaper or dearer the best cut ending at each of the last K-1 positions is than the best cut ending here. With word
costs rounded to whole steps and words of at most K characters, the differences are small whole numbers.
This counts the states and transitions that occur in the text, and how often the test text needs one the training
text did not have.

usage: viterbi_states.py labelled_with_words.jsonl dictionary_words.jsonl
"""

import math
import sys
from collections import Counter

from word_track import load, tags

INF = 99


def segment(text, cost, unknown, K, seen=None, states=None):
    """Word starts by the cheapest cut, computed only from the state a tape would carry. Returns (starts, transitions not in seen)."""
    n = len(text)
    state = (INF,) * (K - 1)  # best[j-1]-best[j], ..., best[j-K+1]-best[j]; INF = before the start of the text
    back, missing = [0] * (n + 1), 0
    for j in range(1, n + 1):
        w = tuple(cost.get(text[j - k : j], unknown if k == 1 else None) if j - k >= 0 else None for k in range(1, K + 1))
        key = (state, w)
        if seen is not None and key not in seen:
            missing += 1
        if states is not None:
            states[key] += 1
        # relative to best[j-1] = 0: best[j-k] = state[k-2] - state[0]... keep it simple: rebuild the last K values
        prev = [0] + [d for d in state]  # best[j-1-i] - best[j-1], i = 0..K-1  (state holds i = 1..K-1)
        if j == 1:
            prev = [0] + [INF] * (K - 1)
        cands = [(prev[k - 1] + w[k - 1], k) for k in range(1, K + 1) if w[k - 1] is not None and prev[k - 1] < INF]
        best, k = min(cands)
        back[j] = k
        state = tuple(min(INF, prev[i] - best) if prev[i] < INF else INF for i in range(K - 1))
    out, j = set(), n
    while j > 0:
        j -= back[j]
        out.add(j)
    return out, missing


if __name__ == "__main__":
    train, test = load(sys.argv[1], 130000), load(sys.argv[1], 20000, 130000)
    dic = load(sys.argv[2])
    words = Counter(t[a:b] for t, _, st in train + dic for a, b in zip(sorted(st), sorted(st)[1:] + [len(t)]))
    total = sum(words.values())
    print(f"{len(words)} words; by length: " + ", ".join(f"{k}: {sum(1 for w in words if len(w) == k)}" for k in range(1, 9)))
    for K in (3, 4, 5, 6):
        for step in (1, 2, 3, 5):
            cost = {w: max(1, round(-math.log(c / total) / step)) for w, c in words.items() if len(w) <= K}
            unknown = round(-math.log(0.1 / total) / step)
            trans = Counter()
            for text, _, _ in train + dic:
                segment(text, cost, unknown, K, states=trans)
            same = kanji = missing = chars = 0
            for text, _, starts in test:
                cut, m = segment(text, cost, unknown, K, seen=trans)
                missing += m
                chars += len(text)
                for mine, want in zip(tags(text, cut), tags(text, starts)):
                    if want:
                        kanji += 1
                        same += mine == want
            st = {s for s, _ in trans}
            print(f"words up to {K} characters, cost step {step} ({len(set(cost.values()))} levels): boundaries as the teacher's {same / kanji:.2%} of kanji; "
                  f"{len(st)} states, {len({w for _, w in trans})} word-cost patterns, {len(trans)} transitions; test needs an unseen transition at {missing / chars:.2%} of characters", flush=True)
