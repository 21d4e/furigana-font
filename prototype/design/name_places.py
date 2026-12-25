"""Whole names for sidenet.py: windows, what the font shows, and the dictionary's readings.
usage: name_places.py font.ttf lut-data.npz names.json:start:end out.pkl"""

import json
import pickle
import sys

import numpy as np

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from distill import is_han
from kana import canon
from other_text import reader

W = 4
font, base, spec, out = sys.argv[1:]
z = np.load(base)
cand, kana, chars = z["cand"], [str(x)[1:] for x in z["kana"]], {str(c): i + 2 for i, c in enumerate(z["chars"])}
TOP = cand.shape[1]
slot = {(c, kana[p]): j for c, i in chars.items() for j, p in enumerate(cand[i]) if p >= 0}
path, a, b = spec.split(":")
shape, res = reader(font)[0], []
for name, gold, *_ in json.load(open(path))[int(a) : int(b)]:
    got = [r if r is not None or not is_han(c) else "?" for r, c in zip(shape(name), name)]
    at = [i for i, c in enumerate(name) if is_han(c) and c in chars and got[i] is not None]
    win = [[chars.get(name[j], 1) if 0 <= j < len(name) else 0 for j in range(i - W, i + W + 1)] for i in at]
    rule = [TOP if got[i] == "?" else slot.get((name[i], got[i]), TOP + 1) for i in at]
    res.append((name, sorted({canon(g) for g in gold}), got, at, win, rule))
pickle.dump(res, open(out, "wb"))
print(len(res), "names")
