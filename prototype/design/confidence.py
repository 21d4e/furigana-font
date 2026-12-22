"""How sure is each rule? Readings of rules that are often wrong are better not shown (HIDE in build_combined.py).

A rule's score = (times right + s) / (times it won + 2s) over the training text; s = how much a rule seen only a few times is distrusted.
usage: confidence.py labelled_with_words.jsonl     compares s, on the model without word cuts, in both views
"""

import sys
from collections import defaultdict

import word_track as wt


def winner(table, text, i, cut, order):
    """key of the rule that decides (None = the default reading); table: {(template, key): reading} of one kanji"""
    return max((k for k in wt.keys(text, i, cut, order) if k in table), default=None, key=lambda k: k[0])


def tally(data, cut_of, tables, order):
    """(kanji, rule) -> [times right, times it won]; tables: kanji -> (default, {rule: reading})"""
    out = defaultdict(lambda: [0, 0])
    for text, labels in data:
        cut = cut_of(text)
        for i, lab in enumerate(labels):
            if lab is not None:
                default, table = tables[text[i]]
                k = winner(table, text, i, cut, order)
                n = out[text[i], k]
                n[0] += (default if k is None else table[k]) == lab
                n[1] += 1
    return out


def score(n, s):
    return (n[0] + s) / (n[1] + 2 * s) if n[1] else 0.0


if __name__ == "__main__":
    from chromium_view import views

    train, test = wt.load(sys.argv[1], 130000), wt.load(sys.argv[1], 20000, 130000)
    order, none = [("raw", *t) for t in wt.TEMPLATES], lambda t: set()
    data = views(train, True)
    model, count = wt.learn(data, {id(t): set() for t, _ in data}, order, 1, (10, 0.9))
    counts = tally(data, none, model, order)
    both = views(test, True)
    parts = {"whole line": both[: len(test)], "Chromium runs": both[len(test) :]}
    res = {}
    for view, part in parts.items():
        res[view] = []
        for text, labels in part:
            for i, lab in enumerate(labels):
                if lab is not None:
                    if text[i] not in model:
                        res[view].append((None, False))
                        continue
                    default, table = model[text[i]]
                    k = winner(table, text, i, set(), order)
                    res[view].append(((text[i], k), (default if k is None else table[k]) == lab))
    for s in (0, 0.25, 0.5, 1, 2):
        sc = {k: score(n, s) for k, n in counts.items()}
        for view, r in res.items():
            got = sorted(((sc.get(k, 0), ok) for k, ok in r), key=lambda x: -x[0])
            line = []
            for share in (0.98, 0.95, 0.90, 0.85):  # same number of readings shown for every s
                top = got[: round(share * len(got))]
                line.append(f"{share:.0%}: {sum(not ok for _, ok in top) / len(top):.2%} (score {top[-1][0]:.3f})")
            print(f"s = {s}, {view}; shown: wrong among them: " + ", ".join(line), flush=True)
