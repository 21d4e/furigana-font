"""Experiment: how well do the models read words they never saw, and does a chain over reading types help?

Test: dictionary words held out of training (every 10th headword that the teacher's sentences do not contain either),
read alone. Models:
  table   the rule table of the font (word_track.learn with the cuts of segmenter.py)
  class   the same, plus rules that see the neighbours as classes: kana or kanji, and for a kanji the type of its usual
          reading and the sound that reading ends with (before) or starts with (after)
  chain   the table, plus rules that look at the type of the reading chosen for the kanji just before (left to right):
          "on" (one mora, or two ending in ん い う く き つ ち), "kun" (anything else), "long" (a reading that spans kanji)
Also scored on the usual test sentences, to see what the chain costs there.

usage: unseen.py test.jsonl sentences_with_words.jsonl dictionary_words.jsonl
"""

import sys
import zlib
from collections import Counter

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/feasibility/distill")
import segmenter as sg
import word_track as wt
from distill import ANY, is_han

test_path, sent_path, dict_path = sys.argv[1:]
sents = wt.load(sent_path, 130000)
seen = {t[a:b] for t, _, st in sents if st for a, b in zip(sorted(st), sorted(st)[1:] + [len(t)])}
entries = wt.load(dict_path)
held = [e for e in entries if zlib.crc32(e[0].encode()) % 10 == 0 and e[0] not in seen and not any(e[0] in w for w in ())]
held_set = {e[0] for e in held}
wdata = sents + [e for e in entries if e[0] not in held_set]
words = Counter(t[a:b] for t, _, st in wdata if st for a, b in zip(sorted(st), sorted(st)[1:] + [len(t)]))
cost, unknown = sg.costs(words)
train = [(t, lab) for t, lab, _ in wdata]
test = [(t, lab) for t, lab, _ in wt.load(test_path, 20000, 130000)]
unseen = [(t, lab) for t, lab, _ in held]
SMALL = "ゃゅょぁぃぅぇぉ"


def kind(label):
    if label is None:
        return None
    if "/" in label or label == "~":
        return "long"
    morae = [c for c in label if c not in SMALL]
    return "on" if len(morae) == 1 or (len(morae) == 2 and morae[1] in "んいうくきつち") else "kun"


BASE = [("raw", *t) for t in wt.TEMPLATES[:3]] + [("cut", *t) for t in wt.SEG] + [("raw", *t) for t in wt.TEMPLATES[3:]]
CHAIN = BASE[:3] + [("chain", "k", 1, 0), ("chain", "k", 1, 1)] + BASE[3:]  # just above the any-kanji rules
PREV = {}  # id(text) -> the reading type at each position (the teacher's when learning, the model's own when reading)
plain_keys = wt.keys


def keys(text, i, cut, order):
    yield from plain_keys(text, i, cut, [o if o[0] != "chain" else ("raw", "s", 999, 0) for o in order])
    for t, (view, _, _, r) in enumerate(order):
        if view == "chain" and i > 0 and is_han(text[i - 1]) and i + r < len(text) + (r == 0) and all(is_han(c) for c in text[i + 1 : i + 1 + r]):
            if r == 0 or i + r < len(text):
                yield t, ("<" + PREV[id(text)][i - 1], ANY * r)


DEFAULT = {}  # kanji -> its commonest reading in the training text
ROW = {"k": "かきくけこ", "s": "さしすせそ", "t": "たちつてと", "h": "はひふへほ"}


def before(text, i):
    """the character before, as a class: for a kanji, the type of its usual reading and the sound that reading ends with"""
    if i == 0:
        return "^"
    c = text[i - 1]
    if is_han(c):
        r = DEFAULT.get(c, "")
        return f"{kind(r)}{r[-1] if r[-1:] in 'んくつちきいう' else ''}" if r else "?"
    return "H" if "ぁ" <= c <= "ん" else "K" if "ァ" <= c <= "ヶ" else "o"


def after(text, i):
    """the character after, as a class: for a kanji, the type of its usual reading and the row that reading starts in"""
    if i + 1 >= len(text):
        return "$"
    c = text[i + 1]
    if is_han(c):
        r = DEFAULT.get(c, "")
        return f"{kind(r)}{next((k for k, row in ROW.items() if r[:1] in row), '')}" if r else "?"
    return "H" if "ぁ" <= c <= "ん" else "K" if "ァ" <= c <= "ヶ" else "o"


def keys2(text, i, cut, order):
    yield from keys(text, i, cut, [o if o[0] != "cls" else ("raw", "s", 999, 0) for o in order])
    for t, (view, _, left, right) in enumerate(order):
        if view == "cls":
            yield t, ("{" + before(text, i) if left else "", after(text, i) + "}" if right else "")


wt.keys = keys2
CLS = BASE[:3] + [("cls", "k", 1, 0), ("cls", "k", 0, 1), ("cls", "k", 1, 1)] + BASE[3:]  # just above the any-kanji rules


def score(model, data, order):
    wrong = n = whole = 0
    for text, labels in data:
        cut, ok = sg.segment(text, cost, unknown), True
        PREV[id(text)] = [None] * len(text)
        for i, lab in enumerate(labels):
            if is_han(text[i]):
                got = wt.predict(model, text, i, cut, order) if text[i] in model else None
                PREV[id(text)][i] = kind(got) or "kun"
                if lab is not None:
                    n += 1
                    wrong += got != lab
                    ok &= got == lab
        whole += ok
    return f"{wrong} of {n} kanji wrong ({wrong / n:.2%}), {whole / len(data):.1%} of {len(data)} texts all right"


print(f"{len(train)} texts to learn from, {len(unseen)} held-out words, {len(test)} test sentences")
cuts = {id(t): sg.segment(t, cost, unknown) for t, _ in train}
tally = {}
for t, lab in train:
    for c, x in zip(t, lab):
        if x is not None and "/" not in x and x != "~":
            tally.setdefault(c, Counter())[x] += 1
DEFAULT.update({c: n.most_common(1)[0][0] for c, n in tally.items()})
for name, order in (("table", BASE), ("chain", CHAIN), ("class", CLS)):
    for t, lab in train:
        PREV[id(t)] = [kind(x) or "kun" for x in lab]
    model, count = wt.learn(train, cuts, order, 1, (10, 0.9))
    extra = sum(1 for _, tb in model.values() for (t, _k) in tb if order[t][0] in ("chain", "cls"))
    print(f"{name}: {count} rules ({extra} of the new kind)")
    print(f"  held-out words:  {score(model, unseen, order)}")
    print(f"  test sentences:  {score(model, test, order)}")

# ---- what the held-out errors are (the last model built)
import unicodedata  # noqa: E402

plain = lambda s: "".join(unicodedata.normalize("NFD", c)[0] for c in s)  # noqa: E731  drop the voicing marks
why, examples = Counter(), {}
for text, labels in unseen:
    cut = sg.segment(text, cost, unknown)
    PREV[id(text)] = [None] * len(text)
    for i, lab in enumerate(labels):
        if not is_han(text[i]):
            continue
        got = wt.predict(model, text, i, cut, order) if text[i] in model else None
        PREV[id(text)][i] = kind(got) or "kun"
        if lab is None or got == lab:
            continue
        known = {r for r in [model[text[i]][0], *model[text[i]][1].values()]} if text[i] in model else set()
        if got is None:
            k = "kanji never seen"
        elif "/" in lab or lab == "~" or "/" in got or got == "~":
            k = "a reading that spans kanji (jukujikun) on one side"
        elif plain(got) == plain(lab):
            k = "voicing only (rendaku: か/が, は/ば/ぱ)"
        elif got and lab and got[:-1] == lab[:-1] and "っ" in (got[-1], lab[-1]):
            k = "doubling only (がく/がっ)"
        elif lab not in known:
            k = "the right reading is in no rule of this kanji"
        elif kind(got) != kind(lab):
            k = "on/kun choice"
        else:
            k = "another reading of the same type"
        why[k] += 1
        examples.setdefault(k, []).append(f"{text}[{text[i]}] {got}≠{lab}")
for k, n in why.most_common():
    print(f"{n:5d}  {k}: " + ", ".join(examples[k][:6]))
