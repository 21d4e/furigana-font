"""Where do two fonts differ in Chromium: at kanji that stand alone in a run (no context, so only hiding or showing can change), or in longer runs?
usage: lone_split.py before.ttf after.ttf texts.jsonl[:from] ...      also: how far the difference in errors may be chance (texts drawn again, 95%)"""

import sys
from collections import Counter

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
import numpy as np
from chromium_view import chromium_runs
from distill import load
from other_text import reader

before, after, *files = sys.argv[1:]
A, B = reader(before), reader(after)
kind = lambda r, x: 2 if r in (None, "?") else 0 if r == x else 1  # noqa: E731
rng = np.random.default_rng(0)
for path in files:
    path, _, skip = path.partition(":")
    rows = {k: [] for k in ("whole line", "Chromium, all", "Chromium, kanji alone", "Chromium, longer runs")}
    for t, lab in load(path, None, int(skip or 0)):
        alone = {a for a, b in chromium_runs(t) if b - a == 1}
        c = {k: np.zeros(5, int) for k in rows}  # kanji, wrong and bare before, wrong and bare after
        for view, a, b in (("line", A[0](t), B[0](t)), ("runs", A[1](t), B[1](t))):
            for i, (ch, x) in enumerate(zip(t, lab)):
                if x is None or ord(ch) not in A[2]:
                    continue
                p, q = kind(a[i], x), kind(b[i], x)
                v = np.array([1, p == 1, p == 2, q == 1, q == 2])
                for k in ("whole line",) if view == "line" else ("Chromium, all", "Chromium, kanji alone" if i in alone else "Chromium, longer runs"):
                    c[k] += v
        for k in rows:
            rows[k].append(c[k])
    n = len(rows["whole line"])
    draws = rng.integers(0, n, (400, n))
    print(path)
    for k, v in rows.items():
        v = np.array(v)
        s = v.sum(0)
        d = np.array([v[x].sum(0) for x in draws])
        w, b = [(d[:, 3 + j] - d[:, 1 + j]) / d[:, 0] * 100 for j in (0, 1)]
        ci = lambda x: "%+.2f..%+.2f" % tuple(np.percentile(x, (2.5, 97.5)))  # noqa: E731
        print(f"  {k:24} {s[0]:7} kanji  wrong {s[1]:5} -> {s[3]:5} ({ci(w)} points)   bare {s[2]:5} -> {s[4]:5} ({ci(b)})", flush=True)
