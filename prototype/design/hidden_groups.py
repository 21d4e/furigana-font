"""The readings taught as "no ruby", by word and by what Mecari read there.

usage: hidden_groups.py out.json now=before.jsonl ...
Writes the places: [word, Mecari's reading, left, right, file, line, character].
"""

import json
import re
import sys
from collections import Counter

HAN = re.compile("[一-鿿㐀-䶿々]")


def words(s):
    got, at = [], 0
    for k, r, first in s:
        r = "" if r == "∅" else r
        if first or not got:
            got.append([at, k, r if HAN.search(k) else k])
        else:
            got[-1][1] += k
            got[-1][2] += r if HAN.search(k) else k
        at += len(k)
    return got


if __name__ == "__main__":
    places, many = [], Counter()
    for arg in sys.argv[2:]:
        now, before = arg.split("=")
        for n, (a, b) in enumerate(zip(open(now), open(before))):
            if '"?' not in a:
                continue
            a, b = json.loads(a), json.loads(b)
            assert a["t"] == b["t"]
            old = {(x, w): r for x, w, r in words(b["s"])}
            for x, w, r in words(a["s"]):
                if "?" in r and HAN.search(w):
                    t = a["t"]
                    was = old.get((x, w), "")
                    places.append([w, was, t[max(0, x - 40) : x], t[x + len(w) : x + len(w) + 40], now, n, x])
                    many[w, was] += 1
    json.dump(places, open(sys.argv[1], "w"), ensure_ascii=False)
    print(len(places), "places,", len(many), "pairs")
