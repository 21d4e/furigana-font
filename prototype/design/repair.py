"""Experiment: a second pass that repairs readings from the readings its neighbours got (transformation-based learning).

In the font the neighbour of a kanji, once read, is the glyph of that reading, so a later lookup can see it for free.
Pass 1 = the rule table. Pass 2, left to right, sees the reading chosen before (already repaired) and the reading chosen
after (not yet), each as a class: how it ends (ん く つ ち き, other) or the row it starts in (k s t h, other), kana, edge.
  generic repairs  for any kanji that has the changed reading: double the end (あく -> あっ), undo it, voice the start
                   (はこ -> ばこ), half-voice it (ほん -> ぽん), unvoice it
  own repairs      for one kanji and the reading it got: take another of its readings
Rules are learned from what pass 1 gets wrong on text it did not learn from (two halves, each read by a table learned on
the other), and kept when they fix at least MIN more than they break. Same held-out words as unseen.py.

usage: repair.py test.jsonl sentences_with_words.jsonl dictionary_words.jsonl
"""

import sys
import zlib
from collections import Counter, defaultdict

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/feasibility/distill")
import segmenter as sg
import word_track as wt
from distill import is_han

MIN = 3
test_path, sent_path, dict_path = sys.argv[1:]
sents = wt.load(sent_path, 130000)
seen = {t[a:b] for t, _, st in sents if st for a, b in zip(sorted(st), sorted(st)[1:] + [len(t)])}
entries = wt.load(dict_path)
held = [e for e in entries if zlib.crc32(e[0].encode()) % 10 == 0 and e[0] not in seen]
held_set = {e[0] for e in held}
wdata = sents + [e for e in entries if e[0] not in held_set]
words = Counter(t[a:b] for t, _, st in wdata if st for a, b in zip(sorted(st), sorted(st)[1:] + [len(t)]))
cost, unknown = sg.costs(words)
train = [(t, lab) for t, lab, _ in wdata]
test = [(t, lab) for t, lab, _ in wt.load(test_path, 20000, 130000)]
unseen = [(t, lab) for t, lab, _ in held]
ORDER = [("raw", *t) for t in wt.TEMPLATES[:3]] + [("cut", *t) for t in wt.SEG] + [("raw", *t) for t in wt.TEMPLATES[3:]]
VOICE = dict(zip("かきくけこさしすせそたちつてとはひふへほ", "がぎぐげござじずぜぞだぢづでどばびぶべぼ"))
HALF = dict(zip("はひふへほ", "ぱぴぷぺぽ"))
UNVOICE = {v: k for k, v in list(VOICE.items()) + list(HALF.items())}
ROW = {"k": "かきくけこ", "s": "さしすせそ", "t": "たちつてと", "h": "はひふへほ"}
known = defaultdict(set)  # kanji -> the readings it has glyphs for
for t, lab in train:
    for c, r in zip(t, lab):
        if r is not None:
            known[c].add(r)


def first_pass(model, text):
    cut = sg.segment(text, cost, unknown)
    return [wt.predict(model, text, i, cut, ORDER) if c in model else None for i, c in enumerate(text)]


def ends(text, got, i):
    if i < 0:
        return "^"
    r = got[i]
    if not is_han(text[i]) or r is None:
        return "kana"
    return "long" if "/" in r or r == "~" else r[-1] if r and r[-1] in "んくつちき" else "-"


def starts(text, got, i):
    if i >= len(text):
        return "$"
    r = got[i]
    if not is_han(text[i]) or r is None:
        return "kana"
    return "long" if "/" in r or r == "~" else next((k for k, row in ROW.items() if r[:1] in row), "-")


def changes(c, r):
    """the generic repairs this reading of this kanji can take: {name: new reading}"""
    out = {}
    if r and "/" not in r and r != "~":
        if r[-1] in "くつちき" and r[:-1] + "っ" in known[c]:
            out["double"] = r[:-1] + "っ"
        if r[-1] == "っ":
            back = [r[:-1] + x for x in "くつちき" if r[:-1] + x in known[c]]
            if len(back) == 1:
                out["undouble"] = back[0]
        for name, table in (("voice", VOICE), ("half", HALF), ("unvoice", UNVOICE)):
            if r[0] in table and table[r[0]] + r[1:] in known[c]:
                out[name] = table[r[0]] + r[1:]
    return out


def contexts(text, got, i):
    a, b = ends(text, got, i - 1), starts(text, got, i + 1)
    return [(a, b), (a, "*"), ("*", b)]


def learn(cases):
    """cases: (text, labels, readings of pass 1). -> {key: (new reading or repair name)}"""
    tally = defaultdict(Counter)  # key -> what the right answer would have needed
    for text, labels, got in cases:
        got = list(got)
        for i, lab in enumerate(labels):
            if lab is None or not got[i]:
                continue
            ch = changes(text[i], got[i])
            need = next((n for n, r in ch.items() if r == lab), None)
            for ctx in contexts(text, got, i):
                for n in ch:
                    tally["any", n, got[i][-1] if n == "double" else "", ctx][n == need, got[i] == lab] += 1
                tally["own", text[i], got[i], ctx][lab] += 1
            got[i] = lab  # the pass goes left to right: what is before has been repaired
    rules = {}
    for key, n in tally.items():
        if key[0] == "any":
            fixes, breaks = n[True, False], n[False, True]
            if fixes - breaks >= MIN:
                rules[key] = (key[1], fixes - breaks)
        else:
            best, hits = n.most_common(1)[0]
            if best != key[2] and hits - n[key[2]] >= MIN:
                rules[key] = (best, hits - n[key[2]])
    return rules


def second_pass(rules, text, got):
    got = list(got)
    for i, c in enumerate(text):
        if not got[i] or not is_han(c):
            continue
        ch, best = changes(c, got[i]), None
        for rank, ctx in enumerate(contexts(text, got, i)):  # the context with both sides first; a kanji's own repair before a generic one
            new = rules.get(("own", c, got[i], ctx))
            if new and new[0] in known[c]:
                best = max(best or (0, 0, ""), (1 if rank == 0 else 0, 1, new[0]))
            for n in ch:
                if ("any", n, got[i][-1] if n == "double" else "", ctx) in rules:
                    best = max(best or (0, 0, ""), (1 if rank == 0 else 0, 0, ch[n]))
        if best:
            got[i] = best[2]
    return got


def score(model, rules, data):
    w1 = w2 = n = fixed = broken = 0
    for text, labels in data:
        a = first_pass(model, text)
        b = second_pass(rules, text, a)
        for x, y, lab in zip(a, b, labels):
            if lab is not None:
                n += 1
                w1 += x != lab
                w2 += y != lab
                fixed += x != lab and y == lab
                broken += x == lab and y != lab
    return f"pass 1 {w1} wrong ({w1 / n:.2%}) -> pass 2 {w2} wrong ({w2 / n:.2%}); fixed {fixed}, broke {broken}, of {n} kanji"


halves = [[x for k, x in enumerate(train) if k % 2 == h] for h in (0, 1)]
cases = []
for h in (0, 1):
    m, _ = wt.learn(halves[1 - h], {id(t): sg.segment(t, cost, unknown) for t, _ in halves[1 - h]}, ORDER, 1, (10, 0.9))
    cases += [(t, lab, first_pass(m, t)) for t, lab in halves[h]]
rules = learn(cases)
kinds = Counter(k[0] if k[0] == "own" else k[1] for k in rules)
print(f"{len(rules)} repair rules: {dict(kinds)}")
for key, (new, gain) in sorted(((k, v) for k, v in rules.items() if k[0] == "any"), key=lambda kv: -kv[1][1])[:12]:
    print(f"  {key[1]}{' of ' + key[2] if key[2] else ''}, after {key[3][0]}, before {key[3][1]}: gain {gain}")
model, count = wt.learn(train, {id(t): sg.segment(t, cost, unknown) for t, _ in train}, ORDER, 1, (10, 0.9))
print(f"table: {count} rules")
print("held-out words:", score(model, rules, unseen))
print("test sentences:", score(model, rules, test))
generic = {k: v for k, v in rules.items() if k[0] == "any"}
print(f"generic repairs only ({len(generic)} rules):")
print("  held-out words:", score(model, generic, unseen))
print("  test sentences:", score(model, generic, test))
