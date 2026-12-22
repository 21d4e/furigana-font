"""How sure is a rule of text it has not seen? The training text is cut into K parts; rules learned on the others are tried on each part.

A rule's evidence is what it did on unseen parts. Many rules (those that hold one word) never met any, so they start from what
rules like them did: the same template, a like number of wins and purity in training.
  score = (right + m * prior) / (n + m)
Counted per occurrence ("token") or per different kanji run ("type": a common word counts once, so new words weigh more).
"""

import multiprocessing as mp
import zlib
from collections import Counter, defaultdict

import word_track as wt
from chromium_view import views
from confidence import winner

G = {}


def bucket(k, n, right):
    """what makes rules alike; k = None for the default reading"""
    size = 0 if n == 0 else 1 if n <= 2 else 2 if n <= 4 else 3 if n <= 10 else 4 if n <= 40 else 5  # both views are counted, so 2 = seen in one word
    p = right / n if n else 0
    return (-1 if k is None else k[0], size, 0 if p < 0.6 else 1 if p < 0.8 else 2 if p < 0.95 else 3 if p < 1 else 4)


def tallies(data, model, order):
    """{(kanji, rule): [token right, token n, type right, type n]}"""
    out, seen = defaultdict(lambda: [0, 0, 0, 0]), set()
    for text, labels in data:
        for a, b in wt.runs(text):
            run = text[a:b]
            for i in range(a, b):
                lab = labels[i]
                if lab is None or text[i] not in model:
                    continue
                default, table = model[text[i]]
                k = winner(table, text, i, set(), order)
                ok = (default if k is None else table[k]) == lab
                c = out[text[i], k]
                c[0] += ok
                c[1] += 1
                if (text[i], k, run, i - a, ok) not in seen:
                    seen.add((text[i], k, run, i - a, ok))
                    c[2] += ok
                    c[3] += 1
    return dict(out)


def _fold(j):
    data, order, guard, K = G["args"]
    if j is None:
        full = views(data, True)
        model, _ = wt.learn(full, {id(t): set() for t, _ in full}, order, 1, guard)
        return model, tallies(full, model, order)
    is_out = [zlib.crc32(d[0].encode()) % K == j for d in data]
    learn, unseen = (views([d for d, o in zip(data, is_out) if o == side], True) for side in (False, True))
    model, _ = wt.learn(learn, {id(t): set() for t, _ in learn}, order, 1, guard)
    inside = tallies(learn, model, order)
    out = {}
    for key, c in tallies(unseen, model, order).items():
        right, n, *_ = inside.get(key, (0, 0, 0, 0))
        out[key] = bucket(key[1], n, right), c
    return out


def crossfit(data, order, guard, K=4, procs=4):
    """-> (model on all data, its tallies inside, evidence on unseen parts, {bucket: the same summed})"""
    G["args"] = data, order, guard, K
    with mp.get_context("fork").Pool(procs, maxtasksperchild=1) as pool:
        (model, inside), *folds = [r.get() for r in [pool.apply_async(_fold, (j,)) for j in [None, *range(K)]]]
    own, like = defaultdict(lambda: [0, 0, 0, 0]), defaultdict(lambda: [0, 0, 0, 0])
    for f in folds:
        for key, (b, c) in f.items():
            for i, v in enumerate(c):
                own[key][i] += v
                like[b][i] += v
    return model, inside, dict(own), dict(like)


def scorer(inside, own, like, kind="type", m=2.0):
    o = 2 if kind == "type" else 0

    def score(key):
        c = inside.get(key, (0, 0, 0, 0))
        b = like.get(bucket(key[1], c[1], c[0]), (0, 0, 0, 0))
        prior = (b[o] + 1) / (b[o + 1] + 2)
        r = own.get(key, (0, 0, 0, 0))
        return (r[o] + m * prior) / (r[o + 1] + m)

    return score


def restore(items, t, key, lab, size):
    """rules with longer contexts for the places a new rule (t, key) -> lab would misread; None if more than 5% cannot be told apart"""
    here = [x for x in items if x[2].get(t) == key]
    fixes, left = {}, [x for x in here if x[0] != lab and x[1] <= t]
    for q in range(t + 1, size):
        for k in sorted({x[2][q] for x in left if q in x[2]}):
            labs = {x[0] for x in items if x[2].get(q) == k and x[1] <= q}
            if len(labs) == 1:
                fixes[q, k] = labs.pop()
        left = [x for x in left if (q, x[2].get(q)) not in fixes]
    return None if len(left) > 0.05 * len(here) else fixes


def confirm(data, model, unsure, order, seen_in=None, least=2, purity=0.95, itself=True, repair=0.5):
    """Rules that bring back what a hidden rule got right in text we know: 筆 + any kanji is right about half the time for new
    words, but 筆者 is known. For each such place the shortest context that is (nearly) always read this way becomes a rule:
    kanji beside it first (the word), then any characters. itself: a hidden rule that names a character may be such a context.
    repair: a word may be this impure (男子 is だんし, but 美男子 びなんし) if longer contexts then restore what it breaks.

    data: views the rules were learned from; seen_in: views whose words are worth a rule (all of data when None)
    unsure((kanji, rule)): is the rule hidden?   -> {(kanji, (template, context)): reading}"""
    wanted = {id(t) for t, _ in seen_in} if seen_in is not None else None
    occ = defaultdict(list)  # kanji -> [(reading, template of the winner, keys, hidden and right and worth it)]
    for text, labels in data:
        for i, lab in enumerate(labels):
            if lab is None or text[i] not in model:
                continue
            default, table = model[text[i]]
            ks = dict(wt.keys(text, i, set(), order))
            k = max((t for t, key in ks.items() if (t, key) in table), default=None)
            rule = None if k is None else (k, ks[k])
            got = default if k is None else table[rule]
            occ[text[i]].append((lab, -1 if k is None else k, ks, got == lab and unsure((text[i], rule)) and (wanted is None or id(text) in wanted)))
    added = {}
    for kanji, items in occ.items():
        if not any(x[3] for x in items):
            continue
        done = [False] * len(items)
        for word in (True, False):
            for t in [t for t, o in enumerate(order) if o[1] == "s"]:  # the templates that name characters, short to long
                groups = defaultdict(list)
                for n, (_, top, ks, _) in enumerate(items):
                    if t in ks and not done[n] and (top < t or itself and top == t) and all(map(wt.is_han, ks[t][0] + ks[t][1])) == word:
                        groups[ks[t]].append(n)
                for key, ns in groups.items():
                    want = [items[n][0] for n in ns if items[n][3]]
                    if not want or len(ns) < least:
                        continue
                    lab = Counter(want).most_common(1)[0][0]  # ties: the first seen, so that builds repeat
                    good = sum(items[n][0] == lab for n in ns)
                    fixes = {}
                    if good < purity * len(ns):
                        if not word or not repair or good < repair * len(ns):
                            continue
                        fixes = restore(items, t, key, lab, len(order))
                        if fixes is None:
                            continue
                    added[kanji, (t, key)] = lab
                    for q, r in fixes.items():
                        added.setdefault((kanji, q), r)
                    for n in ns:
                        done[n] = True
    return added
