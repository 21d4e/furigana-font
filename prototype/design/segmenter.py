"""The cheapest-cut word segmenter in the form a tape can run (measured in viterbi_states.py).

A text is cut into listed words (each with a whole-number cost; any single character may stand alone) so that the
costs add up to the least. Left to right, each position needs only
  w      the costs of the words of 1..K characters that end here (None = no such word)
  state  how much dearer the best cut ending 1..K-1 positions back is than the best cut ending at the previous position
and gives the next state and the length of the last word of the best cut ending here. Right to left, the lengths
give the cuts. The font builder enumerates every state.
"""

import math

K = 3
INF = 99
START = (INF,) * (K - 1)


def costs(words, chars=None, step=2):
    """{word: cost} and the cost of an unlisted character, from word counts; chars = the characters a word may use"""
    total = sum(words.values())
    cost = {w: max(1, round(-math.log(c / total) / step)) for w, c in words.items() if len(w) <= K and (chars is None or all(ch in chars for ch in w))}
    return cost, round(-math.log(0.1 / total) / step)


def step(state, w):
    """-> (next state, length of the last word)"""
    prev = (0, *state)  # cost of the best cut ending i positions before the previous one, relative to the previous one
    best, k = min((prev[k - 1] + w[k - 1], k) for k in range(1, K + 1) if w[k - 1] is not None and prev[k - 1] < INF)
    return tuple(prev[i] - best if prev[i] < INF else INF for i in range(K - 1)), k


def pattern(text, j, cost, unknown):
    """w for the position after text[j-1]"""
    return tuple(cost.get(text[j - k : j], unknown if k == 1 else None) if j - k >= 0 else None for k in range(1, K + 1))


def segment(text, cost, unknown):
    """word starts"""
    state, back = START, [0]
    for j in range(1, len(text) + 1):
        state, k = step(state, pattern(text, j, cost, unknown))
        back.append(k)
    out, j = set(), len(text)
    while j > 0:
        j -= back[j]
        out.add(j)
    return out


def closure(patterns):
    """every state that can occur, given the word-cost patterns that can occur"""
    seen, todo = {START}, [START]
    while todo:
        s = todo.pop()
        for w in patterns:
            n, _ = step(s, w)
            if n not in seen:
                seen.add(n)
                todo.append(n)
    return seen
