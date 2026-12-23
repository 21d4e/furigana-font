"""Judge the finished rule table by how names are really read (jmnedict.py), and correct it where a kanji stands beside a kanji.

For a kanji and the kanji beside it (one, then two or more), over all names that have them: is one reading usual, it becomes a rule; are the
names divided and what is shown now is too often wrong, the rule says "no ruby". A rule is refused if it would change any place in
ordinary text (sentences, dictionary words, names already taught) that is read right now.

usage: doubt.py rules.pkl jmnedict.jsonl out-prefix setting[,setting...] ordinary.jsonl ...      setting: teach:support:hide:support, as 0.75:5:0.75:3
"""

import multiprocessing as mp
import pickle
import sys
from collections import Counter, defaultdict

import word_track as wt
from confidence import winner
from kana import canon

BARE = "?"
G = {}
ORDER = [("raw", *t) for t in wt.TEMPLATES]
PLACES = [t for t, o in enumerate(ORDER) if o[1] == "s"]


def same(a, b):
    if a == b or a in ("~", BARE, None) or b in ("~", BARE, None):
        return a == b
    (x, *m), (y, *n) = a.split("/"), b.split("/")
    return m == n and canon(x) == canon(y)


def _doubt(part):
    ordinary, names, table, settings, parts = G["args"]
    guard, votes = defaultdict(set), defaultdict(Counter)  # kanji -> {(template that decides now, contexts)} read right; kanji -> {(template, contexts, reading): times}
    for is_name, data in ((False, ordinary), (True, names)):
        for text, labels in data:
            for i, lab in enumerate(labels):
                c = text[i]
                if lab is None or ord(c) % parts != part or c not in table or not (i and wt.is_han(text[i - 1]) or i + 1 < len(text) and wt.is_han(text[i + 1])):
                    continue
                default, rules = table[c]
                k = winner(rules, text, i, set(), ORDER)
                got = default if k is None else rules[k]
                if not is_name and not same(got, lab):
                    continue
                ks = tuple((t, key) for t, key in wt.keys(text, i, set(), ORDER) if t in PLACES and key[0] + key[1] and all(map(wt.is_han, key[0] + key[1])))
                if is_name:
                    votes[c][-1 if k is None else k[0], ks, got, lab] += 1
                else:
                    guard[c].add((-1 if k is None else k[0], ks, got))
    out = []
    for teach, support, hide, least in settings:
        added, stat = {}, Counter()
        for c, seen in votes.items():
            items = [[top, dict(ks), got, lab, n] for (top, ks, got, lab), n in seen.items()]
            fixed = defaultdict(list)  # (template, context) -> places in ordinary text that a rule there would decide
            for top, ks, got in guard[c]:
                for t, key in ks:
                    if t >= top:
                        fixed[t, key].append(got)
            for t in PLACES:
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
        out.append((added, stat))
    return out


def doubt(ordinary, names, table, settings, procs=4, parts=32):
    """table: {kanji: [default, {(template, context): reading}]} -> for each setting ({(kanji, rule): reading}, what was done)"""
    G["args"] = ordinary, names, table, settings, parts
    res = [({}, Counter()) for _ in settings]
    with mp.get_context("fork").Pool(procs, maxtasksperchild=4) as pool:
        for got in pool.imap(_doubt, range(parts)):
            for (a, s), (b, u) in zip(res, got):
                a.update(b)
                s.update(u)
    return res


if __name__ == "__main__":
    from chromium_view import views
    from distill import load

    rules_path, names_path, prefix, settings, *texts = sys.argv[1:]
    rules = pickle.load(open(rules_path, "rb"))
    table = {k: [rs[0][3], {(t, (a, b)): r for t, a, b, r in rs[1:]}] for k, rs in rules.items()}
    ordinary = views([(t, lab, None) for p in texts for t, lab in (load(p, 130000) if "labelled" in p else load(p))], True)
    names = load(names_path)
    todo = [tuple(map(float, s.split(":"))) for s in settings.split(",")]
    for s, (added, stat) in zip(settings.split(","), doubt(ordinary, names, table, todo)):
        new = {k: [d, dict(rs)] for k, (d, rs) in table.items()}
        for (k, rule), r in added.items():
            new[k][1][rule] = r
        pickle.dump({k: [(-1, "", "", d)] + [(t, a, b, r) for (t, (a, b)), r in rs.items()] for k, (d, rs) in new.items()}, open(f"{prefix}{s.replace(':', '_')}.pkl", "wb"))
        print(s, dict(stat), "rules", sum(len(rs) for _, rs in new.values()), "before", sum(len(rs) for _, rs in table.values()), flush=True)
