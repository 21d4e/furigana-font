"""How much of what is wrong or bare in Chromium could any reader of the same characters mend?

usage: chromium_limit.py lut-data.npz net.pt dev=places.npz:prefix ... -- places.npz:prefix ...
After --: places with known readings, to count from (lut-data.npz's own teaching places are always counted).
Chromium hands over a run of kanji by itself, so the characters of the run are all there is to go by. For every place of the dev sets,
the readings of the very same characters elsewhere are counted: what the most frequent one gets right is the most that a font can.
Rows: runs of one kanji, longer runs met 20 times or more, met 1 to 19 times, never met."""

import sys

import numpy as np
import torch

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sidenet import ask, change, load_net

W = 4
cut = sys.argv.index("--")
base, model, *devs = sys.argv[1:cut]
torch.set_num_threads(3)
net, z = load_net(base, model)
TOP = z["cand"].shape[1]
at = z["train.view"] == 1
wins, y = [z["train.win"][at]], z["train.y"][at]
eq = z["cand"][wins[0][:, W]] == y[:, None]  # numbered over all readings there; here, among the kanji's own
ys = [np.where(eq.any(1), eq.argmax(1), -1).astype(np.int32)]
for s in sys.argv[cut + 1 :]:
    path, p = s.split(":")
    f = np.load(path)
    at = f[p + ".view"] == 1
    wins.append(f[p + ".win"][at]), ys.append(f[p + ".y"][at].astype(np.int32))
win, y = np.concatenate(wins), np.concatenate(ys)
win, y = win[y >= 0], y[y >= 0]
key = lambda w: np.ascontiguousarray(w.astype(np.int16)).view(f"V{2 * w.shape[1]}")[:, 0]  # noqa: E731
u, inv = np.unique(key(win), return_inverse=True)
n = np.zeros((len(u), TOP), np.int32)
np.add.at(n, (inv, y), 1)
print(f"{len(y)} places, {len(u)} different", flush=True)
PRIOR = 0.5  # half an unknown error for every context
for d in devs:
    name, spec = d.split("=")
    path, p = spec.split(":")
    f = np.load(path)
    ok = np.flatnonzero((f[p + ".view"] == 1) & (f[p + ".y"] >= 0))
    w, g, r = (f[f"{p}.{x}"][ok] for x in ("win", "y", "rule"))
    k = key(w)
    at = np.minimum(np.searchsorted(u, k), len(u) - 1)
    met = np.where(u[at] == k, n[at].sum(1), 0)
    best, share = n[at].argmax(1), n[at].max(1) / (n[at].sum(1) + PRIOR)
    said, sure = ask(net, torch.from_numpy(w).long(), torch.from_numpy(r).long())
    new = change(r, said, sure, (0.8, 0.95), TOP)
    alone = (w[:, W - 1] == 0) & (w[:, W + 1] == 0)
    table = np.where((met >= 20) & (share >= 0.75), best, np.where(met >= 20, TOP, new))  # perfect memory, else the network
    always = np.where(met >= 20, best, new)
    print(f"\n{name}, Chromium, {len(g)} kanji: % of all kanji, wrong / bare")
    print(f"{'':24}{'share':>7}  {'font':>13}  {'network':>13}  {'memory >=75%':>13}  {'memory always':>13}")
    for title, sel in (("one kanji alone", alone), ("run met 20+", ~alone & (met >= 20)), ("run met 1-19", ~alone & (met > 0) & (met < 20)), ("run never met", ~alone & (met == 0)), ("all", alone | ~alone)):
        cells = [f"{(sel & (x != g) & (x != TOP)).mean():6.2%} /{(sel & (x == TOP)).mean():5.2%}" for x in (r, new, table, always)]
        print(f"{title:24}{sel.mean():7.1%}  " + "  ".join(cells))
