"""Small-device (tinyML) networks in place of the rule table, each at its best: what the font could not do is allowed, so a loss here settles it.

usage: zoo_nets.py data.npz kind[,kind...] [epochs] [part]      data.npz: zoo_data.py; part: share of the training places (to try the code)
binary   weights and signals of two values (BNN)              attn   one layer of attention (a tiny Transformer)
ternary  a small convolution with weights -1, 0, 1             grnn   FastGRNN, from each end towards the kanji
dwn      bits into randomly wired tables of 6 inputs (differentiable weightless network), two layers
poly     neurons of 3 inputs of 8 levels, polynomial inside, output rounded to 8 levels (PolyLUT), two layers
All see 4 characters on each side and choose among the readings a kanji had in training. In all of them the last step, which weighs the
signals for each reading, is in real numbers.
"""

import sys
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

W, D, N = 4, 64, 2 * 4 + 1
SETS = [("Tatoeba", 0), ("Tatoeba", 1), ("web", 0), ("web", 1), ("unseen-words", 0), ("unseen-names", 0), ("real-names", 0)]


def sign(x):
    return torch.where(x >= 0, 1.0, -1.0) + x.clamp(-1, 1) - x.clamp(-1, 1).detach()


def ternary(w):
    a = w.abs().mean()
    t = torch.where(w.abs() > 0.7 * a, torch.sign(w), 0.0) * a * 1.5
    return t + w - w.detach()


class Binary(nn.Module):
    def __init__(self):
        super().__init__()
        self.a, self.b = nn.Linear(D * N, 768, bias=False), nn.Linear(768, 256, bias=False)
        self.na, self.nb = nn.BatchNorm1d(768), nn.BatchNorm1d(256)

    def forward(self, e):
        x = sign(self.na(F.linear(sign(e.flatten(1)), sign(self.a.weight * 10) / 24)))
        return sign(self.nb(F.linear(x, sign(self.b.weight * 10) / 27)))


class Ternary(nn.Module):
    def __init__(self):
        super().__init__()
        self.a, self.b = nn.Conv1d(D, 128, 3, padding=1), nn.Conv1d(128, 128, 3, padding=1)
        self.out = nn.Linear(128 * N, 256)

    def forward(self, e):
        x = F.relu(F.conv1d(e.transpose(1, 2), ternary(self.a.weight), self.a.bias, padding=1))
        x = F.relu(F.conv1d(x, ternary(self.b.weight), self.b.bias, padding=1))
        return F.relu(F.linear(x.flatten(1), ternary(self.out.weight), self.out.bias))


class Grnn(nn.Module):
    def __init__(self, h=128):
        super().__init__()
        self.w, self.u = nn.ModuleList(nn.Linear(D, h) for _ in range(2)), nn.ModuleList(nn.Linear(h, h, bias=False) for _ in range(2))
        self.zeta, self.nu = nn.Parameter(torch.full((2,), 1.0)), nn.Parameter(torch.full((2,), -4.0))
        self.own, self.mix, self.h = nn.Linear(D, 256), nn.Linear(2 * h, 256), h

    def forward(self, e):
        ends = []
        for s, order in enumerate((range(W), range(2 * W, W, -1))):
            h = e.new_zeros(len(e), self.h)
            for i in order:
                a = self.w[s](e[:, i]) + self.u[s](h)
                g = torch.sigmoid(a)
                h = (torch.sigmoid(self.zeta[s]) * (1 - g) + torch.sigmoid(self.nu[s])) * torch.tanh(a) + g * h
            ends.append(h)
        return F.relu(self.mix(torch.cat(ends, 1)) + self.own(e[:, W]))


class Attn(nn.Module):
    def __init__(self):
        super().__init__()
        self.at = nn.Parameter(torch.randn(N, D) * 0.02)
        self.layer = nn.TransformerEncoderLayer(D, 4, 256, 0.0, batch_first=True, norm_first=True)
        self.out = nn.Linear(2 * D, 256)

    def forward(self, e):
        x = self.layer(e + self.at)
        return F.relu(self.out(torch.cat([x[:, W], x.mean(1)], 1)))


class Lookup(torch.autograd.Function):
    """bits (batch, nodes, 6), table (nodes, 64) -> the entry's sign as 0 or 1. Backwards: an entry learns from the places that used it, a bit
    from the difference between the two entries it chooses from."""

    @staticmethod
    def forward(ctx, v, table):
        at = (v.long() << torch.arange(6)).sum(-1) + 64 * torch.arange(len(table))
        t = torch.sigmoid(table).flatten()
        ctx.save_for_backward(at, t)
        return (t[at] > 0.5).float()

    @staticmethod
    def backward(ctx, g):
        at, t = ctx.saved_tensors
        gt = torch.bincount(at.flatten(), g.flatten(), minlength=len(t)).float() * t * (1 - t)
        gv = torch.stack([g * (t[at | 1 << k] - t[at & ~(1 << k)]) for k in range(6)], -1)
        return gv, gt.view(-1, 64)


class Dwn(nn.Module):
    """a table of 64 numbers for each node; while learning it reads between its entries, and its answer is rounded to 0 or 1"""

    def __init__(self, n=(1024, 512)):
        super().__init__()
        g = torch.Generator().manual_seed(1)
        self.wire = [torch.randint(0, a, (b, 6), generator=g) for a, b in zip((D * N, n[0]), n)]
        self.table = nn.ParameterList(nn.Parameter(torch.randn(b, 64)) for b in n)

    def forward(self, e):
        x = (sign(e.flatten(1)) + 1) / 2
        for wire, table in zip(self.wire, self.table):
            x = Lookup.apply(x[:, wire], table)
        return 2 * x - 1


class Poly(nn.Module):
    def __init__(self, n=(1024, 512)):
        super().__init__()
        g = torch.Generator().manual_seed(1)
        self.wire = [torch.randint(0, a, (b, 3), generator=g) for a, b in zip((D * N, n[0]), n)]
        self.w = nn.ParameterList(nn.Parameter(torch.randn(b, 10) * 0.6) for b in n)
        self.norm = nn.ModuleList(nn.BatchNorm1d(b) for b in n)

    @staticmethod
    def level(x):
        x = x.clamp(-1, 1)
        return torch.round(x * 3.5 + 3.5) / 3.5 - 1 + x - x.detach()

    def forward(self, e):
        x = self.level(e.flatten(1))
        for wire, w, norm in zip(self.wire, self.w, self.norm):
            a, b, c = x[:, wire].unbind(-1)
            m = torch.stack([torch.ones_like(a), a, b, c, a * b, a * c, b * c, a * a, b * b, c * c], -1)
            x = self.level(norm((m * w).sum(-1)) * 0.6)
        return x


KINDS = {"binary": (Binary, 256), "ternary": (Ternary, 256), "grnn": (Grnn, 256), "attn": (Attn, 256), "dwn": (Dwn, 512), "poly": (Poly, 512)}


class Net(nn.Module):
    def __init__(self, kind, chars, pairs):
        super().__init__()
        body, h = KINDS[kind]
        self.emb, self.body = nn.Embedding(chars, D), body()
        self.out, self.bias, self.own = nn.Embedding(pairs, h), nn.Embedding(pairs, 1), nn.Embedding(chars, h)
        nn.init.normal_(self.emb.weight, std=0.5)
        nn.init.normal_(self.out.weight, std=h**-0.5)
        nn.init.zeros_(self.bias.weight)

    def forward(self, win, cand):
        return (self.out(cand) @ self.body(self.emb(win))[:, :, None])[..., 0] + self.bias(cand)[..., 0]


def score(name, said, z):
    """said(win) -> (reading, how sure); as many readings shown as the rules show, and the rules with the network where they are silent"""
    rows = {"rules": [], f"{name}, alone": [], f"rules, then {name} > 0.8": []}
    han = np.zeros(len(z["chars"]) + 2, bool)
    han[2:] = [("一" <= c <= "鿿" or "㐀" <= c <= "䶿" or c == "々") for c in z["chars"]]
    for s, v in SETS:
        at = z[f"{s}.view"] == v
        win, y, rule = z[f"{s}.win"][at], z[f"{s}.y"][at], z[f"{s}.rule"][at]
        y = np.where(y < 0, -9, y)
        got, sure = said(win)
        cut = np.sort(sure)[::-1][min(len(sure) - 1, int((rule != -1).sum()))]
        beside = han[win[:, W - 1]] | han[win[:, W + 1]]
        for row, a in zip(rows.values(), (rule, np.where(sure > cut, got, -1), np.where((rule == -1) & beside & (sure > 0.8), got, rule))):
            row.append(f"{100 * np.mean(a == y):.2f} {100 * np.mean((a != y) & (a != -1)):.2f}")
    print(f"{'right wrong, % of kanji':32}" + "".join(f"{n + (' Chromium' if v else ''):>18}" for n, v in SETS))
    for k, r in rows.items():
        print(f"{k:32}" + "".join(f"{c:>18}" for c in r), flush=True)


def places(z, part=1.0):
    """every different place once, with sqrt(times seen)"""
    win, y = z["train.win"], z["train.y"]
    if part < 1:
        keep = np.random.default_rng(0).random(len(y)) < part
        win, y = win[keep], y[keep]
    keep = y >= 0
    rows = np.concatenate([win[keep].astype(np.int32), y[keep, None]], 1)
    both, n = np.unique(rows, axis=0, return_counts=True)
    return both[:, :-1], both[:, -1], n


def main():
    path, kinds, *more = sys.argv[1:]
    epochs, part = int(more[0]) if more else 4, float(more[1]) if len(more) > 1 else 1.0
    z = dict(np.load(path))
    cand = torch.from_numpy(z["cand"]).long()
    win, y, n = places(z, part)
    win, y, weight = torch.from_numpy(win).long(), torch.from_numpy(y).long(), torch.from_numpy(np.sqrt(n)).float()
    own = cand[win[:, W]]
    ok = (own == y[:, None]).any(1)
    target = (own == y[:, None]).float().argmax(1)[ok]
    win, weight = win[ok], weight[ok]
    B = 8192
    for kind in kinds.split(","):
        torch.manual_seed(0)
        t0 = time.time()
        net = Net(kind, len(cand), int(cand.max()) + 1)
        opt = torch.optim.Adam(net.parameters(), 3e-3)
        sched = torch.optim.lr_scheduler.OneCycleLR(opt, 6e-3, total_steps=epochs * (len(win) // B + 1), pct_start=0.15)
        for e in range(epochs):
            order, run = torch.randperm(len(win)), 0.0
            for k in range(0, len(win), B):
                at = order[k : k + B]
                x = win[at]
                x = torch.where((torch.rand(x.shape) < 0.03) & (torch.arange(N) != W) & (x > 0), 1, x)
                c = cand[x[:, W]]
                loss = (F.cross_entropy(net(x, c.clamp(min=0)).masked_fill(c < 0, -1e9), target[at], reduction="none") * weight[at]).sum() / weight[at].sum()
                opt.zero_grad(set_to_none=True)
                loss.backward()
                nn.utils.clip_grad_norm_(net.parameters(), 1.0)
                opt.step()
                sched.step()
                run += float(loss.detach())
            print(f"{kind} epoch {e + 1}: loss {run / (len(win) // B + 1):.3f}, {time.time() - t0:.0f}s", flush=True)
        torch.save(net.state_dict(), f"{path[:-4]}-{kind}.pt")
        net.eval()

        def said(w):
            got, sure = [], []
            with torch.no_grad():
                for k in range(0, len(w), 16384):
                    x = torch.from_numpy(w[k : k + 16384]).long()
                    c = cand[x[:, W]]
                    s, j = F.softmax(net(x, c.clamp(min=0)).masked_fill(c < 0, -1e9), -1).max(-1)
                    got.append(c.gather(1, j[:, None])[:, 0])
                    sure.append(s)
            return torch.cat(got).numpy(), torch.cat(sure).numpy()

        score(kind, said, z)


if __name__ == "__main__":
    main()
