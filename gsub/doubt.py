"""Judge the finished rule table by how names are really read (jmnedict.py), and correct it where a kanji stands beside a kanji.

For a kanji and the kanji beside it (one, then two or more), over all names that have them: is one reading usual, it becomes a rule; are the
names divided and what is shown now is too often wrong, the rule says "no ruby". A rule is refused if it would change any place in
ordinary text (sentences, dictionary words, names already taught) that is read right now.

reliance() and widen() do the same for the readings a kanji takes beside any kanji at all: where no rule names the kanji beside it, it takes its
usual reading, or a rule for "after any kanji", "before any kanji", "between two". If that is right for fewer than `hide` of the names that
rely on it, it is no longer shown; words, sentences and names we know that were read right that way get a rule of their own (confirm in
crossfit.py).
"""

from collections import Counter, defaultdict

from forked import forked
from kana import canon
from rules import ANY, BARE, NAMING, is_han, keys, winner

G = {}


def same(a, b):
    if a == b or a in ("~", BARE, None) or b in ("~", BARE, None):
        return a == b
    (x, *m), (y, *n) = a.split("/"), b.split("/")
    return m == n and canon(x) == canon(y)


def _doubt(part):
    ordinary, names, table, (teach, support, hide, least), parts = G["args"]
    guard, votes = defaultdict(set), defaultdict(Counter)  # kanji -> {(template that decides now, contexts)} read right; kanji -> {(template, contexts, reading): times}
    for is_name, data in ((False, ordinary), (True, names)):
        for text, labels in data:
            for i, lab in enumerate(labels):
                c = text[i]
                if lab is None or ord(c) % parts != part or c not in table or not (i and is_han(text[i - 1]) or i + 1 < len(text) and is_han(text[i + 1])):
                    continue
                default, rules = table[c]
                k = winner(rules, text, i)
                got = default if k is None else rules[k]
                if not is_name and not same(got, lab):
                    continue
                ks = tuple((t, key) for t, key in keys(text, i) if t in NAMING and key[0] + key[1] and all(map(is_han, key[0] + key[1])))
                if is_name:
                    votes[c][-1 if k is None else k[0], ks, got, lab] += 1
                else:
                    guard[c].add((-1 if k is None else k[0], ks, got))
    added, stat = {}, Counter()
    for c, seen in votes.items():
        items = [[top, dict(ks), got, lab, n] for (top, ks, got, lab), n in seen.items()]
        fixed = defaultdict(list)  # (template, context) -> places in ordinary text that a rule there would decide
        for top, ks, got in guard[c]:
            for t, key in ks:
                if t >= top:
                    fixed[t, key].append(got)
        for t in NAMING:
            groups = defaultdict(list)
            for x in items:
                if x[0] <= t and t in x[1]:
                    groups[x[1][t]].append(x)
            for key, xs in groups.items():
                n = sum(x[4] for x in xs)
                right = sum(x[4] for x in xs if same(x[2], x[3]))
                lab, best = Counter({r: sum(x[4] for x in xs if x[3] == r) for r in dict.fromkeys(x[3] for x in xs)}).most_common(1)[0]
                shown = sum(x[4] for x in xs if x[2] != BARE)
                if best >= teach * n and n >= support and best > right:
                    new = lab
                elif shown and right < hide * shown and n >= least:
                    new = BARE
                else:
                    continue
                if any(not same(g, new) for g in fixed[t, key]):
                    stat["refused"] += 1
                    continue
                added[c, (t, key)] = new
                stat["bare" if new == BARE else "taught"] += 1
                for x in xs:
                    x[0], x[2] = t, new
    return added, stat


def doubt(ordinary, names, table, setting, procs=None, parts=32):
    """setting: (teach, support, hide, support) -> {(kanji, rule): reading}, what was done"""
    G["args"] = ordinary, names, table, setting, parts
    added, stat = {}, Counter()
    for a, s in forked(_doubt, parts, procs):
        added.update(a)
        stat.update(s)
    return added, stat



# ---- the readings a kanji takes beside any kanji at all

LEAST = 5  # names that must rely on a reading before it is judged
WIDE = {0: (ANY, ""), 1: ("", ANY), 2: (ANY, ANY)}


def reliance(names, table):
    """(kanji, place: 0 after, 1 before, 2 between kanji) -> [right, shown] over the names no closer rule decides"""
    out = defaultdict(lambda: [0, 0])
    for text, labels in names:
        for i, lab in enumerate(labels):
            c = text[i]
            if lab is None or c not in table or len(text) < 2:
                continue
            default, rules = table[c]
            k = winner(rules, text, i)
            got = default if k is None else rules[k]
            if (k is None or k[0] <= 2) and got != BARE:
                n = out[c, 1 if i == 0 else 0 if i == len(text) - 1 else 2]
                n[0] += same(got, lab)
                n[1] += 1
    return out


def widen(table, count, hide):
    """-> (table with the doubted places spelled out as rules, the set of them)"""
    new, doubted = {k: [d, dict(rs)] for k, (d, rs) in table.items()}, set()
    for (c, t), (right, n) in count.items():
        if n >= LEAST and right < hide * n:
            default, rules = table[c]
            get = lambda u: rules.get((u, WIDE[u]))  # noqa: B023, E731
            now = get(t) or (get(1) or get(0) if t == 2 else None) or default
            new[c][1][t, WIDE[t]] = now
            doubted.add((c, (t, WIDE[t])))
            if t < 2 and get(2) is None:  # between two kanji nothing changes unless that is doubted itself
                new[c][1].setdefault((2, WIDE[2]), get(1) or get(0) or default)
    return new, doubted

