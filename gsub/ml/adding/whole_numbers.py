"""Turns the scores into whole numbers from 0 to levels - 1: what lookup tables in a font can add.

usage: whole_numbers.py numbering.npz contexts.pkl numbers.npz scores.npz out.npz [levels] [lead]    (STEP: nats a step is worth)

A vector holds the log chance of each reading, in steps, against the best of its side. lead: by how many steps the best sum must beat the second to
be shown. No side may have more than BOOK different vectors; if it has, the rare ones become their nearest neighbours.
"""

import os
import pickle
import sys
import time

import numpy as np
import torch

numbering, ctx, numbers, added, out, *rest = sys.argv[1:]
Q, lead, BOOK = int(rest[0]) if rest else 12, int(rest[1]) if len(rest) > 1 else 3, 400000
STEP = float(os.environ.get("STEP", 0.6))
t0 = time.time()
torch.set_num_threads(4)
torch.manual_seed(0)
cand, d, z, f = np.load(numbering)["cand"], pickle.load(open(ctx, "rb")), np.load(numbers), np.load(added)
often = [z["often0"], z["often1"]]
del z
P, first, base = [f["left"].astype(np.float32), f["right"].astype(np.float32)], [f["first0"], f["first1"]], f["base"]
R = P[0].shape[1]
slots, vec = f["slots"], [np.zeros((len(p), R), np.float32) for p in P]
for k, v in d["table"].items():
    m = int((cand[k] >= 0).sum().clip(max=R))
    for i in (0, 1):
        at = slice(first[i][k], first[i][k] + v[3 + i])
        x = P[i][at][:, :m] + base[k, :m] / 2
        vec[i][at, :m] = np.clip((x - x.max(1, keepdims=True)) / STEP + Q - 1, 0, Q - 1)  # the best of the side is Q-1
code, of = [], []
for i in (0, 1):
    x = torch.from_numpy(np.rint(vec[i]))
    u, inv, n = torch.unique(x, dim=0, return_inverse=True, return_counts=True)
    w = torch.zeros(len(u)).index_add_(0, inv, torch.from_numpy(np.sqrt(np.maximum(often[i], 0.1))).float())
    print(f"{time.time() - t0:.0f}s: {len(x):,} contexts, {len(u):,} different vectors", flush=True)
    if len(u) > BOOK:
        c = u[torch.topk(w, BOOK).indices].clone()
        near = u
        for it in range(12):
            y = c
            to = torch.cat([torch.cdist(q, y).argmin(1) for q in near.split(16384)])
            if it < 11:
                m = torch.zeros(BOOK).index_add_(0, to, w)
                c = torch.where(m[:, None] > 0, torch.zeros_like(c).index_add_(0, to, u * w[:, None]) / m[:, None].clamp(min=1e-9), c)
        c = c.round()
        code.append(c.numpy().astype(np.uint8)), of.append(to[inv].numpy().astype(np.int32))
    else:
        code.append(u.numpy().astype(np.uint8)), of.append(inv.numpy().astype(np.int32))
np.savez(out, code0=code[0], code1=code[1], of0=of[0], of1=of[1], first0=first[0], first1=first[1], slots=slots, lead=lead, step=STEP)
print(f"{time.time() - t0:.0f}s: written")
