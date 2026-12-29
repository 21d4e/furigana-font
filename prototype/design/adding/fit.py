"""Scores that are only added: reading r of a kanji gets left[context, r] + right[context, r]; the highest sum wins.
Learned from the counted readings and, for pairs of contexts met rarely or never, from the two networks.

usage: fit.py gsub-folder contexts.pkl numbers.npz counts.npz out.npz [epochs]
R: scores for that many readings of each kanji (0: all); if it has more, the last one is the chance of all the others together
PRIOR: how many places the networks' answer counts for a pair that was met; FREE: pairs drawn at random for each context; SHRINK: pull towards 0"""

import os
import pickle
import sys
import time

gsub, ctx, numbers, counts, out, *rest = sys.argv[1:]
sys.path[:0] = [gsub + "/rule-ml", gsub + "/common", gsub + "/ml/common"]
import answers as A
import numpy as np
import torch
from finish import WEIGHTS

EPOCHS = int(rest[0]) if rest else 6
PRIOR, FREE, SHRINK, RATE = (float(os.environ.get(k, v)) for k, v in (("PRIOR", 3), ("FREE", 12), ("SHRINK", 0.0003), ("RATE", 0.05)))
torch.set_num_threads(int(os.environ.get("THREADS", 4)))
torch.manual_seed(0)
t0, rng = time.time(), np.random.default_rng(0)
d, z = pickle.load(open(ctx, "rb")), np.load(numbers)
cand, top = d["cand"], d["cand"].shape[1]
c, weights = A.read_counts(counts, WEIGHTS)
keys = np.concatenate([c[s + ".key"] for s in weights])
n = np.concatenate([c[s + ".n"] * w for s, w in weights.items()]).astype(np.float32)
del c
keys, inv = np.unique(keys, return_inverse=True)
n = np.bincount(inv, n).astype(np.float32)
del inv
pair = keys >> 5  # kanji, no reading of the rules, left, right
new = np.r_[True, pair[1:] != pair[:-1]]
start, row = np.flatnonzero(new), np.cumsum(new) - 1
pairs = pair[start]
N = torch.zeros(len(pairs), top)
N[torch.from_numpy(row), torch.from_numpy(keys & 31)] = torch.from_numpy(n)
k, a, b = pairs >> 41, pairs >> 18 & (1 << 18) - 1, pairs & (1 << 18) - 1
del keys, n, pair, new, start, row, pairs
first, often = [z["first0"], z["first1"]], [z["often0"], z["often1"]]
V = [torch.from_numpy(z["v0"]), torch.from_numpy(z["v1"])]
A1, B1 = first[0][k] + a, first[1][k] + b
print(f"{time.time() - t0:.0f}s: {len(k):,} pairs met, {len(V[0]):,} + {len(V[1]):,} contexts", flush=True)

# pairs drawn at random: each context with others of its kanji, common ones more often
fk, fa, fb = [], [], []
for q in d["table"]:
    size = d["table"][q][3:]
    share = []
    for s in (0, 1):
        w = np.sqrt(often[s][first[s][q] : first[s][q] + size[s]])
        share.append(w / w.sum())
    for s in (0, 1):
        m = size[s] * int(FREE)
        one, other = np.repeat(np.arange(size[s]), int(FREE)), rng.choice(size[1 - s], m, p=share[1 - s])
        fk.append(np.full(m, q)), fa.append(first[0][q] + (other if s else one)), fb.append(first[1][q] + (one if s else other))
fk, fa, fb = map(np.concatenate, (fk, fa, fb))
K, LA, RB = (torch.from_numpy(np.concatenate(x)) for x in ((k, fk), (A1, fa), (B1, fb)))
met = len(k)
print(f"{time.time() - t0:.0f}s: {len(fk):,} pairs drawn", flush=True)
have, slot = torch.from_numpy(cand >= 0), torch.from_numpy(np.maximum(cand, 0)).long()
M, bias = torch.from_numpy(z["M"]), torch.from_numpy(z["bias"])


def teacher(i):
    q = K[i]
    h = torch.relu(V[0][LA[i]].float() + V[1][RB[i]].float())
    s = torch.einsum("bk,brk->br", h, M[slot[q]]) + bias[slot[q]]
    return torch.log_softmax(s.masked_fill(~have[q], -1e9), 1)


kept = os.environ.get("KEPT")  # a file for the networks' answers: they are the same as long as the inputs and FREE are
if kept and os.path.exists(kept):
    said = torch.from_numpy(np.load(kept))
    assert len(said) == len(K)
else:
    with torch.no_grad():  # the networks are asked once, not in every epoch
        said = torch.empty(len(K), top, dtype=torch.float16)
        for i in torch.arange(len(K)).split(32768):
            said[i] = teacher(i).exp().half()
    if kept:
        np.save(kept, said.numpy())
print(f"{time.time() - t0:.0f}s: the networks' answers", flush=True)
R = int(os.environ.get("R", 0))
if R:
    mass = torch.zeros(len(cand), top).index_add_(0, K, said.float())
    mass.index_add_(0, K[:met], N / N.sum(1, keepdim=True).sqrt())
    order = torch.argsort(mass, dim=1, descending=True, stable=True)
    many = (cand >= 0).sum(1) > R
    slots = np.where(np.arange(R) < (cand >= 0).sum(1)[:, None], order[:, :R].numpy(), top)
    slots[many, -1] = top

    def fewer(x, k):
        o = order[k]
        y = x.float().gather(1, o[:, :R])
        y[:, -1] += x.float().sum(1) - y.sum(1)  # nothing, if the kanji has no more
        return y.clamp(min=0)

    said = torch.cat([fewer(x, k) for x, k in zip(said.split(1 << 20), K.split(1 << 20))]).half()
    N, have, top = fewer(N, K[:met]), torch.from_numpy((np.arange(R) < (cand >= 0).sum(1)[:, None])), R
else:
    slots = np.where(cand >= 0, np.arange(top), top)
P = [torch.zeros(len(v), top, requires_grad=True) for v in V]
base = torch.zeros(len(cand), top, requires_grad=True)
opt = torch.optim.Adam([*P, base], lr=RATE, betas=(0.9, 0.99))
BATCH = 65536
steps, done = EPOCHS * (len(K) // BATCH + 1), 0
for e in range(EPOCHS):
    total = mass = floor = 0
    for i in torch.randperm(len(K)).split(BATCH):
        for g in opt.param_groups:
            g["lr"] = RATE * max(0.02, 1 - done / steps)
        with torch.no_grad():
            t = said[i].float() * PRIOR
            m = i < met
            t[m] += N[i[m]]
            w = t.sum(1)
            t /= w[:, None]
            w = w.sqrt()  # a pair met 10,000 times is not worth 10,000 others
        q = K[i]
        L, R = P[0][LA[i]], P[1][RB[i]]
        s = torch.log_softmax((L + R + base[q]).masked_fill(~have[q], -1e9), 1)
        loss = -(t * s.clamp(min=-30)).sum(1)
        full = (loss * w).sum() / w.sum() + SHRINK * (L.square().sum(1) + R.square().sum(1)).mean()
        opt.zero_grad(set_to_none=True)
        full.backward()
        opt.step()
        done += 1
        floor += (torch.xlogy(t, t).sum(1) * w).sum().item()
        total, mass = total + (loss * w).sum().item(), mass + w.sum().item()
    print(f"epoch {e + 1}: {(total + floor) / mass:.4f} above the least possible, {time.time() - t0:.0f}s", flush=True)
np.savez(out, left=P[0].detach().numpy().astype(np.float16), right=P[1].detach().numpy().astype(np.float16), base=base.detach().numpy(), first0=first[0], first1=first[1], slots=slots)
