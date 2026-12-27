"""What if the table also answered for pairs of states that are hardly ever met? And how many rules would that take?
usage: S=scratch fallback.py table.pkl counts.npz        (table.pkl made with RARE=0, so that no pair is missing)

Pairs met: decided by counting, with the network's vote (finish.py). Pairs not met: the network alone. Size: for each left state (or each right
state) one reading or "no ruby" as the default, and a rule for every pair that differs; pairs expected fewer than CARE times may say anything."""

import os
import pickle
import sys

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), "gsub/rnn", "gsub/common"]
os.environ["ALONE"] = "1"
import answers as A
import numpy as np

DATA = os.environ.get("DATA", "build/net-only")
d = pickle.load(open(sys.argv[1], "rb"))
top = d["cand"].shape[1]
with np.load(sys.argv[2]) as z:
    c = {k: z[k] for k in z.files}
rows, sure, expected = d["said"]
net = ((rows[:, 0].astype(np.int64) << 5 | top) << 7 | rows[:, 1]) << 7 | rows[:, 2]
keys = np.concatenate([c[s + ".key"] for s in A.WEIGHTS])
n = np.concatenate([c[s + ".n"] * w for s, w in A.WEIGHTS.items()])
keys, inv = np.unique(keys, return_inverse=True)
n, y, cells = np.bincount(inv, n), (keys & 31).astype(int), keys >> 5
met = np.unique(cells)
N = np.zeros((len(met), top), np.float32)
N[np.searchsorted(met, cells), y] = n
T = N.sum(1)
order = np.argsort(net)
net, slot, sure, expected = net[order], rows[order, 3], sure[order], expected[order]
at = np.searchsorted(met, net).clip(max=len(met) - 1)
hit = met[at] == net
print(f"{len(net):,} pairs with a likely reading, {len(met):,} met, {hit.sum():,} both", flush=True)

dev = []
z = np.load(DATA + "/dev.npz")
for name in ("cc", "wiki", "tatoeba"):
    ok = z[name + ".y"] >= 0
    win, right, view = z[name + ".win"][ok], z[name + ".y"][ok], z[name + ".view"][ok]
    st = A.states(d, win)
    key = ((win[:, 4].astype(np.int64) << 5 | top) << 7 | st[:, 0]) << 7 | st[:, 1]
    dev += [(name + (" C" if v else ""), key[view == v], right[view == v]) for v in (0, 1)]


def decide(prior, show, alone):
    """-> pairs, what each shows (top = no ruby), how often it is expected"""
    V = N.copy()
    V[at[hit], slot[hit]] += prior * sure[hit]
    j = V.argmax(1)
    m = np.where(V[np.arange(len(j)), j] > show * (T + prior), j, top)
    new = ~hit
    e = np.zeros(len(met), np.float32)
    e[at[hit]] = expected[hit]
    keys = np.concatenate([met, net[new]])
    o = np.argsort(keys)
    return keys[o], np.concatenate([m, np.where(sure[new] > alone, slot[new], top)])[o], np.concatenate([np.maximum(e, T), expected[new]])[o]


def score(keys, says):
    out, cost = [], 0
    for name, key, right in dev:
        i = np.searchsorted(keys, key).clip(max=len(keys) - 1)
        g = np.where(keys[i] == key, says[i], top)
        w, b = np.mean((g != right) & (g != top)), np.mean(g == top)
        cost += w + b / 4
        out.append(f"{name} {w:.2%} {b:.2%}")
    return "|".join(out) + f"  cost {cost / len(dev):.3%}"


def rules(keys, says, often, care, side):
    """how many rules with a default for each state of a side"""
    m = (often >= care) | (says == top) & (often >= care)
    k, s = keys[m], says[m]
    kanji, a, b = k >> 19, k >> 7 & 127, k & 127
    group = kanji << 7 | (a if side == 0 else b)
    u, of = np.unique(group, return_inverse=True)
    # pairs without a likely reading are not in the list: they count for "no ruby"
    size = np.array([v[3:] for v in map(d["table"].get, (u >> 7).tolist())])[:, 1 - side]
    code, n = np.unique(of.astype(np.int64) * 32 + s, return_counts=True)
    table = np.zeros((len(u), 32), np.int64)
    table[code // 32, code % 32] = n
    if care == 0:
        table[:, top] += size - table.sum(1)
    best = table.max(1)
    return int((table.sum(1) - best).sum() + (table.argmax(1) != top).sum())


for prior, show, alone in ((3, 0.75, 0.75), (3, 0.72, 0.75), (3, 0.67, 0.75), (10, 0.75, 0.75), (3, 0.72, 0.67)) if __name__ == "__main__" else ():
    keys, says, often = decide(prior, show, alone)
    shown = int((says < top).sum())
    print(f"vote {prior}, shown above {show}, alone above {alone}: {score(keys, says)}\n   {shown:,} answers; with defaults " +
          ", ".join(f"{min(rules(keys, says, often, care, 0), rules(keys, says, often, care, 1)):,} (care {care})" for care in (0, 0.01, 0.1)), flush=True)  # fmt: skip
keys, says, often = decide(3, 0.75, 0.75)
for least in (0.01, 0.1, 0.3, 1) if __name__ == "__main__" else ():
    print(f"only pairs expected {least} times or more: {score(keys, np.where(often >= least, says, top))}  {int(((says < top) & (often >= least)).sum()):,} answers", flush=True)
