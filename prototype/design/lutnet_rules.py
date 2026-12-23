"""Control for lutnet_mix.py: rule tables learned alike but with other thresholds for showing a reading, on the same places.

usage: lutnet_rules.py data.npz rules.pkl ...      rules.pkl of the first file is the table data.npz was made with
"""

import pickle
import sys

import numpy as np

sys.path[:0] = [__file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from distill import predict

z = np.load(sys.argv[1])
chars = ["", "\ufffd"] + list(z["chars"])
kana = z["kana"]
han = np.array([("一" <= c <= "鿿" or "㐀" <= c <= "䶿" or c == "々") for c in chars])
SETS = [("Tatoeba", 0), ("Tatoeba", 1), ("web", 0), ("web", 1), ("unseen-words", 0), ("unseen-names", 0)]
for path in sys.argv[2:]:
    idx = {k: (rs[0][3], {(t, a, b): r for t, a, b, r in rs[1:]}) for k, rs in pickle.load(open(path, "rb")).items()}
    cells = []
    for n, v in SETS:
        at = z[f"{n}.view"] == v
        win, y, rule = (z[f"{n}.{c}"][at] for c in ("win", "y", "rule"))
        out = [0, 0, 0]
        beside = han[win[:, 3]] | han[win[:, 5]]
        for w, want, r in zip(win, y, rule):
            if r == -1 and (han[w[3]] or han[w[5]]):  # only where the network may speak too
                a = max(i for i in range(5) if i == 0 or w[i - 1] == 0) if (w[:4] == 0).any() else 0
                text = "".join(chars[c] for c in w[a:] if c)
                got = predict(idx, text, 4 - a, "any")
                out[2 if got in (None, "?") else int(want < 0 or chars[w[4]] + got != kana[want])] += 1
            else:
                out[2 if r == -1 else int(r != want)] += 1
        cells.append("%.2f %.2f %.1f" % tuple(100 * x / len(y) for x in out))
    print(f"{path.rsplit('/', 1)[-1]:25}" + "".join(f"{c:>22}" for c in cells), flush=True)
