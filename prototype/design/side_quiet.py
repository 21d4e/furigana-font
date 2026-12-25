"""Number the states of a table anew so that the font writes as few as possible: a cell starts as state 0, so the state a kanji is in most often becomes 0.
usage: side_quiet.py in.pkl out.pkl places.npz:prefix ...      the readings stay the same"""

import pickle
import sys
from collections import Counter, defaultdict

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from side_prune import places, states
from side_rules import W

src, out, *specs = sys.argv[1:]
d, often, n, wrote = pickle.load(open(src, "rb")), defaultdict(Counter), 0, [0, 0]
for spec in specs:
    win = places(spec)[0]
    st = states(d, win)
    n += len(win)
    for k, (a, b) in zip(win[:, W].tolist(), st.tolist()):
        if a >= 0:
            often[k, 0][a] += 1
            often[k, 1][b] += 1
for k, v in d["table"].items():
    sides, to = [], []
    for s in (0, 1):
        first = often[k, s].most_common(1)[0][0] if often[k, s] else 0
        swap = lambda a, f=first: 0 if a == f else f if a == 0 else a  # noqa: E731
        wrote[0] += sum(often[k, s].values()) - often[k, s][0]
        wrote[1] += sum(often[k, s].values()) - often[k, s][first]
        sides.append({p: tuple(map(swap, t)) if p == "own" else {c: tuple(map(swap, x)) if isinstance(x, tuple) else swap(x) for c, x in t.items()} for p, t in v[s].items()})
        to.append(swap)
    d["table"][k] = (*sides, sorted((r, to[0](a), to[1](b), j) for r, a, b, j in v[2]), *v[3:])
pickle.dump(d, open(out, "wb"))
print(f"states written per kanji: {wrote[0] / n:.2f} -> {wrote[1] / n:.2f}")
