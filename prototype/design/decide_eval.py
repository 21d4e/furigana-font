"""What a model's choices (decide.py) would do to Mecari's readings.  usage: decide_eval.py tune.jsonl test.jsonl
Mecari's reading is changed when the model likes another by more than a margin; the margin is set on the first file and tried on the second.  Counts are weighed back to all words of the text that have more than one reading."""

import json
import sys

import numpy as np

sets = [[json.loads(x) for x in open(p, encoding="utf-8")] for p in sys.argv[1:3]]


def play(rows, margin):
    fixed = broken = other = 0
    for r in rows:
        s = np.array(r["s"])
        m = r["c"].index(r["m"])
        b = int(s.argmax())
        if b == m or s[b] - s[m] <= margin:
            continue
        if r["right"][b] and not r["ok"]:
            fixed += r["weight"]
        elif r["ok"] and not r["right"][b]:
            broken += r["weight"]
        elif not r["ok"]:
            other += r["weight"]
    return fixed, broken, other


for name, rows in zip(sys.argv[1:3], sets):
    rows[:] = [r for r in rows if r["m"] in r["c"]]
    for ok in (True, False):
        xs = [r for r in rows if r["ok"] == ok]
        for r in xs:
            r["weight"] = r["of"] / len(xs)
    w = lambda f: sum(r["weight"] for r in rows if f(r))  # noqa: E731
    al, bad = w(lambda r: True), w(lambda r: not r["ok"])
    alone = w(lambda r: r["right"][int(np.argmax(r["s"]))])
    print(f"{name.rsplit('/', 1)[-1]}: {len(rows)} places asked, standing for {al:.0f}; Mecari right {1 - bad / al:.1%}, the model alone {alone / al:.1%}; where Mecari is wrong the model is right in {w(lambda r: not r['ok'] and r['right'][int(np.argmax(r['s']))]) / bad:.1%}, where it is right in {w(lambda r: r['ok'] and r['right'][int(np.argmax(r['s']))]) / (al - bad):.1%}")
    for m in (0, 1, 2, 3, 4, 6, 8, 10, 12):
        f, b, o = play(rows, m)
        print(f"   margin {m:2}: fixes {f:5.0f} ({f / bad:.1%} of the errors), breaks {b:5.0f}, wrong to wrong {o:4.0f}; net {f - b:+6.0f}")
best = max(np.arange(0, 20, 0.25), key=lambda m: (lambda x: x[0] - x[1])(play(sets[0], m)))
f, b, o = play(sets[1], best)
print(f"margin {best} set on the first, on the second: fixes {f:.0f}, breaks {b:.0f}, net {f - b:+.0f}")
