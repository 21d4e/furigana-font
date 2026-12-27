"""Places where the network is sure and right but the finished table shows no ruby: at which step was it lost?
usage: S=scratch why_bare.py net.pt table.pkl finished.json"""

import json
import pickle
import sys

import numpy as np
import torch
import unseen as U
from answers import state, states

import table_unseen as V  # noqa: E402  (reads the same arguments)

net, d, top = V.net, V.d, V.top
f = V.finished(sys.argv[3])
rows, sure, _ = d["said"]
says = {(k, a, b): (j, p) for (k, a, b, j), p in zip(rows.tolist(), sure.tolist())}
z = np.load(U.M.N + "dev.npz")
for name in ("cc", "wiki", "tatoeba"):
    for view in (0, 1):
        m = (z[name + ".view"] == view) & (z[name + ".y"] >= 0)
        win, y = z[name + ".win"][m], z[name + ".y"][m]
        s, g = U.M.answers(net, torch.from_numpy(win), True)
        fin = V.by_table(f, V.index(f["table"]), win)
        lost = np.flatnonzero((s > 0.75) & (g == y) & (fin == top))
        st, why = states(d, win), {}
        for i in lost.tolist():
            k = int(win[i, 4])
            j, p = says.get((k, *st[i].tolist()), (top, 0))
            t = "no table" if st[i, 0] < 0 else "pair dropped as rare" if j == top else "states blur it to another reading" if j != y[i] else "states blur it below 0.75" if p < 0.75 else "sure, but hidden by counting or as rare"
            why[t] = why.get(t, 0) + 1
        gained = np.mean((s <= 0.75) & (fin == y))
        print(f"{name} {'Chromium' if view else 'line'}: lost {len(lost) / len(y):.2%}, gained by the table {gained:.2%}; " + ", ".join(f"{t} {n / len(y):.2%}" for t, n in sorted(why.items(), key=lambda x: -x[1])), flush=True)
