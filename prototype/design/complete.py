"""Known compounds that show ruby on some kanji only: teach the missing reading.

Most of them read differently when more kanji are attached (菓子 かし, but 和菓子 わがし), so the short context looks unsure and the
long ones cannot say "no kanji before". Here the reading the compound has when it stands alone becomes the rule, and known longer
compounds that differ get rules of their own. A place counts only if the ruby already shown on its other kanji is right there:
賃金 is split ちん+ぎん or ちんぎ+ん, and beside ちん only ぎん will do.

With sentences=n (the first n of data are sentences, the rest dictionary words) only sentences vote, and they also overrule a wrong
reading: cut at the kana, 巻き寿司 looks like 寿司 read ずし, and the dictionary has more of those than the sentences have 寿司.
"""

import multiprocessing as mp
from collections import Counter, defaultdict

import word_track as wt
from confidence import winner
from crossfit import restore

BARE = "?"
G = {}


def _complete(part):
    data, table, order, least, purity, spoil, parts, sentences = G["args"]

    def shown(text, i):
        default, rules = table.get(text[i], (BARE, {}))
        k = winner(rules, text, i, set(), order)
        return default if k is None else rules[k]

    han = wt.is_han
    places = [t for t, o in enumerate(order) if o[1] == "s"]
    occ = defaultdict(list)  # kanji -> [[reading, template that decides now, keys, right now, bare now, kanji before, after, bare and fits its neighbours]]
    for n_, (text, labels) in enumerate(data):
        votes_here = sentences is None or n_ in sentences
        for a, b in wt.runs(text):
            if b - a < 2:
                continue
            for i in range(a, b):
                lab, c = labels[i], text[i]
                if lab is None or ord(c) % parts != part or c not in table:
                    continue
                default, rules = table[c]
                k = winner(rules, text, i, set(), order)
                got = default if k is None else rules[k]
                occ[c].append([lab, -1 if k is None else k[0], dict(wt.keys(text, i, set(), order)), got == lab, got == BARE, i - a, b - 1 - i,
                               got == BARE and all(j == i or shown(text, j) in (BARE, labels[j]) for j in range(a, b)), votes_here])  # fmt: skip
    added = {}
    for c, items in occ.items():
        if not any(x[4] if sentences is None else x[8] and not x[3] for x in items):
            continue
        for t in places:
            groups = defaultdict(list)
            for x in items:
                if t in x[2] and x[1] <= t and all(map(han, x[2][t][0] + x[2][t][1])):
                    groups[x[2][t]].append(x)
            for key, xs in groups.items():
                l, r = map(len, key)
                alone = [x for x in xs if x[5] == l and x[6] == r]
                others = [x for x in xs if x[5] != l or x[6] != r]
                if sentences is None:
                    votes = Counter(x[0] for x in alone if x[4] and x[7])
                else:
                    alone = [x for x in alone if x[8]]
                    votes = Counter(x[0] for x in alone)
                    if all(x[3] for x in alone if x[0] == max(votes, key=votes.get)):
                        continue
                if not votes:
                    continue
                lab, n = votes.most_common(1)[0]
                if n < least or n < purity * votes.total():
                    continue
                if sentences is None and sum(x[3] and x[0] != lab for x in alone) > spoil * len(alone):  # kana beside it tell the readings apart already
                    continue
                fixes = {}
                if any(x[0] != lab for x in others):
                    fixes = restore([x[:3] for x in items if sentences is None or x[0] == lab or not (x[5] == l and x[6] == r and x[2].get(t) == key)], t, key, lab, len(order))  # judged by every place of the kanji: a fix need not hold this context
                    if fixes is None:  # some cannot be told apart: accept only if nothing right now is lost
                        if any(x[3] and x[0] != lab for x in (xs if sentences is None else others)):
                            continue
                        fixes = {}
                added[c, (t, key)] = lab
                for q, v in fixes.items():
                    added.setdefault((c, q), v)
                for x in items:
                    q = max((q for q in fixes if x[2].get(q[0]) == q[1] and q[0] >= x[1]), default=None)
                    if q is not None:
                        x[1], x[3], x[4] = q[0], x[0] == fixes[q], False
                    elif x[2].get(t) == key and x[1] <= t:
                        x[1], x[3], x[4] = t, x[0] == lab, False
    return added


def complete(data, table, order, least=2, purity=0.6, spoil=0.2, procs=4, parts=32, sentences=None):
    """data: views; table: {kanji: [default, {(template, context): reading}]} as shown -> {(kanji, (template, context)): reading}"""
    G["args"] = data, table, order, least, purity, spoil, parts, sentences
    out = {}
    with mp.get_context("fork").Pool(procs, maxtasksperchild=4) as pool:
        for d in pool.imap(_complete, range(parts)):
            out.update(d)
    return out
