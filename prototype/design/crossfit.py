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

G = {}


def bucket(k, n, right):
    """what makes rules alike; k = None for the default reading"""
    size = 0 if n == 0 else 1 if n <= 2 else 2 if n <= 4 else 3 if n <= 10 else 4 if n <= 40 else 5  # both views are counted, so 2 = seen in one word
    p = right / n if n else 0
    return (-1 if k is None else k[0], size, 0 if p < 0.6 else 1 if p < 0.8 else 2 if p < 0.95 else 3 if p < 1 else 4)


def _part(part):
    """everything about the kanji of one part: the model, what it does inside, and what models learned without each fold do on that fold"""
    data, fold_of, order, guard, K, parts = G["args"]
    occ, first = defaultdict(list), {}  # kanji -> [(reading, keys, fold, run, place in the run)]
    for n, (text, labels) in enumerate(data):
        for a, b in wt.runs(text):
            for i in range(a, b):
                c = text[i]
                if ord(c) % parts == part and labels[i] is not None:
                    first.setdefault(c, (n, i))
                    occ[c].append((labels[i], dict(wt.keys(text, i, set(), order)), fold_of[n], text[a:b], i - a))

    def tallies(items, default, table):
        """{rule: [token right, token n, type right, type n]}"""
        out, seen = defaultdict(lambda: [0, 0, 0, 0]), set()
        for lab, ks, _, run, at in items:
            k = max(((t, key) for t, key in ks.items() if (t, key) in table), default=None, key=lambda k: k[0])
            ok = (default if k is None else table[k]) == lab
            c = out[k]
            c[0] += ok
            c[1] += 1
            if (k, run, at, ok) not in seen:
                seen.add((k, run, at, ok))
                c[2] += ok
                c[3] += 1
        return out

    model, inside, own, like = {}, {}, {}, defaultdict(lambda: [0, 0, 0, 0])
    for kanji, items in occ.items():
        model[kanji] = wt.learn_kanji([x[:2] for x in items], order, 1, guard)
        inside.update({(kanji, k): c for k, c in tallies(items, *model[kanji]).items()})
        for j in range(K):
            learn, unseen = [x for x in items if x[2] != j], [x for x in items if x[2] == j]
            if not learn or not unseen:
                continue
            m = wt.learn_kanji([x[:2] for x in learn], order, 1, guard)
            known = tallies(learn, *m)
            for k, c in tallies(unseen, *m).items():
                right, n, *_ = known.get(k, (0, 0, 0, 0))
                for total in (own.setdefault((kanji, k), [0, 0, 0, 0]), like[bucket(k, n, right)]):
                    for i, v in enumerate(c):
                        total[i] += v
    return model, first, inside, own, dict(like)


def crossfit(data, order, guard, K=4, procs=4, parts=32):
    """-> (model on all data, its tallies inside, evidence on unseen parts, {bucket: the same summed}). The kanji do not depend on
    each other, so they are done in parts: fewer in memory at once."""
    from chromium_view import chromium_runs

    folds = [zlib.crc32(d[0].encode()) % K for d in data]
    seen_as = views(data, True)
    of = folds + [f for d, f in zip(data, folds) for a, b in chromium_runs(d[0]) if any(x is not None for x in d[1][a:b])]
    assert len(of) == len(seen_as)
    G["args"] = seen_as, of, order, guard, K, parts
    model, first, inside, own, like = {}, {}, {}, {}, defaultdict(lambda: [0, 0, 0, 0])
    with mp.get_context("fork").Pool(procs, maxtasksperchild=1) as pool:
        for m, f, i, o, lk in pool.imap_unordered(_part, range(parts), chunksize=1):
            model.update(m)
            first.update(f)
            inside.update(i)
            own.update(o)
            for b, c in lk.items():
                like[b] = [x + y for x, y in zip(like[b], c)]
    G.clear()
    return {k: model[k] for k in sorted(model, key=first.get)}, inside, own, dict(like)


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


def confirm(data, model, *args, procs=4, parts=32, **kw):
    """see _confirm; done in parts, as crossfit"""
    G["confirm"] = data, model, args, kw, parts
    out = {}
    with mp.get_context("fork").Pool(procs, maxtasksperchild=1) as pool:
        for d in pool.imap(_confirm_part, range(parts), chunksize=1):
            out.update(d)
    G.clear()
    return out


def _confirm_part(part):
    data, model, args, kw, parts = G["confirm"]
    return _confirm(data, {k: v for k, v in model.items() if ord(k) % parts == part}, *args, **kw)


def _confirm(data, model, unsure, order, seen_in=None, least=2, purity=0.95, itself=True, repair=0.5):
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
