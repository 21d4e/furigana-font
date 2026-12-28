"""answers.py count for the many places of more.sh: every pair of characters beside a kanji is looked up once, not at every place.
usage: count_more.py states.pkl out.npz name=places.npz:name|squeezed.npz ...      GSUB: the folder gsub
squeezed.npz: of squeeze.py. NO_RULES=1: for the machine-learning font, where no rule reads anything"""

import os
import pickle
import sys

G = os.environ.get("GSUB", "gsub")
sys.path[:0] = [G + "/rule-ml", G + "/common"]
import numpy as np
from answers import BASE, state
from places import W, read_places

table, out, *specs = sys.argv[1:]
d = pickle.load(open(table, "rb"))
save = {}
for name, spec in (x.split("=") for x in specs):
    if spec.endswith(".npz"):
        with np.load(spec) as f:
            a, b, n = f["a"], f["b"].astype(np.int64), f["n"]
        kanji, sides = a >> 39, ((a >> 26 & 8191, a >> 13 & 8191), (a & 8191, b >> 10))
        rule, y = b >> 5 & 31, b & 31
    else:
        win, y, rule, _ = read_places(spec)
        win, n = win.astype(np.int64), None
        kanji, sides = win[:, W], ((win[:, W - 1], win[:, W - 2]), (win[:, W + 1], win[:, W + 2]))
    if os.environ.get("NO_RULES"):
        rule = np.full(len(y), d["cand"].shape[1])
    st = []
    for s, (near, far) in enumerate(sides):
        key, inv = np.unique(kanji << 32 | near << 16 | far, return_inverse=True)
        v = [d["table"].get(k) for k in (key >> 32).tolist()]
        one = [-1 if t is None else state(t[s], d["groups"][s], a, b) for t, a, b in zip(v, (key >> 16 & 65535).tolist(), (key & 65535).tolist())]
        st.append(np.array(one)[inv])
    ok, key = st[0] >= 0, 0
    for col, room in zip((kanji, rule, *st, y), BASE):
        key = key * room + col[ok].astype(np.int64)
    key, inv = np.unique(key, return_inverse=True)
    save[name + ".key"], save[name + ".n"] = key, np.bincount(inv, None if n is None else n[ok])
    print(f"{name}: {len(key)} cells, {save[name + '.n'].sum():.0f} places", flush=True)
np.savez(out, **save)
