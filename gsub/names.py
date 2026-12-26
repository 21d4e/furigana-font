"""Names taught on top of a finished rule table, so that their odd readings do not lower what ordinary words get.

teach(): for names it reads wrong or bare, rules on the kanji
beside, shortest first. A rule is refused if it would spoil any place in the ordinary text that is read right now.
"""

from collections import Counter, defaultdict

from forked import forked
from rules import NAMING, is_han, keys, winner

G = {}


def _teach(part):
    ordinary, names, table, support, parts = G["args"]
    occ = defaultdict(list)  # kanji -> [reading wanted, template that decides now, keys, right now, is a name]
    for is_name, data in ((False, ordinary), (True, names)):
        for text, labels in data:
            for i, lab in enumerate(labels):
                c = text[i]
                if lab is None or ord(c) % parts != part or c not in table:
                    continue
                default, rules = table[c]
                k = winner(rules, text, i)
                ks = {t: key for t, key in keys(text, i) if t in NAMING and (key[0] + key[1]) and all(map(is_han, key[0] + key[1]))}
                if ks:
                    occ[c].append([lab, -1 if k is None else k[0], ks, (default if k is None else rules[k]) == lab, is_name])
    added = {}
    for c, items in occ.items():
        if not any(x[4] and not x[3] for x in items):
            continue
        for t in NAMING:
            groups = defaultdict(list)
            for x in items:
                if x[1] <= t and t in x[2]:
                    groups[x[2][t]].append(x)
            for key, xs in groups.items():
                want = Counter(x[0] for x in xs if x[4] and not x[3])
                if not want:
                    continue
                lab, n = want.most_common(1)[0]
                spoiled = [x for x in xs if x[3] and x[0] != lab]
                if any(not x[4] for x in spoiled) or n <= len(spoiled):
                    continue
                if len(key[0] + key[1]) == 1 and sum(x[0] == lab for x in xs) < max(2 * support, 0.8 * len(xs)):  # every name is there twice (views)
                    continue
                added[c, (t, key)] = lab
                for x in xs:
                    x[1], x[3] = t, x[0] == lab
    return added


def teach(ordinary, names, table, support=1, procs=None, parts=32):
    """ordinary, names: views -> {(kanji, (template, context)): reading}. support: names that must agree before one kanji beside is enough"""
    G["args"] = ordinary, names, table, support, parts
    out = {}
    for d in forked(_teach, parts, procs):
        out.update(d)
    return out
