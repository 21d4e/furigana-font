"""Trains the network whose answers become the table of the network-only font.  usage: train.py folder out.pt [epochs]        (folder: made by make_table.sh)

Every character within W places of a kanji adds its weights to K hidden numbers, one set of weights for each place. Sums below 0 become 0,
and the score of a reading is a weighted sum of the rest. (The idea of adding by counting is from "A font can run code" by Arman Khan; here
nothing is added in the font: to_table.py writes the answers down.)

After every epoch the state is kept in out.pt.keep, and a stopped training goes on from there. Printed: wrong / bare, averaged over three
texts, each whole and cut as Chromium cuts, if a reading is shown when the network is surer than each threshold."""

import os
import sys
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

W, K, RATE, BATCH = 4, 128, 0.01, 4096
UNKNOWN = 1
CUTS = (0.6, 0.67, 0.75, 0.82, 0.88)
# places to learn from in an epoch; minus: only from whole lines, for names are never cut
SETS = {"texts": {"tatoeba": 400000, "wiki": 700000, "cc": 600000, "novels": 400000, "newcc": 400000, "newwiki": 300000},
        "words": {"words": 400000, "names": -200000, "real": -300000, "han": -150000}}  # fmt: skip


class Net(nn.Module):
    def __init__(self, cand):
        super().__init__()
        pairs = int(cand.max()) + 1  # a kanji with one of its readings
        self.register_buffer("cand", cand, persistent=False)
        self.near = nn.Parameter(torch.randn(2 * W, len(cand), K) * 0.05)  # places from the far left to the far right
        self.out, self.bias = nn.Embedding(pairs, K), nn.Embedding(pairs, 1)
        nn.init.normal_(self.out.weight, 0, 0.1)

    def forward(self, win):
        c = self.cand[win[:, W]]
        q, at = c.clamp(min=0), torch.cat([win[:, :W], win[:, W + 1 :]], 1)
        h = F.relu(sum(F.embedding(at[:, j], self.near[j]) for j in range(2 * W)))
        return ((self.out(q) @ h[:, :, None])[..., 0] + self.bias(q)[..., 0]).masked_fill(c < 0, -1e9)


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


def main(folder, out, epochs=16):
    epochs, rng = int(epochs), np.random.default_rng(0)
    torch.set_num_threads(int(os.environ.get("THREADS", 4)))
    torch.manual_seed(0)
    cand = torch.from_numpy(np.load(folder + "/numbering.npz")["cand"]).long()
    net, parts = Net(cand), []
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
    opt = torch.optim.Adam(net.parameters(), lr=RATE)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda k: 1 - 0.95 * min(1, k / steps))
    keep, first = out + ".keep", 0
    if os.path.exists(keep):
        d = torch.load(keep, weights_only=True)
        assert d["epochs"] == epochs, f"{keep} is of a training of {d['epochs']} epochs"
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
        print(f"epoch {e + 1}: {time.time() - t0:.0f}s, loss {run / (size // BATCH):.4f}; {test(net, dev)}", flush=True)
        torch.save({"epochs": epochs, "epoch": e + 1, "rng": torch.get_rng_state(), "state": [x.state_dict() for x in (net, opt, sched)]}, keep + ".part")
        os.replace(keep + ".part", keep)
    torch.save(net.state_dict(), out)
    os.remove(keep)


if __name__ == "__main__":
    main(*sys.argv[1:])
