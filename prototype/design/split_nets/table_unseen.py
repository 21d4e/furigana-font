"""Where a table loses what its network knows: unseen names and words by the network, by the network seeing 2 characters a side, by the
table with the network's own answers, and by the finished table.
usage: S=scratch table_unseen.py net.pt table.pkl [finished.json]      right / wrong, % (the rest: a kanji without ruby); network: sure above 0.6 and 0.75"""

import json
import os
import pickle
import sys

import numpy as np
import torch
import unseen as U
from answers import index, states

net_path, table, *done = sys.argv[1:]
net, d = U.load(net_path), pickle.load(open(table, "rb"))
says, top = index(d["table"]), d["cand"].shape[1]
back = {str(c): i + 2 for i, c in enumerate(d["chars"])}


def finished(path):
    """a finished table read back: the look-up needs numbers for characters"""
    j = json.load(open(path, encoding="utf-8"))
    slot = {(k, d["kana"][p]): s for k in range(len(d["cand"])) for s, p in enumerate(d["cand"][k]) if p >= 0}
    side = lambda t: {"own": t["own"], "x2": {(back[c[0]], back[c[1]]): v for c, v in t["x2"].items()}, "g2": {tuple(map(int, c.split(","))): v for c, v in t["g2"].items()},  # noqa: E731
                      "x1": {back[c]: v for c, v in t["x1"].items()}, "g1": {int(c): v for c, v in t["g1"].items()}}  # fmt: skip
    return {**d, "table": {back[c]: (side(t["left"]), side(t["right"]), [(top, a, b, slot.get((back[c], r), top)) for _, a, b, r in t["answers"]], *t["states"]) for c, t in j["table"].items()}}


def by_table(d, says, win):
    return np.array([says[k].get((top, *s), top) if k in says else top for k, s in zip(win[:, 4].tolist(), states(d, win).tolist())])


def score(items, win, of, slots):
    said, bare = [""] * len(items), np.zeros(len(items), bool)
    for n, k, j in zip(of.tolist(), win[:, 4].tolist(), slots.tolist()):
        if j >= top or U.cand[k][j] < 0:
            bare[n] = True
        else:
            r = U.kana[U.cand[k][j]]
            said[n] += "" if r == "~" else r.split("/")[0]
    ok = np.array([U.canon(a) in {U.canon(x) for x in b} for a, (_, b) in zip(said, items)])
    return f"{np.mean(ok & ~bare):.1%} / {np.mean(~ok & ~bare):.1%}"


for title, (items, win, of) in U.READY.items() if __name__ == "__main__" else ():
    rows = []
    for near in (False, True):
        s, g = U.M.answers(net, torch.from_numpy(win), near)
        rows += [score(items, win, of, np.where(s > c, g, top)) for c in (0.6, 0.75)]
    rows.append(score(items, win, of, by_table(d, says, win)))
    for p in done:
        f = finished(p)
        rows.append(score(items, win, of, by_table(f, index(f["table"]), win)))
    print(f"{title}: network {rows[0]}, {rows[1]}; 2 characters {rows[2]}, {rows[3]}; table {rows[4]}" + "".join(f"; finished {x}" for x in rows[5:]), flush=True)
