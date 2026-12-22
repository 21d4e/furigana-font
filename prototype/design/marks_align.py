"""Can the tool make the marks from the Rust Mecari alone? It gives words and their readings; a mark needs the reading of each kanji.
A word is split so that every kanji takes a reading the font knows (the fewest leftovers, then the most usual readings), and
compared with the browser demo's own split.

usage: marks_align.py font.ttf labelled.jsonl rust_tokens.jsonl     (tokens of sentences 130,001-150,000)
"""

import json
import sys
from collections import Counter
from functools import lru_cache

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/feasibility/distill")
from distill import is_han, load

font, data, tokens = sys.argv[1:]
marks = json.load(open(font + ".names.json"))["marks"]
freq = {}
for t, lab in load(data, 130000):
    for c, x in zip(t, lab):
        if x is not None:
            freq.setdefault(c, Counter())[x] += 1
hira = lambda s: "".join(chr(ord(c) - 96) if "ァ" <= c <= "ヶ" else c for c in s)  # noqa: E731


def split(word, reading):
    """labels like the teacher's, or None"""
    word, reading = hira(word), hira(reading).replace(" ", "")

    @lru_cache(None)
    def go(i, j):  # (cost, labels) of word[i:] read as reading[j:]
        if i == len(word):
            return (0.0, ()) if j == len(reading) else None
        c, best = word[i], None
        if not is_han(c):
            if reading[j : j + 1] == c or (c == "は" and reading[j : j + 1] == "わ") or (reading[j : j + 1] == "ー" and c in "あいうえお"):
                r = go(i + 1, j + 1)
                return r and (r[0], (None, *r[1]))
            return None
        total = sum(freq.get(c, {}).values()) + 1
        for r, n in freq.get(c, {}).items():
            if r == "~":
                continue
            kana, _, k = r.partition("/")
            k = int(k or 1)
            if reading.startswith(kana, j) and all(map(is_han, word[i : i + k])) and i + k <= len(word) and r in marks.get(c, {}):
                rest = go(i + k, j + len(kana))
                if rest:
                    import math

                    cost = rest[0] - math.log(n / total) + 3 * (k - 1)
                    if best is None or cost < best[0]:
                        best = (cost, (r, *["~"] * (k - 1), *rest[1]))
        return best

    r = go(0, 0)
    return r and r[1]


same = total = failed = other_word = 0
fails, diffs = Counter(), Counter()
for (text, labels), line in zip(load(data, 20000, 130000), open(tokens, encoding="utf-8")):
    d = json.loads(line)
    if d["t"] != text or sum(len(w) for w, *_ in d["s"]) != len(text):  # the words come with their widths normalised (？ -> ?)
        other_word += 1
        continue
    pos = 0
    for w, r, *_ in d["s"]:
        w, want = text[pos : pos + len(w)], labels[pos : pos + len(w)]
        pos += len(w)
        n = sum(x is not None for x in want)
        if not n:
            continue
        total += n
        got = split(w, r)
        if got is None:
            failed += n
            fails[f"{w} {r}"] += n
            continue
        ok = sum(x is not None and x == y for x, y in zip(want, got))
        same += ok
        if ok < n:
            diffs[f"{w}: {want} / {list(got)}"] += n - ok
print(f"{total} kanji: same as the demo {same} ({same / total:.2%}), different {total - same - failed}, no split {failed}; {other_word} sentences skipped")
print("no split:", fails.most_common(12))
print("different:", *diffs.most_common(14), sep="\n   ")
