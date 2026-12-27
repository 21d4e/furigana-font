"""Readings of the paragraphs of the Safari page, whole and cut where a browser broke the lines, computed with HarfBuzz (Safari hands over whole lines,
and its readings of 600 texts are HarfBuzz's to the letter).   usage: safari_wrap.py font.ttf CODE tests.json runs.jsonl   (runs: the page's saved documents)"""

import json
import sys

path, code, tests, runs = sys.argv[1:]
sys.path[:0] = [code + "/gsub/check", code + "/gsub/common"]
from reader import reader
from rules import is_han

D = json.load(open(tests))
whole, _, _ = reader(path)
gold = {x["t"]: x["l"] for x in D["tests"]}
pool = [x["t"] for x in D["tests"] if len(x["t"]) >= 20]


def labels(p):
    out = []
    while len(out) < len(p):
        t = next(t for t in pool if p.startswith(t, len(out)))
        out += gold[t]
    return out


for line in open(runs):
    r = json.loads(line)["data"] if line.strip().startswith("{") else {}
    if not r.get("auto") or "wrap" not in r["auto"]:
        continue
    W = json.loads(r["auto"]["wrap"])
    n = changed = 0
    c = {k: [0, 0] for k in ("one line", "wrapped")}
    agree = [0, 0]
    for p, s, said in zip(D["paras"], W["lines"], W["said"]):
        t = p + D["end"]
        cut = list(map(int, s.split())) + [len(t)]
        one, two = whole(t), [x for a, b in zip(cut, cut[1:]) for x in whole(t[a:b])]
        seen = iter(said.split(" "))
        for i, g in enumerate(labels(p)):
            if not is_han(p[i]) or one[i] is None:
                continue
            n += 1
            changed += one[i] != two[i]
            x = next(seen, None)
            agree[0] += x == two[i]
            agree[1] += 1
            for k, v in (("one line", one), ("wrapped", two)):
                if g is not None:
                    c[k][0] += v[i] not in (g, "?")
                    c[k][1] += v[i] == "?"
    print(r["ua"][-70:], f"| {n} kanji, computed: {changed} change; wrong/bare one line {c['one line']}, wrapped {c['wrapped']}; the browser's own wrapped readings equal these: {agree[0]}/{agree[1]}")
