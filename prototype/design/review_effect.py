"""How much of the teaching text the reviews changed.  usage: review_effect.py before.jsonl=after.jsonl ...     counts words with kanji, by what happened to their reading"""

import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from distill import is_han, load
from doubtful import tokens


def one(pair):
    a, b = pair.split("=")
    n = Counter()
    lines = {}
    for line, (t, lab) in zip(open(b, encoding="utf-8"), load(b), strict=True):
        lines.setdefault(t, lab)
    for line, (t, lab) in zip(open(a, encoding="utf-8"), load(a), strict=True):
        new = lines.get(t)
        if new is None:
            n["sentences not in both"] += 1
            continue
        n["sentences"] += 1
        same = new == lab
        for at, w, r in tokens(json.loads(line)["s"]):
            if not any(map(is_han, w)):
                continue
            n["words"] += 1
            if not same and new[at : at + len(w)] != lab[at : at + len(w)]:
                n["hidden" if any(x and x[0] == "?" for x in new[at : at + len(w)]) else "changed"] += 1
    return pair, n


if __name__ == "__main__":
    total = Counter()
    with ProcessPoolExecutor(2) as pool:
        for pair, n in pool.map(one, sys.argv[1:]):
            print(pair, dict(n))
            total += n
    print(dict(total), *(f"{k} {total[k] / total['words']:.3%}" for k in ("changed", "hidden")))
