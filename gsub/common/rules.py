"""What a rule is, how rules are learned from labelled text, and which one wins.

A rule looks at up to three characters on each side of a kanji (four in all) and gives its reading:
    (template, (left, right)) -> reading
The template says how many characters are named on each side; a rule of a later template wins over one of an earlier template. The
first three templates name no character, only "any kanji" (ANY). A rule table is {kanji: [default reading, {rule: reading}]}.

Readings as they stand in the tables:
  "とう"       the reading of this kanji
  "はっとり/2"  one reading for this kanji and the next (服部), which could not be split
  "~"          under the reading of the kanji before
  "?" (BARE)   shown without ruby, because no rule is sure enough
"""

import json
import lzma
from collections import Counter, defaultdict

ANY = "*"
BARE = "?"
ALWAYS = "描"  # shows its likeliest reading however unsure that is: 描く is かく or えがく, and either is understood
# (kind, characters to the left, to the right): "c" = any kanji, "s" = the characters themselves. Later = higher priority.
TEMPLATES = [("c", 1, 0), ("c", 0, 1), ("c", 1, 1), ("s", 1, 0), ("s", 0, 1), ("s", 1, 1),
             ("s", 2, 0), ("s", 0, 2), ("s", 2, 1), ("s", 1, 2), ("s", 3, 0), ("s", 0, 3), ("s", 2, 2)]  # fmt: skip
NAMING = [t for t, (kind, *_) in enumerate(TEMPLATES) if kind == "s"]  # the templates that name characters
SENTENCES = 130_000  # of the first text (Tatoeba); the lines after them are kept for testing


def is_han(c):
    return "一" <= c <= "鿿" or "㐀" <= c <= "䶿" or c == "々"


def load(path, limit=None, skip=0):
    """[(text, labels)] of a file written by ask_demo.js or other_text.py; labels[i] is the reading of text[i], None if it is no kanji"""
    out = []
    for n, line in enumerate(lzma.open(path, "rt", encoding="utf-8") if path.endswith(".xz") else open(path, encoding="utf-8")):
        if n < skip:
            continue
        if limit is not None and len(out) >= limit:
            break
        text, labels = [], []
        for base, reading, *_ in json.loads(line)["s"]:
            for k, ch in enumerate(base):
                text.append(ch)
                if not is_han(ch):
                    labels.append(None)
                elif len(base) == 1:
                    labels.append(reading)
                else:  # the teacher could not split this group: the reading sits on its first character
                    labels.append(f"{reading}/{len(base)}" if k == 0 else "~")
        out.append(("".join(text), labels))
    return out


def runs(text):
    """(start, end) of each run of kanji"""
    i = 0
    while i < len(text):
        j = i
        while j < len(text) and is_han(text[j]):
            j += 1
        if j > i:
            yield i, j
        i = max(j, i + 1)


def keys(text, i):
    """every rule that could speak for text[i], from low to high priority: (template, (left, right))"""
    n = len(text)
    for t, (kind, l, r) in enumerate(TEMPLATES):
        if i - l < 0 or i + 1 + r > n:
            continue
        left, right = text[i - l : i], text[i + 1 : i + 1 + r]
        if kind == "s":
            yield t, (left, right)
        elif all(is_han(c) for c in left + right):
            yield t, (ANY * l, ANY * r)


def winner(rules, text, i):
    """the rule that decides text[i], None = the default reading; rules: those of this kanji"""
    return max((k for k in keys(text, i) if k in rules), default=None, key=lambda k: k[0])


def predict(table, text, i):
    if text[i] not in table:
        return None
    default, rules = table[text[i]]
    k = winner(rules, text, i)
    return default if k is None else rules[k]


def learn_kanji(items, guard):
    """items: [(reading, {template: (left, right)})] of one kanji -> default reading, {rule: reading}

    Template by template, a rule is kept if it reads more places right than the rules so far. guard = (support, purity): a rule on one
    neighbour is also kept when it gains nothing but is that sure, so that it outranks the any-kanji rules in text not seen here
    (a kun reading before its okurigana, after any word)."""
    alone = [lab for lab, ks in items if 0 not in ks and 1 not in ks]  # the default is how the kanji reads with no kanji beside it
    default = Counter(alone or [lab for lab, _ in items]).most_common(1)[0][0]
    pred, rules = [default] * len(items), {}
    for t, (kind, l, r) in enumerate(TEMPLATES):
        groups = defaultdict(list)
        for idx, (_, ks) in enumerate(items):
            if t in ks:
                groups[ks[t]].append(idx)
        for key, idxs in groups.items():
            best, hits = Counter(items[j][0] for j in idxs).most_common(1)[0]
            gain = hits - sum(pred[j] == items[j][0] for j in idxs)
            sure = kind == "s" and l + r == 1 and gain >= 0 and hits >= guard[0] and hits >= guard[1] * len(idxs)
            if gain >= 1 or (sure and any(x != best for x in [*rules.values(), default])):
                rules[t, key] = best
                for j in idxs:
                    pred[j] = best
    return default, rules
