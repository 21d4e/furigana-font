"""The rule table first; where it shows nothing and a kanji stands beside the kanji, the network's reading if it is surer than t.

usage: lutnet_mix.py data.npz net.pt ...
"""

import sys

import numpy as np
import torch

from lutnet import Float, Lut, W, answers

z = np.load(sys.argv[1])
cand = torch.from_numpy(z["cand"]).long()
chars = z["chars"]
han = np.zeros(len(chars) + 2, bool)
han[2:] = [("一" <= c <= "鿿" or "㐀" <= c <= "䶿" or c == "々") for c in chars]
SETS = [("Tatoeba", 0), ("Tatoeba", 1), ("web", 0), ("web", 1), ("unseen-words", 0), ("unseen-names", 0)]
print("right / wrong / bare in %" + "".join(f"{n + (', Chromium' if v else ''):>22}" for n, v in SETS))
view = {(n, v): z[f"{n}.view"] == v for n, v in SETS}
data = {s: [z[f"{s[0]}.{c}"][view[s]] for c in ("win", "y", "rule")] for s in SETS}


def line(name, shown):
    cells = []
    for s in SETS:
        y, a = np.where(data[s][1] < 0, -9, data[s][1]), shown[s]
        cells.append(f"{np.mean(a == y):.2%} {np.mean((a != y) & (a != -1)):.2%} {np.mean(a == -1):.1%}".replace("%", ""))
    print(f"{name:25}" + "".join(f"{c:>22}" for c in cells), flush=True)


line("rules", {s: data[s][2] for s in SETS})
for path in sys.argv[2:]:
    saved = torch.load(path)
    net = {"float": Float, "lut": Lut}[saved["kind"]](len(cand), int(cand.max()) + 1, saved["classes"], saved["states"])
    net.load_state_dict(saved["net"])
    said = {s: answers(net, data[s][0], cand) for s in SETS}
    for t in (0.7, 0.8, 0.9):
        mixed = {}
        for s in SETS:
            win, _, rule = data[s]
            got, sure = said[s]
            mixed[s] = np.where((rule == -1) & (han[win[:, W - 1]] | han[win[:, W + 1]]) & (sure > t), got, rule)
        line(f"+ {path.rsplit('/', 1)[-1][:-3]} > {t}", mixed)
