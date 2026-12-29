"""Trains one of the two networks from whose answers the tables of ../count-transformer and ../vq are made.

usage: train.py folder count|transformer out.pt [epochs]        (folder: made by networks.sh)
FROM=net.pt goes on from that network. GENTLY=0.3: at so many times the usual rates.

Both turn each side of a kanji, W characters, into K numbers. The two sides are added, sums below 0 become 0, and the score of a reading is a
weighted sum of the rest. They differ in where the numbers of a side come from:
  count        every character adds its own weights, one set for each place. (The idea of adding by counting is from "A font can run code" by
               Arman Khan; here nothing is added in the font: the answers are written down in a table.)
  transformer  a small Transformer reads the kanji and the characters of that side

After every epoch the state is kept in out.pt.keep, and a stopped training goes on from there. Printed: wrong / bare, averaged over three
texts, each whole and cut as Chromium cuts, if a reading is shown when the network is surer than each threshold."""

import os
import sys
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

W, K, BATCH = 4, 128, 4096
EMB, SIZE, HEADS = 64, 128, 4  # of the Transformer: numbers for a character, inside, and heads
UNKNOWN = 1
CUTS = (0.6, 0.67, 0.75, 0.82, 0.88)
# places to learn from in an epoch; minus: only from whole lines, for names are never cut. About half of those in sentences are from sentences
# nobody has checked (more0 ... more3)
SETS = {"texts": {"tatoeba": 300000, "wiki": 250000, "cc": 250000, "novels": 400000, "newcc": 150000, "newwiki": 100000},
        **{f"more{i}": {f"more{i}": 337500} for i in range(4)},
        "words": {"words": 400000, "names": -200000, "real": -300000, "han": -150000}}  # fmt: skip
GENTLY = float(os.environ.get("GENTLY", 1))


class Net(nn.Module):
    """side(k, own, near) -> K numbers for side k (0 left, 1 right) of the kanji own; near: the W characters there, nearest first"""

    def __init__(self, cand):
        super().__init__()
        pairs = int(cand.max()) + 1  # a kanji with one of its readings
        self.register_buffer("cand", cand, persistent=False)
        self.out, self.bias = nn.Embedding(pairs, K), nn.Embedding(pairs, 1)
        nn.init.normal_(self.out.weight, 0, 0.1)

    def forward(self, win):
        own, c = win[:, W], self.cand[win[:, W]]
        q = c.clamp(min=0)
        h = F.relu(self.side(0, own, win[:, :W].flip(1)) + self.side(1, own, win[:, W + 1 :]))
        return ((self.out(q) @ h[:, :, None])[..., 0] + self.bias(q)[..., 0]).masked_fill(c < 0, -1e9)


class Count(Net):
    RATE, SIDE_RATE, WARM = 0.01, None, 0

    def __init__(self, cand):
        super().__init__(cand)
        self.near = nn.Parameter(torch.randn(2, W, len(cand), K) * 0.05)

    def side(self, k, own, near):
        return sum(F.embedding(near[:, j], self.near[k, j]) for j in range(W))


class Side(nn.Module):
    """one layer of a Transformer; only the kanji asks, and only its place is read out"""

    def __init__(self):
        super().__init__()
        self.up, self.at = nn.Linear(EMB, SIZE), nn.Parameter(torch.randn(W + 1, SIZE) * 0.02)
        self.n1, self.qkv, self.o = nn.LayerNorm(SIZE), nn.Linear(SIZE, 3 * SIZE), nn.Linear(SIZE, SIZE)
        self.n2, self.a, self.b = nn.LayerNorm(SIZE), nn.Linear(SIZE, 2 * SIZE), nn.Linear(2 * SIZE, SIZE)
        self.norm, self.out = nn.LayerNorm(SIZE), nn.Linear(SIZE, K)

    def forward(self, x):  # the kanji first, then its neighbours
        x = self.up(x) + self.at
        q, k, v = self.qkv(self.n1(x)).view(len(x), W + 1, 3, HEADS, SIZE // HEADS).permute(2, 0, 3, 1, 4)
        x = x[:, 0] + self.o(F.scaled_dot_product_attention(q[:, :, :1], k, v).reshape(len(x), SIZE))
        return self.out(self.norm(x + self.b(F.gelu(self.a(self.n2(x))))))


class Transformer(Net):
    RATE, SIDE_RATE, WARM = 0.006, 0.002, 0.02  # the sides learn slower; the rates rise over the first part WARM of the training

    def __init__(self, cand):
        super().__init__(cand)
        self.emb, self.sides = nn.Embedding(len(cand), EMB), nn.ModuleList(Side() for _ in range(2))

    def side(self, k, own, near):
        return self.sides[k](self.emb(torch.cat([own[:, None], near], 1)))


KINDS = {"count": Count, "transformer": Transformer}


def load(path, cand):
    d = torch.load(path, weights_only=True)
    net = KINDS[d["kind"]](cand)
    net.load_state_dict(d["net"])
    return net.eval()


def test(net, dev):
    out = np.zeros((len(CUTS), 2))
    with torch.no_grad():
        for win, y, view in dev:
            p = [F.softmax(net(win[k : k + 16384].long()), -1).max(-1) for k in range(0, len(win), 16384)]
            sure, says = torch.cat([x.values for x in p]).numpy(), torch.cat([x.indices for x in p]).numpy()
            for v in (0, 1):
                m = view == v
                out += [[((sure > c) & (says != y))[m].mean(), (sure <= c)[m].mean()] for c in CUTS]
    return ", ".join(f"{c}: {a:.2%} / {b:.2%}" for c, (a, b) in zip(CUTS, out / 2 / len(dev)))


def main(folder, kind, out, epochs=16):
    epochs, rng = int(epochs), np.random.default_rng(0)
    torch.set_num_threads(int(os.environ.get("THREADS", 4)))
    torch.manual_seed(0)
    cand = torch.from_numpy(np.load(folder + "/numbering.npz")["cand"]).long()
    net, parts = KINDS[kind](cand), []
    if os.environ.get("FROM"):
        net.load_state_dict(torch.load(os.environ["FROM"], weights_only=True)["net"])
    for file, sets in SETS.items():
        f = np.load(f"{folder}/{file}.npz")
        for name, many in sets.items():
            w, y = f[name + ".win"], f[name + ".y"]
            if many < 0:
                whole = f[name + ".view"] == 0
                w, y = w[whole], y[whole]
            parts.append((abs(many), torch.from_numpy(w), torch.from_numpy(y), rng.permutation(len(y))))
    f = np.load(folder + "/dev.npz")
    dev = [(torch.from_numpy(f[n + ".win"]), f[n + ".y"], f[n + ".view"]) for n in ("cc", "wiki", "tatoeba")]
    size = sum(p[0] for p in parts)
    steps = epochs * (size // BATCH)
    slow = [p for n, p in net.named_parameters() if n.startswith("sides.")]
    rest = [p for n, p in net.named_parameters() if not n.startswith("sides.")]
    opt = torch.optim.Adam([{"params": rest, "lr": net.RATE * GENTLY}] + ([{"params": slow, "lr": net.SIDE_RATE * GENTLY}] if slow else []))
    warm = max(1, net.WARM * steps)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda k: min(1, (k + 1) / warm) * (1 - 0.95 * min(1, k / steps)))
    keep, first = out + ".keep", 0
    if os.path.exists(keep):
        d = torch.load(keep, weights_only=True)
        assert (d["kind"], d["epochs"]) == (kind, epochs), f"{keep} is of another training: {d['kind']}, {d['epochs']} epochs"
        for part, state in zip((net, opt, sched), d["state"]):
            part.load_state_dict(state)
        torch.set_rng_state(d["rng"])
        first = d["epoch"]
    for e in range(first, epochs):
        t0, run, X, Y = time.time(), 0.0, [], []
        for many, w, y, order in parts:
            at = torch.from_numpy(np.take(order, np.arange(e * many, (e + 1) * many), mode="wrap"))
            X.append(w[at])
            Y.append(y[at])
        X, Y, mixed = torch.cat(X), torch.cat(Y), torch.randperm(size)
        for k in range(0, size - BATCH + 1, BATCH):
            at = mixed[k : k + BATCH]
            x, y = X[at].long(), Y[at].long()
            x = torch.where((torch.rand(x.shape) < 0.02) & (torch.arange(2 * W + 1) != W) & (x > 0), UNKNOWN, x)
            p, ok = F.log_softmax(net(x), -1), cand[x[:, W]] >= 0
            doubt = -(p * ok).sum(-1) / ok.sum(-1)  # for a reading the kanji has no slot for: be sure of nothing
            loss = torch.where(y < 0, doubt.clamp(max=20), -p.gather(1, y.clamp(min=0)[:, None])[:, 0]).mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sched.step()
            run += float(loss.detach())
        print(f"{kind}, epoch {e + 1}: {time.time() - t0:.0f}s, loss {run / (size // BATCH):.4f}; {test(net, dev)}", flush=True)
        torch.save({"kind": kind, "epochs": epochs, "epoch": e + 1, "rng": torch.get_rng_state(), "state": [x.state_dict() for x in (net, opt, sched)]}, keep + ".part")
        os.replace(keep + ".part", keep)
    torch.save({"kind": kind, "net": net.state_dict()}, out)
    os.remove(keep)


if __name__ == "__main__":
    main(*sys.argv[1:])
