"""Other shapes for the network that becomes the font's tables, trained alike on the same places.

usage: S=scratch shapes.py name epochs [key=value ...]     (in a checkout of main; DATA: a folder like build/net-only of gsub/rnn-only)
  KIND=grnn   the present one: a FastGRNN for each side; score = left + right
       attn   a small Transformer for each side (LAYERS, HEADS, SIZE): the kanji and its 4 neighbours on that side; score = left + right
       count  no side networks: K hidden numbers, each a sum of one weight per neighbour (the counting glyph of "How a font can run code"),
              cut at 0; score = a weighted sum of them. The only shape here whose every step is an addition a font can do itself
       join   a side's K numbers come from a small Transformer over the kanji and that side (as in attn), and are put together as in count:
              max(0, left + right), then a weighted sum.  PLUS=1: the weights of count are added to them;
              INIT=count.pt (environment): they start as those of a taught counting network, and the Transformer starts at 0
  MID=1       a third score, from the kanji and the nearest character on both sides at once: one more addition
  LR BATCH DROP WARM; BODY: another learning rate for the side networks; SHARE: part of the places used, for quick looks
After every epoch the state is kept in name.keep, to go on from there after a stop.

Printed after every second epoch: wrong and bare, averaged over 3 texts x 2 views (whole line, cut as Chromium cuts), at several
thresholds; "near": the same network when it sees only 2 characters a side, as the tables do. Scores are rounded as in the tables."""

import os
import sys
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

W, STEP, LEVELS, EMB, WIDE = 4, 1.5, 8, 64, 256
N = os.environ.get("DATA", "build/net-only") + "/"
CUTS = (0.6, 0.67, 0.75, 0.82, 0.88, 0.93)
SETS = dict(texts=dict(tatoeba=400000, wiki=700000, cc=600000, novels=400000, newcc=400000, newwiki=300000),
            words=dict(words=400000, names=-200000, real=-300000, han=-150000))  # places an epoch; minus: only whole


class Grnn(nn.Module):
    def __init__(self, o, state=128):
        super().__init__()
        self.w, self.u = nn.Linear(EMB, state), nn.Linear(state, state, bias=False)
        self.zeta, self.nu = nn.Parameter(torch.zeros(())), nn.Parameter(torch.zeros(()))
        self.mix, self.own = nn.Linear(state, WIDE), nn.Linear(EMB, WIDE)

    def forward(self, own, near):  # near: nearest first
        h = None
        for j in range(W - 1, -1, -1):
            a = self.w(near[:, j]) + (self.u(h) if h is not None else 0)
            g = torch.sigmoid(a)
            new = (torch.sigmoid(self.zeta) * (1 - g) + torch.sigmoid(self.nu)) * torch.tanh(a)
            h = new if h is None else new + g * h
        return F.relu(self.mix(h) + self.own(own))


class Attn(nn.Module):
    """before-norm Transformer; only the kanji's own place is read out"""

    def __init__(self, o, wide=WIDE):
        super().__init__()
        d, self.heads = o["SIZE"], o["HEADS"]
        self.up, self.at = nn.Linear(EMB, d), nn.Parameter(torch.randn(W + 1, d) * 0.02)
        block = lambda: nn.ModuleDict(dict(n1=nn.LayerNorm(d), qkv=nn.Linear(d, 3 * d), o=nn.Linear(d, d), n2=nn.LayerNorm(d), a=nn.Linear(d, 2 * d), b=nn.Linear(2 * d, d)))  # noqa: E731
        self.blocks = nn.ModuleList(block() for _ in range(o["LAYERS"]))
        self.norm, self.out = nn.LayerNorm(d), nn.Linear(d, wide)

    def forward(self, own, near):
        x = self.up(torch.cat([own[:, None], near], 1)) + self.at
        n, t, d = x.shape
        for i, b in enumerate(self.blocks):
            q, k, v = b["qkv"](b["n1"](x)).view(n, t, 3, self.heads, d // self.heads).permute(2, 0, 3, 1, 4)
            if i == len(self.blocks) - 1:  # the last layer: only the kanji asks
                q, x = q[:, :, :1], x[:, :1]
            y = F.scaled_dot_product_attention(q, k, v).transpose(1, 2).reshape(n, -1, d)
            x = x + b["o"](y)
            x = x + b["b"](F.gelu(b["a"](b["n2"](x))))
        return self.out(self.norm(x[:, 0]))


class Net(nn.Module):
    def __init__(self, cand, o):
        super().__init__()
        self.o, pairs = o, int(cand.max()) + 1
        self.register_buffer("cand", cand, persistent=False)
        if o["KIND"] in ("count", "join"):
            self.near = nn.Parameter(torch.randn(2 * W, len(cand), o["K"]) * 0.05)
            self.out, self.bias = nn.Embedding(pairs, o["K"]), nn.Embedding(pairs, 1)
            nn.init.normal_(self.out.weight, 0, 0.1)
            if o["KIND"] == "join":
                self.emb = nn.Embedding(len(cand), EMB)
                self.sides = nn.ModuleList(Attn(o, o["K"]) for _ in range(2))
                if not o["PLUS"]:
                    self.near = None
            return
        self.emb = nn.Embedding(len(cand), EMB)
        self.sides = nn.ModuleList({"grnn": Grnn, "attn": Attn}[o["KIND"]](o) for _ in range(2))
        self.out, self.bias = nn.ModuleList(nn.Embedding(pairs, WIDE) for _ in range(2 + o["MID"])), nn.Embedding(pairs, 1)
        if o["MID"]:
            self.both = nn.Sequential(nn.Linear(3 * EMB, WIDE), nn.ReLU(), nn.Linear(WIDE, WIDE), nn.ReLU())

    def side(self, k, own, near):
        """join: the K numbers of side k; near: nearest first"""
        x = self.sides[k](self.emb(own), self.emb(near))
        if self.o["PLUS"]:
            x = x + sum(F.embedding(near[:, j], self.near[W - 1 - j if k == 0 else W + j]) for j in range(W))
        return x

    def forward(self, win):
        c = self.cand[win[:, W]]
        q, no = c.clamp(min=0), c < 0
        if self.o["KIND"] == "join":
            h = self.side(0, win[:, W], win[:, W - 1 - torch.arange(W)]) + self.side(1, win[:, W], win[:, W + 1 :])
            return ((self.out(q) @ F.relu(h)[:, :, None])[..., 0] + self.bias(q)[..., 0]).masked_fill(no, -1e9)
        if self.o["KIND"] == "count":
            at = torch.cat([win[:, :W], win[:, W + 1 :]], 1)
            h = F.relu(sum(F.embedding(at[:, j], self.near[j]) for j in range(2 * W)))
            return ((self.out(q) @ h[:, :, None])[..., 0] + self.bias(q)[..., 0]).masked_fill(no, -1e9)
        e = self.emb(win)
        own = e[:, W]
        f = [self.sides[0](own, e[:, W - 1 - torch.arange(W)]), self.sides[1](own, e[:, W + 1 :])]
        if self.o["KIND"] == "attn":
            f = [F.relu(x) for x in f]
        if self.o["MID"]:
            f.append(self.both(torch.cat([e[:, W - 1], own, e[:, W + 1]], 1)))
        s = 0
        for k, x in enumerate(f):
            if self.training and self.o["DROP"]:
                x = F.dropout(x, self.o["DROP"])
            y = ((self.out[k](q) @ x[:, :, None])[..., 0] + self.bias(q)[..., 0] / len(f)).masked_fill(no, -1e9)
            y = (y - y.max(-1, keepdim=True).values) / STEP
            if not self.training:
                y = y.round().clamp(min=1 - LEVELS)
            s = s + y.clamp(min=-1e6)
        return (s * STEP).masked_fill(no, -1e9)


def options(args):
    o = dict(KIND="grnn", MID=0, LAYERS=1, HEADS=4, SIZE=128, K=16, PLUS=0, LR=0.006, BATCH=4096, DROP=0.0, SHARE=1.0, WARM=0.0, BODY=0.0)
    for x in args:
        k, v = x.split("=")
        o[k] = type(o[k])(v)
    return o


def answers(net, win, near=False):
    if near:
        win = win.clone()
        for j in (0, 1, 7, 8):  # 1 = unknown; what lies beyond an end stays "nothing there"
            win[:, j] = torch.where(win[:, j] > 0, 1, win[:, j])
    with torch.no_grad():
        p = [F.softmax(net(win[k : k + 16384].long()), -1).max(-1) for k in range(0, len(win), 16384)]
    return torch.cat([x.values for x in p]).numpy(), torch.cat([x.indices for x in p]).numpy()


def test(net, dev, near=False):
    """-> text: wrong / bare at every threshold, averaged over the texts and views"""
    net.eval()
    out = np.zeros((len(CUTS), 2))
    for win, y, view in dev:
        s, g = answers(net, win, near)
        for v in (0, 1):
            m = view == v
            out += [[((s > c) & (g != y))[m].mean(), (s <= c)[m].mean()] for c in CUTS]
    net.train()
    return " ".join(f"{a:.2%}/{b:.2%}" for a, b in out / 2 / len(dev))


def main(name, epochs, *args):
    o, epochs = options(args), int(epochs)
    torch.set_num_threads(int(os.environ.get("THREADS", 4)))
    torch.manual_seed(int(os.environ.get("SEED", 0)))
    rng = np.random.default_rng(int(os.environ.get("SEED", 0)))
    cand = torch.from_numpy(np.load(N + "numbering.npz")["cand"]).long()
    net, parts = Net(cand, o), []
    for file, sets in SETS.items():
        f = np.load(N + file + ".npz")
        for s, many in sets.items():
            w, y = f[s + ".win"], f[s + ".y"]
            if many < 0:
                m = f[s + ".view"] == 0
                w, y = w[m], y[m]
            parts.append((int(abs(many) * o["SHARE"]), torch.from_numpy(w), torch.from_numpy(y), rng.permutation(len(y))))
    f = np.load(N + "dev.npz")
    dev = [(torch.from_numpy(f[n + ".win"]), f[n + ".y"], f[n + ".view"]) for n in ("cc", "wiki", "tatoeba")]
    size, batch = sum(p[0] for p in parts), o["BATCH"]
    steps = epochs * (size // batch)
    body = [p for n, p in net.named_parameters() if n.startswith("sides")]
    rest = [p for n, p in net.named_parameters() if not n.startswith("sides")]
    opt = torch.optim.Adam([dict(params=rest, lr=o["LR"]), dict(params=body, lr=o["BODY"] or o["LR"])] if body else rest, lr=o["LR"])
    warm = max(1, o["WARM"] * steps)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda k: min(1, (k + 1) / warm) * (1 - 0.95 * min(1, k / steps)))
    if os.environ.get("INIT"):
        known = torch.load(os.environ["INIT"], weights_only=True)["net"]
        assert net.load_state_dict(known, strict=False).unexpected_keys == []
        for side in getattr(net, "sides", []):
            nn.init.zeros_(side.out.weight), nn.init.zeros_(side.out.bias)
    print(name, o, sum(p.numel() for p in net.parameters()) // 1000, "k weights; thresholds", *CUTS, flush=True)
    keep, first = f"{os.environ.get('KEEP', os.environ['S'] + '/shapes')}/{name}.keep", 0
    if os.path.exists(keep):
        d = torch.load(keep, weights_only=False)
        assert d["o"] == o and d["epochs"] == epochs, "kept state of another training"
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
        net.train()
        for k in range(0, size - batch + 1, batch):
            at = mixed[k : k + batch]
            x, y = X[at].long(), Y[at].long()
            x = torch.where((torch.rand(x.shape) < 0.02) & (torch.arange(2 * W + 1) != W) & (x > 0), 1, x)
            p, ok = F.log_softmax(net(x), -1), cand[x[:, W]] >= 0
            doubt = -(p * ok).sum(-1) / ok.sum(-1)
            loss = torch.where(y < 0, doubt.clamp(max=20), -p.gather(1, y.clamp(min=0)[:, None])[:, 0]).mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sched.step()
            run += float(loss.detach())
        more = ""
        if e % 2 or e == epochs - 1:
            more = f"\n  all  {test(net, dev)}\n  near {test(net, dev, True)}"
        print(f"{name} epoch {e + 1} {time.time() - t0:.0f}s loss {run / (size // batch):.4f}{more}", flush=True)
        if o["SHARE"] == 1:
            state = [x.state_dict() for x in (net, opt, sched)]
            torch.save(dict(o=o, epochs=epochs, epoch=e + 1, rng=torch.get_rng_state(), state=state), keep + ".part")
            os.replace(keep + ".part", keep)
    torch.save({"o": o, "net": net.state_dict()}, f"{os.environ['S']}/shapes/{name}.pt")
    if os.path.exists(keep):
        os.remove(keep)


if __name__ == "__main__":
    main(*sys.argv[1:])
