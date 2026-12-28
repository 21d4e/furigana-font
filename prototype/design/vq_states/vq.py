"""Vector quantization: the two networks of gsub/ml learn together with the states their table will have.

usage: vq.py train folder ctx.pkl out-folder [epochs]     (folder: numbering, texts, words, more0..3.npz; HELD=places.npz: its cc and wiki instead of
                                                           newcc and newwiki, its ccdev and wikidev to test with)
       vq.py states ctx.pkl codes.npz states.npz          (ctx.pkl: lab.py contexts, made with the new networks)

Every kanji has its own list of codes for each side, one for each state; they start as the means of today's states. The numbers a side gives are
replaced by the nearest code before the two sides are added, so the network learns under the loss the table will have. The gradient goes through a
soft choice among the TOP nearest codes, which hardens while it learns (from HOT to COLD of the usual distance). The networks see what the table
sees: two characters a side, the rest unknown."""

import os
import pickle
import sys
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

G = os.environ["GSUB"]
sys.path[:0] = [G + "/ml", G + "/rule-ml", G + "/common"]
import train as N

E = lambda k, v: float(os.environ.get(k, v))  # noqa: E731
TOP, HOT, COLD, STAY = 8, E("HOT", 1), E("COLD", 0.1), E("STAY", 0.1)
GENTLY, CODES, SIZE = E("GENTLY", 0.1), E("CODES", 0.003), int(E("SIZE", 2000000))
W, K, BATCH = N.W, N.K, N.BATCH


class Codes(nn.Module):
    def __init__(self, d, side, kanji):
        super().__init__()
        size, first, rows, at = torch.zeros(kanji, dtype=torch.long), torch.zeros(kanji, dtype=torch.long), [], 0
        for k, (_, vec, w, st) in d["ctx"].items():
            n = int(st[side].max()) + 1
            m = np.zeros((n, vec[side].shape[1]))
            np.add.at(m, st[side], vec[side] * w[side][:, None])
            rows.append(m / np.bincount(st[side], w[side])[:, None])
            size[k], first[k], at = n, at, at + n
        self.register_buffer("size", size)
        self.register_buffer("first", first)
        self.code = nn.Parameter(torch.from_numpy(np.concatenate(rows)).float())
        self.wide = 1.0  # the usual distance, set by the first batch

    def nearest(self, own, h):
        """the TOP nearest codes of each row; kanji with as many codes are looked at together"""
        out = torch.zeros(len(own), TOP, dtype=torch.long)
        with torch.no_grad():
            n = self.size[own]
            for low, high in ((0, 8), (8, 24), (24, 60), (60, 127)):
                at = torch.nonzero((n > low) & (n <= high))[:, 0]
                for x in at.split(1024):
                    many = torch.arange(max(TOP, high))
                    miss = many[None] >= n[x][:, None]
                    c = self.code[(self.first[own[x]][:, None] + many).masked_fill(miss, 0)]
                    dist = (c**2).sum(-1) - 2 * (c @ h[x][:, :, None])[..., 0]
                    out[x] = self.first[own[x]][:, None] + dist.masked_fill(miss, 1e9).topk(TOP, largest=False).indices.minimum(n[x][:, None] - 1)
        return out

    def forward(self, own, h, heat):
        c = self.code[self.nearest(own, h)]
        dist = ((h[:, None] - c) ** 2).sum(-1)
        if self.training:
            self.wide = 0.99 * self.wide + 0.01 * float(dist[:, 0].detach().mean()) if self.wide != 1.0 else float(dist[:, 0].detach().mean())
        soft = F.softmax(-dist / (heat * self.wide), -1)
        mix = (soft[..., None] * c).sum(1)
        return c[:, 0] + mix - mix.detach(), dist[:, 0].mean() / self.wide


class Both(nn.Module):
    def __init__(self, nets, d, cand):
        super().__init__()
        self.nets, self.codes = nn.ModuleList(nets), nn.ModuleList(Codes(d, s, len(cand)) for s in (0, 1))
        self.register_buffer("cand", cand, persistent=False)

    def forward(self, win, heat=1.0, hard=True):
        own, sides, far = win[:, W], [], 0
        for k in (0, 1):
            near = win[:, :W].flip(1) if k == 0 else win[:, W + 1 :]
            h = torch.cat([n.side(k, own, near) for n in self.nets], 1)
            if hard:
                h, x = self.codes[k](own, h, heat)
                far = far + x
            sides.append(h)
        h, c, out = sides[0] + sides[1], self.cand[own], 0
        q = c.clamp(min=0)
        for i, n in enumerate(self.nets):
            out = out + ((n.out(q) @ F.relu(h[:, i * K : (i + 1) * K])[:, :, None])[..., 0] + n.bias(q)[..., 0]) / len(self.nets)
        return out.masked_fill(c < 0, -1e9), far


def two(win):
    """what the table sees: beyond two characters a side, only whether something stands there"""
    win = win.clone()  # farthest left ... nearest left, the kanji, nearest right ... farthest right
    left, right = (win[:, W - 2] > 0).to(win.dtype), (win[:, W + 2] > 0).to(win.dtype)
    win[:, : W - 2], win[:, W + 3 :] = left[:, None], right[:, None]
    return win


def test(net, dev, hard):
    net.eval()
    out = np.zeros((len(N.CUTS), 2))
    with torch.no_grad():
        for win, y, view in dev:
            p = [F.softmax(net(win[k : k + 8192].long(), hard=hard)[0], -1).max(-1) for k in range(0, len(win), 8192)]
            sure, says = torch.cat([x.values for x in p]).numpy(), torch.cat([x.indices for x in p]).numpy()
            for v in (0, 1):
                m = view == v
                out += [[((sure > c) & (says != y))[m].mean(), (sure <= c)[m].mean()] for c in N.CUTS]
    net.train()
    out /= 2 * len(dev)
    return ", ".join(f"{c}: {a:.2%} / {b:.2%} = {a + b / 4:.3%}" for c, (a, b) in list(zip(N.CUTS, out))[1:4])


def train(folder, ctx, out, epochs=3):
    epochs, rng = int(epochs), np.random.default_rng(0)
    torch.set_num_threads(int(os.environ.get("THREADS", 4)))
    torch.manual_seed(0)
    os.makedirs(out, exist_ok=True)
    cand = torch.from_numpy(np.load(folder + "/numbering.npz")["cand"]).long()
    d = pickle.load(open(ctx, "rb"))
    net = Both([N.load(p, cand).train() for p in os.environ["FROM"].split(",")], d, cand)
    known, held, parts = torch.zeros(len(cand), dtype=torch.bool), np.load(os.environ["HELD"]), []
    known[list(d["ctx"])] = True
    del d
    total = sum(abs(m) for s in N.SETS.values() for m in s.values())
    for file, sets in N.SETS.items():
        f = np.load(f"{folder}/{file}.npz")
        for name, many in sets.items():
            g, x = (held, name[3:]) if name in ("newcc", "newwiki") else (f, name)
            w, y = g[x + ".win"], g[x + ".y"]
            keep = known.numpy()[w[:, W]] & (y >= 0)
            if many < 0:
                keep &= g[x + ".view"] == 0
            at = rng.permutation(np.flatnonzero(keep))[: abs(many) * SIZE // total * epochs]
            parts.append((abs(many) * SIZE // total, two(torch.from_numpy(w[at])), torch.from_numpy(y[at])))
            del w, y, keep
    dev = []
    for n in ("ccdev", "wikidev"):
        w, y, v = held[n + ".win"], held[n + ".y"], held[n + ".view"]
        m = known.numpy()[w[:, W]]
        dev.append((two(torch.from_numpy(w[m])), y[m], v[m]))
    print(f"before, as the networks are: {test(net, dev, False)}\nbefore, with today's states: {test(net, dev, True)}", flush=True)
    size = sum(p[0] for p in parts)
    steps, step = epochs * (size // BATCH), 0
    group = lambda x, lr: {"params": list(x), "lr": lr}  # noqa: E731
    slow = [p for n, p in net.nets.named_parameters() if ".sides." in n]
    rest = [p for n, p in net.nets.named_parameters() if ".sides." not in n]
    opt = torch.optim.Adam([group(rest, 0.006 * GENTLY), group(slow, 0.002 * GENTLY), group(net.codes.parameters(), CODES)])
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda k: min(1, (k + 1) / 50) * (1 - 0.95 * min(1, k / steps)))
    for e in range(epochs):
        t0, run, X, Y = time.time(), 0.0, [], []
        for many, w, y in parts:
            at = torch.from_numpy(np.arange(e * many, (e + 1) * many) % len(y))
            X.append(w[at])
            Y.append(y[at])
        X, Y, mixed = torch.cat(X), torch.cat(Y), torch.randperm(size)
        for k in range(0, size - BATCH + 1, BATCH):
            at = mixed[k : k + BATCH]
            x, y = X[at].long(), Y[at].long()
            x = torch.where((torch.rand(x.shape) < 0.02) & (torch.arange(2 * W + 1) != W) & (x > 0), N.UNKNOWN, x)
            says, far = net(x, HOT * (COLD / HOT) ** (step / steps))
            ce = F.cross_entropy(says, y)
            opt.zero_grad(set_to_none=True)
            (ce + STAY * far).backward()
            nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sched.step()
            run, step = run + float(ce.detach()), step + 1
            if step == 100:
                print(f"100 steps of {steps}: {time.time() - t0:.0f}s", flush=True)
        print(f"epoch {e + 1}: {time.time() - t0:.0f}s, loss {run / (size // BATCH):.4f}\n  states {test(net, dev, True)}\n  free   {test(net, dev, False)}", flush=True)
        for n in net.nets:
            kind = "count" if isinstance(n, N.Count) else "transformer"
            torch.save({"kind": kind, "net": n.state_dict()}, f"{out}/{kind}.pt")
        np.savez(out + "/codes.npz", **{f"{x}{s}": getattr(c, x).detach().numpy() for s, c in enumerate(net.codes) for x in ("code", "first", "size")})


def states(ctx, codes, out):
    d, z, save = pickle.load(open(ctx, "rb")), np.load(codes), {}
    c = {k: z[k] for k in z.files}
    for k, (_, vec, _, now) in d["ctx"].items():
        for s in (0, 1):
            n, i = c[f"size{s}"][k], c[f"first{s}"][k]
            v, m = vec[s].astype(np.float32), c[f"code{s}"][i : i + n]
            save[f"{k}.{s}"] = ((m**2).sum(1) - 2 * v @ m.T).argmin(1).astype(np.int16) if n else now[s]
    np.savez(out, **save)


if __name__ == "__main__":
    {"train": train, "states": states}[sys.argv[1]](*sys.argv[2:])
