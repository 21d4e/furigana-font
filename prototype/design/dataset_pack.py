"""Our own readings in one folder, each file once, in one format, with a list of every reading the reviews changed.

usage: dataset_pack.py out-dir part/name=file.jsonl[:from[:to]][@before-the-reviews.jsonl] ...
Writes out-dir/part/name.jsonl ({"t": text, "s": [[characters, reading, starts a word], ...]}), changes.tsv, samples.txt and counts.tsv.
"""

import hashlib
import json
import os
import re
import sys
from collections import Counter

HAN = re.compile("[一-鿿㐀-䶿々]")
out = sys.argv[1]


def words(s):
    """(start, text, reading) of each word."""
    got, at = [], 0
    for k, r, first in s:
        r = "" if r == "∅" else r
        if first or not got:
            got.append([at, k, [r] if HAN.search(k) else [k]])
        else:
            got[-1][1] += k
            got[-1][2].append(r if HAN.search(k) else k)
        at += len(k)
    return [(x, w, "".join(r)) for x, w, r in got if HAN.search(w)]


def ruby(s):
    return "".join(f"{k}《{r}》" if HAN.search(k) and r and r != "∅" else k for k, r, _ in s)


changes, counts, samples = Counter(), [], []
for arg in sys.argv[2:]:
    name, rest = arg.split("=")
    rest, _, before = rest.partition("@")
    path, a, b = (rest.split(":") + ["", ""])[:3]
    a, b = int(a or 0), int(b or 1 << 60)
    os.makedirs(os.path.dirname(f"{out}/{name}"), exist_ok=True)
    c, h, every = Counter(), hashlib.sha256(), 9973
    old = open(before, encoding="utf-8") if before else None
    with open(path, encoding="utf-8") as f, open(f"{out}/{name}.jsonl", "wb") as g:
        for i, line in enumerate(f):
            was = json.loads(next(old)) if old else None
            if not a <= i < b:
                continue
            d = json.loads(line)
            row = json.dumps({"t": d["t"], "s": d["s"]}, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
            g.write(row)
            h.update(row)
            c["lines"] += 1
            c["kanji"] += len(HAN.findall(d["t"]))
            c["hidden"] += sum(len(HAN.findall(k)) for k, r, _ in d["s"] if "?" in r)
            if c["lines"] % every == 100:
                samples.append(f"{name}\t{ruby(d['s'])}")
            if was:
                assert was["t"] == d["t"], (name, i)
                if was["s"] != d["s"]:
                    now = {(x, w): r for x, w, r in words(d["s"])}
                    for x, w, r in words(was["s"]):
                        n = now.get((x, w))
                        if n is None or n != r:
                            c["changed"] += 1
                            changes[name, w, r, "(cut differently)" if n is None else "?" if "?" in n else n] += 1
    counts.append((name, c["lines"], c["kanji"], c["hidden"], c["changed"] if before else "-", h.hexdigest()))
with open(f"{out}/counts.tsv", "w") as f:
    print("file\tlines\tkanji\tkanji without ruby on purpose\twords changed in the reviews\tsha256", file=f)
    for x in counts:
        print(*x, sep="\t", file=f)
with open(f"{out}/changes.tsv", "w") as f:
    print("file\tword\tMecari\tnow (? = no ruby)\tplaces", file=f)
    for x, n in sorted(changes.items(), key=lambda x: (-x[1], x[0])):
        print(*x, n, sep="\t", file=f)
open(f"{out}/samples.txt", "w").write("\n".join(samples) + "\n")
