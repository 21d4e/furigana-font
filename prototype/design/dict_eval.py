"""What do dictionary words add, and whose readings should they carry? The model, trained on both views, with unsure readings hidden.

usage: dict_eval.py labelled.jsonl words.jsonl policy   policy: none | teacher | agree | dictionary   [s]
  teacher     every word, read by the teacher
  agree       only words where the teacher's reading is one of the dictionary's
  dictionary  the same, and where they differ the dictionary's reading, if it has exactly one
One word in ten that no training sentence contains is kept out, and scored by the dictionary's readings: the first test without the teacher.
"""

import json
import sys
import zlib
from collections import Counter

import word_track as wt
from chromium_view import views
from confidence import score, tally, winner
from kana import canon

data, words_path, policy = sys.argv[1:4]
S = float(sys.argv[4]) if len(sys.argv) > 4 else 0.5
han = wt.is_han
train, test = wt.load(data, 130000), wt.load(data, 20000, 130000)
grams = {t[a:b][i : i + n] for t, _, _ in train for a, b in wt.runs(t) for n in range(2, 9) for i in range(b - a - n + 1)}


def labels(s):
    out = []
    for base, r, *_ in s:
        out += [None if not han(c) else r if len(base) == 1 else f"{r}/{len(base)}" if k == 0 else "~" for k, c in enumerate(base)]
    return out


held, extra = [], []
for line in open(words_path, encoding="utf-8"):
    d = json.loads(line)
    t = d["t"]
    if all(map(han, t)) and t not in grams and zlib.crc32(t.encode()) % 10 == 0:
        held.append(d)
    elif policy == "teacher" or policy in ("agree", "dictionary") and d["same"]:
        extra.append((t, labels(d["s"]), None))
    elif policy == "dictionary" and "alt" in d:
        extra.append((t, labels(d["alt"]), None))
order = [("raw", *t) for t in wt.TEMPLATES]
full = views(train + extra, True)
model, count = wt.learn(full, {id(t): set() for t, _ in full}, order, 1, (10, 0.9))
counts = tally(full, lambda t: set(), model, order)
sure = {k: score(n, S) for k, n in counts.items()}


def read(text, i):  # (reading, how sure)
    if text[i] not in model:
        return None, 0
    default, table = model[text[i]]
    k = winner(table, text, i, set(), order)
    return (default if k is None else table[k]), sure.get((text[i], k), 0)


head = f"{policy}, s = {S}: {len(extra)} words, {count} rules, {len({(k, r) for k, (d, t) in model.items() for r in [d, *t.values()]})} (kanji, reading) pairs"
print(head)
both = views(test, True)
for name, part in (("whole line", both[: len(test)]), ("Chromium runs", both[len(test) :])):
    for hide in (0, 0.8):
        c = Counter()
        for text, lab in part:
            for i, x in enumerate(lab):
                if x is not None:
                    r, p = read(text, i)
                    k = min(3, next(b - a for a, b in wt.runs(text) if a <= i < b))
                    c["n"] += 1
                    c["bare"] += p < hide and r != "~"
                    if not (p < hide and r != "~") and r != x:
                        c["wrong"] += 1
                        c[k] += 1
        print(f"  {name}, hide below {hide}: shown {1 - c['bare'] / c['n']:.1%}, wrong {c['wrong']} of {c['n']} kanji (runs of 1 / 2 / 3+: {c[1]} / {c[2]} / {c[3]})")
for name, part in (("held-out words", held), ("held-out common words", [d for d in held if d["common"]])):
    for hide in (0, 0.8):
        c = Counter()
        for d in part:
            t, gold = d["t"], {canon(g) for g in d["gold"]}
            got = [read(t, i) for i in range(len(t))]
            if any(p < hide and r != "~" for r, p in got):
                c["part or all bare"] += 1
            else:
                c["right" if canon("".join("" if r in (None, "~") else r.split("/")[0] for r, _ in got)) in gold else "wrong"] += 1
        n = len(part)
        print(f"  {name} ({n}), hide below {hide}: " + ", ".join(f"{k} {c[k] / n:.1%}" for k in ("right", "wrong", "part or all bare")))
teacher = Counter(d["same"] for d in held)
print(f"  the teacher itself on the held-out words: right {teacher[True] / len(held):.1%}")
