"""Does the font do what the rules say?  usage: check_rules.py font.ttf rules.json numbers.json labelled.jsonl

20,000 test sentences are read by the font (HarfBuzz) and by a model of it in Python: the number machine where it speaks, the rule table
elsewhere, then SPREAD and PAIR (make_font.py). They must agree on every kanji. Also prints how both views compare with the teacher.
"""

import json
import sys
from collections import Counter

GSUB = __file__.rsplit("/", 3)[0]
sys.path[:0] = [GSUB + "/common", GSUB + "/rule", GSUB + "/check"]
import number_machine as nm
from reader import reader
from rules import ANY, BARE, SENTENCES, is_han, load, predict, runs

font, rules_path, numbers, texts = sys.argv[1:]
whole, cut, have = reader(font)
nm.setup(json.load(open(numbers, encoding="utf-8")))
kana = lambda r: "" if r in ("~", BARE) else r.split("/")[0]  # noqa: E731
drawn = lambda r: all(ord(c) in have for c in kana(r))  # noqa: E731
table = {k: (d, {(t, (a, b)): r for t, a, b, r in rs if drawn(r) and all(c == ANY or ord(c) in have for c in a + b)})
         for k, (d, rs) in json.load(open(rules_path, encoding="utf-8")).items() if ord(k) in have}  # fmt: skip


def model(text):
    number = nm.run(text)
    out = [(number[i] or predict(table, text, i)) if c in table else None for i, c in enumerate(text)]
    i = 0
    while i < len(out):  # SPREAD
        n = int(out[i].split("/")[1]) if out[i] and "/" in out[i] else 1
        if n > 1 and len(text) >= i + n and all(map(is_han, text[i + 1 : i + n])):
            out[i + 1 : i + n] = [None if r is None else "~" for r in out[i + 1 : i + n]]
        elif n > 1:
            out[i], n = BARE, 1
        i += n
    for a, b in runs(text):  # PAIR
        if b - a == 2 and any(r in (None, BARE) for r in out[a:b]):
            out[a:b] = [BARE if r and kana(r) else r for r in out[a:b]]
    return out


test = [(t, lab) for t, lab in load(texts, 20000, SENTENCES) if all(ord(c) in have for c in t)]
total, differ, count = 0, [], {"whole line": Counter(), "Chromium": Counter()}
for text, labels in test:
    want, got = model(text), {"whole line": whole(text), "Chromium": cut(text)}
    for i, c in enumerate(text):
        if want[i] is not None:
            total += 1
            if got["whole line"][i] != want[i]:
                differ.append(f"{text[max(0, i - 4) : i]}[{c}]{text[i + 1 : i + 5]} {want[i]}, font {got['whole line'][i]}")
        if labels[i] is not None and c in table:
            for view, g in got.items():
                count[view]["bare" if g[i] == BARE else "right" if g[i] == labels[i] else "wrong"] += 1
print(f"font == rules: {total - len(differ)}/{total} kanji in {len(test)} sentences", *differ[:10], sep="\n  ")
for view, c in count.items():
    print(f"{view}, against the teacher: " + ", ".join(f"{k} {c[k] / c.total():.2%}" for k in ("right", "wrong", "bare")) + f" of {c.total()} kanji")
sys.exit(bool(differ))
