"""A small network that corrects the rules: it sees a kanji, the reading the rules give and up to 4 characters on each side.

usage: network.py numbering.npz out.pt epochs group=places.npz:name:samples-an-epoch[:view] ... -- dev=places.npz:name ...
       START=net.pt goes on from a trained network. LR: the learning rate (0.006). THREADS (4). BATCH (8192)
       KEEP=file: the state after every epoch, to go on from there after a stop. UNTIL: stop before an epoch that would end after this time
       (seconds since 1970; exit code 3)

Each side gives every reading of the kanji a score, without seeing the other side; the two scores are added, and the rules' reading gets
a bonus for how far it can be trusted. That is why the network fits in a font: table.py turns each side into a table of its own.
A side is a FastGRNN (Kusupati et al. 2018) that reads the characters from the outside in. Scores are rounded to 8 steps in the tables.

Texts the font has not been taught show the network how often the rules are wrong; texts it has been taught, that they are mostly right.
Where the right reading has no slot, all readings alike are the answer: the network learns to doubt.
"""

import os
import sys
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

W, STEP, LEVELS = 4, 1.5, 8  # characters on each side; one step of a score, in nats; steps a score can be below the favourite's
EMB, STATE, WIDE = 64, 128, 256
BATCH, MASK = int(os.environ.get("BATCH", 8192)), 0.02  # how often a neighbour is replaced by "unknown" while learning
MEND, FILL = 0.6, 0.85  # how sure the network must be to change a reading of the rules, and to give one where they show none


class Net(nn.Module):
    def __init__(self, cand, pairs):
        super().__init__()
        self.register_buffer("cand", cand, persistent=False)
        self.emb = nn.Embedding(len(cand), EMB)
        two = lambda f: nn.ModuleList(f() for _ in range(2))  # left, right  # noqa: E731
        self.w, self.u = two(lambda: nn.Linear(EMB, STATE)), two(lambda: nn.Linear(STATE, STATE, bias=False))
        self.mix, self.own = two(lambda: nn.Linear(STATE, WIDE)), two(lambda: nn.Linear(EMB, WIDE))
        self.out, self.bias = two(lambda: nn.Embedding(pairs, WIDE)), nn.Embedding(pairs, 1)
        self.zeta, self.nu = nn.Parameter(torch.zeros(2)), nn.Parameter(torch.zeros(2))
        self.trust = nn.Embedding(pairs, 1)
        nn.init.zeros_(self.trust.weight)

    def cell(self, k, e, h):
        a = self.w[k](e) + (self.u[k](h) if h is not None else 0)
        g = torch.sigmoid(a)
        new = (torch.sigmoid(self.zeta[k]) * (1 - g) + torch.sigmoid(self.nu[k])) * torch.tanh(a)
        return new if h is None else new + g * h

    def side(self, k, own, near):
        """k: 0 left, 1 right; own: kanji; near: its neighbours on that side, nearest first -> scores, in steps below the favourite"""
        c, e, h = self.cand[own], self.emb(near), None
        for j in range(W - 1, -1, -1):
            h = self.cell(k, e[:, j], h)
        f = F.relu(self.mix[k](h) + self.own[k](self.emb(own)))
        q = c.clamp(min=0)
        s = ((self.out[k](q) @ f[:, :, None])[..., 0] + self.bias(q)[..., 0] / 2).masked_fill(c < 0, -1e9)
        return (s - s.max(-1, keepdim=True).values) / STEP

    def forward(self, win, rule):
        c = self.cand[win[:, W]]
        s0, s1 = self.side(0, win[:, W], win[:, W - 1 - torch.arange(W)]), self.side(1, win[:, W], win[:, W + 1 :])
        if not self.training:  # as the tables hold it
            s0, s1 = s0.round().clamp(min=1 - LEVELS), s1.round().clamp(min=1 - LEVELS)
        s = ((s0.clamp(min=-1e6) + s1.clamp(min=-1e6)) * STEP).masked_fill(c < 0, -1e9)
        top = c.shape[1]
        r = rule.clamp(max=top - 1)
        bonus = self.trust(c.gather(1, r[:, None]).clamp(min=0))[:, 0, 0] * (rule < top)
        return s + F.one_hot(r, top) * bonus[:, None]


def load_net(numbering, path=None):
    z = np.load(numbering)
    cand = torch.from_numpy(z["cand"]).long()
    net = Net(cand, int(cand.max()) + 1)
    if path:
        net.load_state_dict(torch.load(path, weights_only=True))
    return net, z


def corrected(net, win, rule):
    """the slot shown when the network corrects the rules"""
    top, out = net.cand.shape[1], rule.copy()
    net.eval()
    with torch.no_grad():
        for k in range(0, len(win), 16384):
            r = rule[k : k + 16384]
            sure, said = F.softmax(net(torch.from_numpy(win[k : k + 16384]).long(), torch.from_numpy(r)), -1).max(-1)
            out[k : k + 16384] = np.where((said.numpy() != r) & (sure.numpy() > np.where(r == top, FILL, MEND)), said.numpy(), r)
    return out


def main(numbering, out, epochs, *specs):
    from places import read_places  # before the training: should it fail, no hours are lost

    cut = specs.index("--")
    torch.set_num_threads(int(os.environ.get("THREADS", 4)))
    torch.manual_seed(0)
    rng, epochs, rate = np.random.default_rng(0), int(epochs), float(os.environ.get("LR", 0.006))
    net, _ = load_net(numbering, os.environ.get("START"))
    top, parts = net.cand.shape[1], []
    for g in specs[:cut]:
        name, spec = g.split("=")
        path, column, many, *view = spec.split(":")
        f = np.load(path)
        win, y, rule = (f[f"{column}.{x}"] for x in ("win", "y", "rule"))
        if view:
            ok = f[column + ".view"] == int(view[0])
            win, y, rule = win[ok], y[ok], rule[ok]
        parts.append((int(many), torch.from_numpy(win), torch.from_numpy(y), torch.from_numpy(rule), rng.permutation(len(y))))
        print(f"{name}: {len(y)} places, {many} an epoch; the font right at {(rule == y).mean():.1%}, bare {(rule == top).mean():.1%}, no slot {(y < 0).mean():.1%}", flush=True)
    slow = [p for n, p in net.named_parameters() if not n.startswith("trust")]
    opt = torch.optim.Adam([{"params": slow, "lr": rate}, {"params": [net.trust.weight], "lr": rate * 10}])
    size = sum(p[0] for p in parts)
    steps = epochs * (size // BATCH)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda k: 1 - 0.95 * min(1, k / steps))
    keep, until, first, took = os.environ.get("KEEP"), float(os.environ.get("UNTIL", "inf")), 0, 0.0
    if keep and os.path.exists(keep):
        d = torch.load(keep, weights_only=False)
        assert d["steps"] == steps, "KEEP belongs to another training"
        net.load_state_dict(d["net"])
        opt.load_state_dict(d["opt"])
        sched.load_state_dict(d["sched"])
        torch.set_rng_state(d["rng"])
        first = d["epoch"]
        print(f"going on after epoch {first}", flush=True)
    for e in range(first, epochs):
        if time.time() + took * 1.1 > until:
            sys.exit(3)
        t0, run, picked = time.time(), 0.0, []
        for many, win, y, rule, order in parts:
            at = torch.from_numpy(np.take(order, np.arange(e * many, (e + 1) * many), mode="wrap"))
            picked.append((win[at], y[at], rule[at]))
        wins, ys, rules = (torch.cat(x) for x in zip(*picked))
        net.train()
        mixed = torch.randperm(size)
        for k in range(0, size - BATCH + 1, BATCH):
            at = mixed[k : k + BATCH]
            x, y, r = wins[at].long(), ys[at].long(), rules[at].long()
            x = torch.where((torch.rand(x.shape) < MASK) & (torch.arange(2 * W + 1) != W) & (x > 0), 1, x)
            p, ok = F.log_softmax(net(x, r), -1), net.cand[x[:, W]] >= 0
            doubt = -(p * ok).sum(-1) / ok.sum(-1)
            loss = torch.where(y < 0, doubt.clamp(max=20), -p.gather(1, y.clamp(min=0)[:, None])[:, 0]).mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sched.step()
            run += float(loss.detach())
        print(f"epoch {e + 1} ({time.time() - t0:.0f}s) loss {run / (size // BATCH):.4f}", flush=True)
        took = time.time() - t0
        torch.save(net.state_dict(), out)
        if keep:
            d = {"net": net.state_dict(), "opt": opt.state_dict(), "sched": sched.state_dict(), "rng": torch.get_rng_state(), "epoch": e + 1, "steps": steps}
            torch.save(d, keep + ".part")
            os.replace(keep + ".part", keep)

    for spec in specs[cut + 1 :]:
        name, spec = spec.split("=")
        win, y, rule, view = read_places(spec)
        new = corrected(net, win, rule)
        for v, title in enumerate(("whole line", "Chromium")):
            m = view == v
            cells = [f"wrong {np.mean((g != y[m]) & (g != top)):.2%}, bare {np.mean((g != y[m]) & (g == top)):.2%}" for g in (rule[m], new[m])]
            print(f"{name}, {title}: {cells[0]} -> {cells[1]}", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
