"""Second half of doubt.py: the readings a kanji takes beside any kanji at all, judged by names.

Where no rule names the kanji beside it, a kanji takes its usual reading, or a rule for "after any kanji", "before any kanji", "between two".
If that is right for fewer than `hide` of the names that rely on it, it is no longer shown; words, sentences and names we know that were
read right that way get a rule of their own (confirm in crossfit.py).

usage: doubt_wide.py rules.pkl jmnedict.jsonl out-prefix hide[,hide...] ordinary.jsonl ...
"""

import pickle
import sys
from collections import Counter, defaultdict

import word_track as wt
from chromium_view import views
from confidence import winner
from crossfit import confirm
from distill import ANY, load
from doubt import BARE, ORDER, same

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
            k = winner(rules, text, i, set(), ORDER)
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


if __name__ == "__main__":
    rules_path, names_path, prefix, hides, *texts = sys.argv[1:]
    rules = pickle.load(open(rules_path, "rb"))
    table = {k: [rs[0][3], {(t, (a, b)): r for t, a, b, r in rs[1:]}] for k, rs in rules.items()}
    names = load(names_path)
    count = reliance(names, table)
    ordinary = views([(t, lab, None) for p in texts for t, lab in (load(p, 130000) if "labelled" in p else load(p))], True)
    for hide in map(float, hides.split(",")):
        new, doubted = widen(table, count, hide)
        back = confirm(ordinary, new, doubted.__contains__, ORDER)
        for c, rule in doubted:
            new[c][1][rule] = BARE
        for (c, rule), r in back.items():
            new[c][1][rule] = r
        pickle.dump({k: [(-1, "", "", d)] + [(t, a, b, r) for (t, (a, b)), r in rs.items()] for k, (d, rs) in new.items()}, open(f"{prefix}{hide}.pkl", "wb"))
        print(f"{hide}: {len(doubted)} of {sum(n >= LEAST for _, n in count.values())} wide readings doubted, {len(back)} rules bring known words back; "
              f"rules {sum(len(rs) for _, rs in new.values())}, before {sum(len(rs) for _, rs in table.values())}", dict(Counter(t for _, (t, _) in doubted)), flush=True)  # fmt: skip
