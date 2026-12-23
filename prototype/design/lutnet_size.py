"""How many rules would a table-shaped network (lutnet.py lut) need in a font, and do the tables answer as the network does?

usage: lutnet_size.py data.npz net.pt
steps: state x class -> state, three on each side. answers: (kanji, left state, right state) met in the training texts whose reading is
not the kanji's usual one, and the same after one side is left out where it makes no difference.
"""

import sys

import numpy as np
import torch

from lutnet import Lut, W, answers

z = np.load(sys.argv[1])
saved = torch.load(sys.argv[2])
cand = torch.from_numpy(z["cand"]).long()
classes, states = saved["classes"], saved["states"]
net = Lut(len(cand), int(cand.max()) + 1, classes, states)
net.load_state_dict(saved["net"])
net.eval()
with torch.no_grad():
    cls = [c.weight.argmax(-1).numpy() for c in net.cls]
    steps = []  # every step as a table of whole numbers
    for side in range(2):
        for d in range(3):
            at = side * 3 + d
            x = net.incls[at].weight.T[None]
            steps.append(net.step[at](x if d == 0 else x + net.instate[at].weight.T[:, None]).argmax(-1).numpy())
    left, right, own = net.left.weight.T, net.right.weight.T, net.own.weight


def walk(win):
    out = []
    for side, order in enumerate(((W - 3, W - 2, W - 1), (W + 3, W + 2, W + 1))):
        s = np.zeros(len(win), int)
        for d, at in enumerate(order):
            s = steps[side * 3 + d][s, cls[side][win[:, at]]]
        out.append(s)
    return out


def read(k, l, r):
    out = []
    with torch.no_grad():
        for a in range(0, len(k), 65536):
            kk, ll, rr = (torch.from_numpy(v[a : a + 65536]).long() for v in (k, l, r))
            c = cand[kk]
            h = net.mix(left[ll] + right[rr] + own[kk])
            s = ((net.out(c.clamp(min=0)) @ h[:, :, None])[..., 0] + net.bias(c.clamp(min=0))[..., 0]).masked_fill(c < 0, -1e9)
            out.append(c.gather(1, s.argmax(-1)[:, None])[:, 0])
    return torch.cat(out).numpy()


some = z["web.win"][:50000]
l, r = walk(some)
print(f"{classes} classes, {states} states; tables answer as the network at {np.mean(read(some[:, W], l, r) == answers(net, some, cand)[0]):.2%} of 50000 places")
win = z["train.win"]
l, r = walk(win)
code, n = np.unique(win[:, W].astype(np.int64) * states * states + l * states + r, return_counts=True)
k, l, r = code // (states * states), code // states % states, code % states
y = read(k, l, r)
usual = {}
for kk in np.unique(k):
    m = k == kk
    ys, inv = np.unique(y[m], return_inverse=True)
    usual[kk] = ys[np.bincount(inv, n[m]).argmax()]
odd = y != np.array([usual[a] for a in k])
steps_n = sum(int((t != np.bincount(t.ravel()).argmax()).sum()) for t in steps)
one = 0  # a side whose state alone settles the reading needs one rule, not one for each state on the other side
left_only = {}
for a, b, c in zip(k, l, y):
    left_only.setdefault((a, b), set()).add(c)
right_only = {}
for a, b, c in zip(k, r, y):
    right_only.setdefault((a, b), set()).add(c)
need = set()
for a, b, c, o in zip(k, l, r, odd):
    if o:
        need.add((a, b, -1) if len(left_only[a, b]) == 1 else (a, -1, c) if len(right_only[a, c]) == 1 else (a, b, c))
print(f"steps: {sum(t.size for t in steps)} entries, {steps_n} not the usual state of their table; answers: {len(code)} met, {int(odd.sum())} not the usual reading, {len(need)} after leaving a side out")
