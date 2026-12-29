"""Every fourth block of 2,000 places is kept from the first pass, for the second to learn from.
usage: split.py places.npz first.npz second.npz        places.npz: made by gsub/rule-ml/places.py; so are both parts"""

import sys

import numpy as np

z = np.load(sys.argv[1])
parts = [{}, {}]
for name in {k.rsplit(".", 1)[0] for k in z.files}:
    kept = np.arange(len(z[name + ".y"])) // 2000 % 4 == 3
    for c in ("win", "y", "rule", "view"):
        x = z[f"{name}.{c}"]
        parts[0][f"{name}.{c}"], parts[1][f"{name}.{c}"] = x[~kept], x[kept]
    print(name, f"{(~kept).sum():,} + {kept.sum():,}")
for p, x in zip(sys.argv[2:], parts):
    np.savez(p, **x)
