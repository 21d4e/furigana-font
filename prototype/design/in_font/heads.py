"""Where do the heads look?  usage: heads.py discrete.pkl places.npz:name"""

import pickle
import sys

import numpy as np
from attention import Attention

a = Attention(pickle.load(open(sys.argv[1], "rb")))
path, name = sys.argv[2].rsplit(":", 1)
z, n, see = np.load(path), len(a.tokens), a.see
code, view = a(z[name + ".win"]), z[name + ".view"]
names = [f"{s} {k + 1}" for s in ("left", "right") for k in range(see)]
place = np.where(code < 2 * n, code // n * see, 0)
far = (code - 2 * n) // a.FAR
place = np.where(code >= 2 * n, far // (see - 1) * see + far % (see - 1) + 1, place)
place = np.where(code == 0, -1, place)[:, :-1]
for v, title in enumerate(("whole line", "Chromium")):
    p = place[view == v]
    print(title)
    for h in range(p.shape[1]):
        print(f"  head {h + 1}: " + ", ".join(f"{(names + ['nothing'])[x]} {np.mean(p[:, h] == x):.1%}" for x in [*range(2 * see), -1]))
    s = np.sort(p[:, :2], 1)
    print(f"  heads 1 and 2: both neighbours {np.mean((s == [0, see]).all(1)):.1%}, the same place twice {np.mean((s[:, 0] == s[:, 1]) & (s[:, 0] >= 0)):.1%}")
