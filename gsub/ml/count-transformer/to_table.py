"""The networks as tables a font can hold: for each kanji, what stands on its left -> a state, what stands on its right -> a state.
Contexts from which the networks decide alike share a state (../common/merge.py).

usage: to_table.py numbering.npz net.pt[,net.pt ...] out.pkl places.npz:name ...

out.pkl: {"table": {kanji: (left, right, [], number of left states, number of right states)}, sides as in merge.py; "cand", "kana", "chars"
(numbering.py); "groups": for each side character -> group (0 = nothing there, 1 = unknown); "often": how often each group stands beside a kanji;
"said": how sure the networks are of their best reading for each pair of states (rows of kanji, left, right, slot of the reading; the chance; how
many places are expected)}. The answers are made from it by ../common/finish.py for this font, and by ../../rule-ml/answers.py for the mixed font."""

import os
import pickle
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../common"))
import contexts as C  # before numpy: it sets the number of threads
import numpy as np
from merge import KEEP


def main(numbering, models, out, *specs):
    t0 = time.time()

    def use(k, m, b, slots, contexts, vec, often, states, D):
        gone = [(D == KEEP).all(1), (D == KEEP).all(0)]  # states from which nothing is ever decided: they become state 0
        num = [np.cumsum(~g) for g in gone]
        states = [np.where(g[x], 0, u[x]) for g, u, x in zip(gone, num, states)]
        size = int(num[0][-1]) + 1, int(num[1][-1]) + 1
        return contexts, states, size, C.said(k, m, b, slots, vec, often, states, size)

    d, _, _, done = C.every_kanji(numbering, models, specs, use)
    d["table"] = {k: (*(C.side_of(g, c, x) for g, c, x in zip(d["groups"], contexts, states)), [], *size) for k, (contexts, states, size, _) in done.items()}
    d["said"] = C.joined(v[3] for v in done.values())
    pickle.dump(d, open(out, "wb"))
    table = d["table"]
    print(f"{time.time() - t0:.0f}s: {len(table)} kanji, {sum(len(v[s][p]) for v in table.values() for s in (0, 1) for p in ('g1', 'x1', 'g2', 'x2')):,} contexts, "
          f"{len(d['said'][0]):,} pairs of states, at most {max(max(v[3:]) for v in table.values())} states on a side")  # fmt: skip


if __name__ == "__main__":
    main(*sys.argv[1:])
