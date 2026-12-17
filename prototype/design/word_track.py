"""Throwaway: does a word-boundary track reduce the errors inside kanji runs of three or more?

The track: a kanji run is cut by longest match against a list of known words (kanji runs that stood alone in the
training text at least N times). Stretches that match nothing stay in one piece. A rule may then look at the cut
text, where a cut between two kanji shows as "|" and hides what is behind it, in addition to the plain text.

usage: word_track.py labelled.jsonl      learn on the first 130k sentences, test on the next 20k
"""

import sys
from collections import Counter, defaultdict

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/feasibility/distill")
from distill import ANY, TEMPLATES, is_han, load

CUT = "|"
SEG = [("s", 1, 0), ("s", 0, 1), ("s", 1, 1), ("s", 2, 0), ("s", 0, 2), ("s", 2, 1), ("s", 1, 2)]  # templates on the cut text


def runs(text):
    i = 0
    while i < len(text):
        j = i
        while j < len(text) and is_han(text[j]):
            j += 1
        if j > i:
            yield i, j
        i = max(j, i + 1)


def cuts(text, words):
    """Positions inside kanji runs where a known word starts or ends."""
    out = set()
    for a, b in runs(text):
        i = a
        while i < b:
            n = next((n for n in range(min(4, b - i), 1, -1) if text[i : i + n] in words), 0)
            if n:
                out |= {i, i + n} - {a, b}
                i += n
            else:
                i += 1
    return out


def keys(text, i, cut, order):
    """order: templates from low to high priority, ("raw" | "cut", kind, left length, right length)"""
    n = len(text)
    for t, (view, kind, l, r) in enumerate(order):
        if view == "raw":
            if i - l < 0 or i + 1 + r > n:
                continue
            left, right = text[i - l : i], text[i + 1 : i + 1 + r]
            if kind == "c":
                if all(is_han(c) for c in left + right):
                    yield t, (ANY * l, ANY * r)
            else:
                yield t, (left, right)
            continue
        left, j = "", i
        while len(left) < l and j > 0:
            if j in cut:
                left = CUT + left
                break
            j -= 1
            left = text[j] + left
        right, j = "", i + 1
        while len(right) < r and j < n:
            if j in cut:
                right += CUT
                break
            right += text[j]
            j += 1
        if (len(left) == l or left[:1] == CUT) and (len(right) == r or right[-1:] == CUT) and CUT in left + right:
            yield t, (left, right)


def learn(data, words, order, min_gain=1, guard=None):
    """guard = (support, purity): keep a one-neighbour rule that gains nothing in training when it is that sure, so that it
    outranks the any-kanji rules in text the training did not have (a kun reading before its okurigana, after any word)"""
    occ = defaultdict(list)
    for text, labels in data:
        cut = cuts(text, words)
        for i, lab in enumerate(labels):
            if lab is not None:
                occ[text[i]].append((lab, dict(keys(text, i, cut, order))))
    model, count = {}, 0
    for kanji, items in occ.items():
        alone = [lab for lab, ks in items if 0 not in ks and 1 not in ks]  # order starts with the any-kanji templates
        default = Counter(alone or [lab for lab, _ in items]).most_common(1)[0][0]
        pred, table = [default] * len(items), {}
        for t in range(len(order)):
            groups = defaultdict(list)
            for idx, (_, ks) in enumerate(items):
                if t in ks:
                    groups[ks[t]].append(idx)
            for key, idxs in groups.items():
                best, hits = Counter(items[j][0] for j in idxs).most_common(1)[0]
                gain = hits - sum(pred[j] == items[j][0] for j in idxs)
                sure = guard and order[t][1] == "s" and order[t][2] + order[t][3] == 1 and gain >= 0 and hits >= guard[0] and hits >= guard[1] * len(idxs)
                if gain >= min_gain or (sure and any(r != best for r in list(table.values()) + [default])):
                    table[t, key] = best
                    for j in idxs:
                        pred[j] = best
        model[kanji] = (default, table)
        count += len(table)
    return model, count


def predict(model, text, i, cut, order):
    if text[i] not in model:
        return None
    default, table = model[text[i]]
    m = [(t, table[t, k]) for t, k in keys(text, i, cut, order) if (t, k) in table]
    return max(m)[1] if m else default


if __name__ == "__main__":
    train, test = load(sys.argv[1], 130000), load(sys.argv[1], 20000, 130000)
    seen = Counter(t[a:b] for t, _ in train for a, b in runs(t) if 2 <= b - a <= 4)
    raw = [("raw", *t) for t in TEMPLATES]
    seg = [("cut", *t) for t in SEG]
    orders = {"after the any-kanji rules": raw[:3] + seg + raw[3:], "after the one-neighbour rules": raw[:6] + seg + raw[6:], "last": raw + seg}
    best = raw[:3] + seg + raw[3:]
    grid = [("no track", 10**9, raw, None)] + [(f"guard {g}", 10**9, raw, g) for g in ((2, 1.0), (3, 0.9), (5, 0.9), (10, 0.9), (5, 0.8))]
    grid += [(f"guard {g} + words seen 2+", 2, best, g) for g in ((3, 0.9), (5, 0.9))]
    for label, n, order, guard in grid:
        words = {w for w, c in seen.items() if c >= n}
        model, count = learn(train, words, order, guard=guard)
        tot, bad = Counter(), Counter()
        for text, labels in test:
            cut = cuts(text, words)
            for a, b in runs(text):
                for i in range(a, b):
                    if labels[i] is not None:
                        tot[min(b - a, 3)] += 1
                        bad[min(b - a, 3)] += predict(model, text, i, cut, order) != labels[i]
        print(f"{label}: {len(words)} words, {count} rules; wrong in runs of 1 / 2 / 3+: " + " / ".join(f"{bad[k]} ({bad[k] / tot[k]:.2%})" for k in (1, 2, 3))
              + f"; all {sum(bad.values())} ({sum(bad.values()) / sum(tot.values()):.2%})", flush=True)
