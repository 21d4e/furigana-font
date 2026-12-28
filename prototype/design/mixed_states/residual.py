"""The two networks of gsub/ml taught to correct the rules: they are told what the rules read, and learn only what to add to that.
The idea is that of small_ctsubnet (https://github.com/xchraf/small_ctsubnet): a simple model, and a small network for what it misses.

score of reading j = the network's score, from the characters + a number for (kanji, j, reading of the rules)

usage: residual.py numbering.npz count|transformer out.pt epochs name=places.npz:name:many[:0] ... -- places.npz:name ...
START: a network of gsub/ml/train.py to go on from. RATE: times its rates. After --: texts to print wrong / bare on"""

import os
import sys
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

G = os.environ.get("GSUB", "gsub")
sys.path[:0] = [G + "/ml", G + "/rule-ml", G + "/common"]
import train as T
from places import read_places

W, BATCH = T.W, T.BATCH


class Residual(nn.Module):
    def __init__(self, kind, cand):
        super().__init__()
        self.kind, self.net, self.top = kind, T.KINDS[kind](cand), cand.shape[1]
        self.told = nn.Embedding(int(cand.max()) + 1, self.top + 2)  # rules: a slot, top = no ruby, top + 1 = a reading without a slot
        nn.init.zeros_(self.told.weight)
        with torch.no_grad():  # to begin with, the rules are trusted
            for j in range(self.top):
                q = cand[:, j]
                self.told.weight[q[q >= 0], j] = 2.0

    def forward(self, win, rule):
        c = self.net.cand[win[:, W]]
        add = self.told(c.clamp(min=0)).gather(2, rule[:, None, None].expand(-1, self.top, 1))[..., 0]
        return self.net(win) + add.masked_fill(c < 0, 0)


def load(path, cand):
    d = torch.load(path, weights_only=True)
    n = Residual(d["kind"], cand)
    n.load_state_dict(d["net"])
    return n.eval()


def chances(nets, win, rule):
    with torch.no_grad():
        return np.concatenate([torch.softmax(sum(n(torch.from_numpy(win[k : k + 16384].astype(np.int64)), torch.from_numpy(rule[k : k + 16384].astype(np.int64)))
                                                 for n in nets) / len(nets), -1).numpy() for k in range(0, len(win), 16384)])  # fmt: skip


def show(nets, specs, top):
    D = []
    for s in specs:
        win, y, rule, view = read_places(s)
        p = chances(nets, win, rule)
        D.append((p.argmax(1), p.max(1), y, rule, view))
    for over, give in ((0.5, 0.75), (0.6, 0.75), (0.75, 0.75), (0.85, 0.75), (0.92, 0.75), (0.85, 0.85)):
        cells, loss = [], 0
        for j, p, y, r, view in D:
            g = np.where(p > np.where(r == top, give, over), j, r)
            for v in (0, 1):
                m = view == v
                w, b = np.mean((g != y)[m] & (g != top)[m]), np.mean((g == top)[m])
                cells.append(f"{w:.2%}/{b:.2%}")
                loss += (w + b / 4) / 2 / len(D)
        print(f"  over {over}, none {give}: {loss:.3%}  " + "  ".join(cells), flush=True)


def main(numbering, kind, out, epochs, *specs):
    cut, epochs, rng = specs.index("--"), int(epochs), np.random.default_rng(0)
    torch.set_num_threads(int(os.environ.get("THREADS", 2)))
    torch.manual_seed(0)
    cand = torch.from_numpy(np.load(numbering)["cand"]).long()
    net, scale = Residual(kind, cand), float(os.environ.get("RATE", 1))
    if os.environ.get("START"):
        net.net.load_state_dict(torch.load(os.environ["START"], weights_only=True)["net"])
    parts = []
    for g in specs[:cut]:
        path, name, many, *view = g.split("=")[1].split(":")
        f = np.load(path)
        w, y, r = (f[f"{name}.{x}"] for x in ("win", "y", "rule"))
        if view:
            ok = f[name + ".view"] == int(view[0])
            w, y, r = w[ok], y[ok], r[ok]
        parts.append((int(many), *map(torch.from_numpy, (w, y, r)), rng.permutation(len(y))))
    size, K = sum(p[0] for p in parts), T.KINDS[kind]
    steps, slow = epochs * (size // BATCH), [p for n, p in net.named_parameters() if n.startswith("net.sides.")]
    rest = [p for n, p in net.named_parameters() if n.startswith("net.") and not n.startswith("net.sides.")]
    opt = torch.optim.Adam([{"params": rest, "lr": K.RATE * scale}, {"params": [net.told.weight], "lr": 0.02}] + [{"params": slow, "lr": (K.SIDE_RATE or 0) * scale}] * bool(slow))
    warm = max(1, K.WARM * steps)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda k: min(1, (k + 1) / warm) * (1 - 0.95 * min(1, k / steps)))
    for e in range(epochs):
        t0, run, got = time.time(), 0.0, []
        for many, w, y, r, order in parts:
            at = torch.from_numpy(np.take(order, np.arange(e * many, (e + 1) * many), mode="wrap"))
            got.append((w[at], y[at], r[at]))
        X, Y, R = (torch.cat(x) for x in zip(*got))
        mixed = torch.randperm(size)
        for k in range(0, size - BATCH + 1, BATCH):
            at = mixed[k : k + BATCH]
            x, y, r = X[at].long(), Y[at].long(), R[at].long()
            x = torch.where((torch.rand(x.shape) < 0.02) & (torch.arange(2 * W + 1) != W) & (x > 0), T.UNKNOWN, x)
            p, ok = F.log_softmax(net(x, r), -1), cand[x[:, W]] >= 0
            doubt = -(p * ok).sum(-1) / ok.sum(-1)
            loss = torch.where(y < 0, doubt.clamp(max=20), -p.gather(1, y.clamp(min=0)[:, None])[:, 0]).mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sched.step()
            run += float(loss.detach())
        print(f"{kind}, epoch {e + 1}: {time.time() - t0:.0f}s, loss {run / (size // BATCH):.4f}", flush=True)
        torch.save({"kind": kind, "net": net.state_dict()}, out)
    show([net.eval()], specs[cut + 1 :], cand.shape[1])


if __name__ == "__main__":
    if sys.argv[1] == "mean":  # mean numbering.npz a.pt,b.pt places.npz:name ...
        cand = torch.from_numpy(np.load(sys.argv[2])["cand"]).long()
        show([load(p, cand) for p in sys.argv[3].split(",")], sys.argv[4:], cand.shape[1])
    else:
        main(*sys.argv[1:])
