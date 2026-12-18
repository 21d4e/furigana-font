"""Throwaway: does a Mecari-shaped segmenter beat the cheapest cut with fixed word costs, and does it still fit a tape?

Mecari scores each candidate word by adding weights of features of the word and the characters around it, has no
connection costs, and keeps the cheapest path. Here the candidate words are the teacher's words of the training text
(up to 8 characters) and any single character; a candidate's cost is
    base(w) + weight(w) + weight(w, left char) + weight(w, right char) + weight(len, left type, right type)
base(w) is the unigram cost of segmenter.py (-log of the word's share). The weights are learned with an averaged
structured perceptron so that the cheapest path gives the teacher's word starts. No dictionary words are added (the
dictionary-words file of earlier measurements is not in the repository), so the baselines are measured again here.

For the tape: the cost is rounded to whole steps, words are cut to K characters, and the left-to-right state is the
one of segmenter.py. A cost that depends on a neighbour needs a lookup rule with that neighbour; the rules are
counted as the (word, left, right) contexts of the text whose rounded cost differs from the word's cost without context.

usage: node_scorer.py labelled.jsonl [epochs]     learn on the first 130k sentences, test on the next 20k
"""

import math
import os
import sys
import time
from collections import Counter, defaultdict

from word_track import TEMPLATES, SEG, is_han, learn, load, predict, runs, tags, unigram_cuts

INF = 99


def ctype(c):
    if not c:
        return "^"
    if is_han(c):
        return "H"
    o = ord(c)
    if 0x3040 <= o <= 0x309F:
        return "h"
    if 0x30A0 <= o <= 0x30FF:
        return "k"
    if c.isdigit():
        return "d"
    return "o"


def feats(text, i, j):
    w = text[i:j]
    l = text[i - 1] if i else ""
    r = text[j] if j < len(text) else ""
    return (("w", w), ("wl", w, l), ("wr", w, r), ("t", j - i, ctype(l), ctype(r)))


class Model:
    def __init__(self, words, maxlen):
        total = sum(words.values())
        self.base = {w: -math.log(c / total) for w, c in words.items() if len(w) <= maxlen}
        self.unknown = -math.log(0.1 / total)
        self.maxlen = maxlen
        self.w = defaultdict(float)
        self.acc = defaultdict(float)   # for averaging: sum of (update * time)
        self.t = 1

    def cost(self, text, i, j, avg=None):
        w = text[i:j]
        b = self.base.get(w, self.unknown if j - i == 1 else None)
        if b is None:
            return None
        tab = self.w if avg is None else avg
        return b + sum(tab.get(f, 0.0) for f in feats(text, i, j))

    def path(self, text, avg=None):
        n = len(text)
        best, back = [0.0] + [1e18] * n, [0] * (n + 1)
        for i in range(n):
            if best[i] >= 1e18:
                continue
            for j in range(i + 1, min(n, i + self.maxlen) + 1):
                c = self.cost(text, i, j, avg)
                if c is not None and best[i] + c < best[j]:
                    best[j], back[j] = best[i] + c, i
        out, j = [], n
        while j > 0:
            out.append((back[j], j))
            j = back[j]
        return out[::-1]

    def update(self, text, gold, pred, lr):
        for sign, edges in ((-1, gold), (1, pred)):  # lower the gold path's cost, raise the predicted one's
            for i, j in edges:
                for f in feats(text, i, j):
                    self.w[f] += sign * lr
                    self.acc[f] += sign * lr * self.t

    def averaged(self):
        return {f: v - self.acc[f] / self.t for f, v in self.w.items() if abs(v - self.acc[f] / self.t) > 1e-9}


def gold_edges(text, starts, maxlen, base):
    st = sorted(starts | {0})
    out = []
    for a, b in zip(st, st[1:] + [len(text)]):
        if b - a > maxlen or (b - a > 1 and text[a:b] not in base):  # split what the lattice cannot hold into characters
            out += [(k, k + 1) for k in range(a, b)]
        else:
            out.append((a, b))
    return out


def starts_of(edges):
    return {i for i, _ in edges}


def tape_segment(text, wcost, K, trans=None):
    """segmenter.py's left-to-right state machine over whole-number costs wcost(i, j) (None = no word)."""
    n = len(text)
    state = (INF,) * (K - 1)
    back = [0] * (n + 1)
    for j in range(1, n + 1):
        w = tuple(wcost(j - k, j) if j - k >= 0 else None for k in range(1, K + 1))
        if trans is not None:
            trans[(state, w)] += 1
        prev = [0, *state] if j > 1 else [0] + [INF] * (K - 1)
        best, k = min((prev[k - 1] + w[k - 1], k) for k in range(1, K + 1) if w[k - 1] is not None and prev[k - 1] < INF)
        back[j] = k
        state = tuple(min(INF, prev[i] - best) if prev[i] < INF else INF for i in range(K - 1))
    out, j = set(), n
    while j > 0:
        j -= back[j]
        out.add(j)
    return out


def score(test, cut_of, train, label):
    """boundary agreement on kanji, and reading errors with the reading rules learned on the same cuts"""
    raw = [("raw", *t) for t in TEMPLATES]
    seg = [("cut", *t) for t in SEG]
    order = raw[:3] + seg + raw[3:]
    data = [(t, lab) for t, lab, _ in train]
    cuts = {id(t): cut_of(t, s) for t, _, s in train}
    model, count = learn(data, cuts, order)
    tot, bad, same = Counter(), Counter(), [0, 0]
    for text, labels, starts in test:
        cut = cut_of(text, starts)
        for mine, want in zip(tags(text, cut), tags(text, starts)):
            if want:
                same[1] += 1
                same[0] += mine == want
        for a, b in runs(text):
            for i in range(a, b):
                if labels[i] is not None:
                    tot[min(b - a, 3)] += 1
                    bad[min(b - a, 3)] += predict(model, text, i, cut, order) != labels[i]
    print(f"{label}: reading rules {count}; wrong in runs of 1 / 2 / 3+: " + " / ".join(f"{bad[k]}" for k in (1, 2, 3))
          + f"; all {sum(bad.values())} ({sum(bad.values()) / sum(tot.values()):.2%}); boundaries as the teacher's for {same[0] / same[1]:.2%} of kanji", flush=True)


if __name__ == "__main__":
    epochs = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    ntrain, ntest = (int(x) for x in os.environ.get("SPLIT", "130000,20000").split(","))  # SPLIT=3000,500 for a quick try
    train, test = load(sys.argv[1], ntrain), load(sys.argv[1], ntest, ntrain)
    words = Counter(t[a:b] for t, _, st in train for a, b in zip(sorted(st | {0}), sorted(st | {0})[1:] + [len(t)]))

    m = Model(words, 8)
    t0 = time.time()
    for ep in range(epochs):
        wrong = 0
        for text, _, starts in train:
            gold = gold_edges(text, starts, m.maxlen, m.base)
            pred = m.path(text)
            if pred != gold:
                wrong += 1
                m.update(text, gold, pred, 0.5)
            m.t += 1
        print(f"epoch {ep + 1}: {wrong} training sentences cut differently ({time.time() - t0:.0f} s)", flush=True)
    avg = m.averaged()
    print(f"{len(avg)} non-zero weights; by kind: " + ", ".join(f"{k}: {sum(1 for f in avg if f[0] == k)}" for k in ("w", "wl", "wr", "t")), flush=True)

    memo = {}

    def cached(name, fn):
        return lambda text, starts: memo.setdefault((name, text), fn(text, starts))

    sources = [("no cuts", lambda t, s: set()), ("teacher's cuts (upper bound)", lambda t, s: s)]
    sources.append(("cheapest cut, fixed costs, words up to 8 (unrounded)", cached("u", lambda t, s: unigram_cuts(t, m.base, m.unknown))))
    sources.append(("Mecari-shaped, words up to 8 (unrounded)", cached("n", lambda t, s: starts_of(m.path(t, avg)))))

    for K, step in ((3, 2), (3, 1), (4, 2)):
        def fixed(t, i, j, K=K, step=step):
            b = m.base.get(t[i:j], m.unknown if j - i == 1 else None)
            return None if b is None else max(1, round(b / step))

        def ctx(t, i, j, K=K, step=step):
            c = m.cost(t, i, j, avg)
            return None if c is None else max(1, round(c / step))

        for name, fn in (("fixed costs", fixed), ("Mecari-shaped", ctx)):
            trans = Counter()
            for text, _, _ in train:
                tape_segment(text, lambda i, j, text=text: fn(text, i, j), K, trans)
            states = {s for s, _ in trans}
            pats = {w for _, w in trans}
            extra = ""
            if name == "Mecari-shaped":  # contexts whose rounded cost differs from the word's own
                rules = set()
                for text, _, _ in train:
                    for i in range(len(text)):
                        for j in range(i + 1, min(len(text), i + K) + 1):
                            c = fn(text, i, j)
                            if c is not None and c != fixed(text, i, j):
                                rules.add((text[i:j], text[i - 1] if i else "", text[j] if j < len(text) else ""))
                extra = f", {len(rules)} (word, left, right) contexts change the rounded cost"
            words_k = sum(1 for w in m.base if 2 <= len(w) <= K)
            print(f"tape K={K} step={step} {name}: {len(states)} states, {len(pats)} cost patterns, {len(trans)} transitions, {words_k} words of 2..{K}{extra}", flush=True)
            sources.append((f"tape K={K} step={step} {name}", cached(f"{name}{K}{step}", lambda t, s, fn=fn, K=K: tape_segment(t, lambda i, j: fn(t, i, j), K))))

    for label, fn in sources:
        score(test, fn, train, label)
