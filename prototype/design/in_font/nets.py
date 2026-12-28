"""Networks meant to run inside a font. Trained like gsub/ml/train.py (its data, its test).

usage: nets.py places-folder kind out.pt [epochs] [share of the data]

  pick   hard attention, for GSUB. Each head looks at the 2 W characters around the kanji and takes exactly one: the one with the highest score.
         The score depends on the kanji, the character there and its place. What the taken characters say is added, as in the counting network.
         In a font "the highest score" needs no sum: the rules of one lookup are tried in order and the first that fits wins.
  small  a one-layer Transformer (soft attention) small enough to be worked out for every kanji, for the Wasm shaper; learns from TEACHERS

HEADS (2), D (32), SEE (4: characters a side), K (128), SIZE (64), RATE, THREADS (2), TEACHERS (count.pt,transformer.pt), START"""

import os
import sys
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

ML = os.environ.get("ML", "gsub/ml")
sys.path.insert(0, ML)
import train as T

env = lambda k, d: type(d)(os.environ.get(k, d))  # noqa: E731
HEADS, D, SEE, K, SIZE = env("HEADS", 2), env("D", 32), env("SEE", 4), env("K", 128), env("SIZE", 64)
W = T.W
PLACES = [W - 1 - j for j in range(SEE)] + [W + 1 + j for j in range(SEE)]  # columns of win: left, nearest first, then right


class Out(nn.Module):
    def __init__(self, cand):
        super().__init__()
        self.register_buffer("cand", cand, persistent=False)
        pairs = int(cand.max()) + 1
        self.out, self.bias = nn.Embedding(pairs, K), nn.Embedding(pairs, 1)
        nn.init.normal_(self.out.weight, 0, 0.1)

    def score(self, own, h):
        c = self.cand[own]
        q = c.clamp(min=0)
        return ((self.out(q) @ h[:, :, None])[..., 0] + self.bias(q)[..., 0]).masked_fill(c < 0, -1e9)


class Pick(Out):
    RATE = 0.01
    soft = 1.0  # 1: softmax, 0: only the highest (the gradient is always that of the softmax)

    def __init__(self, cand):
        super().__init__(cand)
        n, P = len(cand), 2 * SEE
        self.near = nn.Parameter(torch.randn(P, n, K) * 0.05)
        self.edge = nn.Parameter(torch.randn(4, K) * 0.05)  # whether anything stands on the left, on the right: always known
        self.q = nn.Embedding(n, HEADS * D)
        self.k = nn.Embedding(n, HEADS * D)
        self.at = nn.Parameter(torch.randn(HEADS, P, D) * 0.3)
        # what a place is worth, for each head and for what stands beside the kanji at all (nothing, left, right, both).
        # To begin with the heads take the two neighbours, or where one is missing the two nearest characters of the other side
        first = [[0, SEE] if e in (0, 3) else [0, min(1, SEE - 1)] if e == 1 else [SEE + min(1, SEE - 1), SEE] for e in range(4)]
        self.pb = nn.Parameter(torch.tensor([[[2.0 if j == first[e][h % 2] else 1.0 if j % SEE == 0 else 0.0 for j in range(P)] for e in range(4)] for h in range(HEADS)]))
        nn.init.normal_(self.q.weight, 0, 0.3)
        nn.init.normal_(self.k.weight, 0, 0.3)

    def look(self, own, near, edge):  # B, heads, places
        q = self.q(own).view(-1, HEADS, 1, D)
        k = self.k(near).view(len(near), 2 * SEE, HEADS, D).transpose(1, 2)
        return (q * (k + self.at)).sum(-1) + self.pb[:, edge].transpose(0, 1)

    def forward(self, win):
        own, near = win[:, W], win[:, PLACES]
        there = near > 0  # a rule of a font can only name characters that are there
        edge = there[:, 0] + 2 * there[:, SEE]
        s = self.look(own, near, edge).masked_fill(~there[:, None], -30.0)
        a = F.softmax(s, -1)
        if self.soft < 1:
            hard = F.one_hot(s.argmax(-1), 2 * SEE).float()
            a = a + ((1 - self.soft) * (hard - a)).detach()
        # two heads on one place count once: a font that looks twice at a character learns nothing new
        a = (1 - (1 - a).clamp(min=0).prod(1)) * there
        v = torch.stack([F.embedding(near[:, j], self.near[j]) for j in range(2 * SEE)], 1)
        return self.score(own, F.relu((a[:, :, None] * v).sum(1) + self.edge[edge]))


class Tied(Pick):
    """Pick after the grouping: all kanji of a group share one query, all characters of a kind one key. Training goes on with these."""

    RATE = 0.004
    soft = 0.0

    def __init__(self, cand, groups, kinds, q, k):  # (heads, characters), (characters), (heads, groups, D), (kinds, heads, D)
        super().__init__(cand)
        del self.q, self.k
        self.register_buffer("groups", groups)
        self.register_buffer("kinds", kinds)
        self.qc, self.kc = nn.Parameter(q), nn.Parameter(k)

    def look(self, own, near, edge):
        q = torch.stack([self.qc[h][self.groups[h][own]] for h in range(HEADS)], 1)[:, :, None]
        k = self.kc[self.kinds[near]].transpose(1, 2)
        return (q * (k + self.at)).sum(-1) + self.pb[:, edge].transpose(0, 1)


class Small(Out):
    RATE = 0.008

    def __init__(self, cand):
        super().__init__(cand)
        n, H = len(cand), 4
        self.H, self.emb, self.at = H, nn.Embedding(n, SIZE), nn.Parameter(torch.randn(2 * SEE + 1, SIZE) * 0.02)
        nn.init.normal_(self.emb.weight, 0, 0.3)
        self.q, self.k, self.v, self.o = (nn.Linear(SIZE, SIZE) for _ in range(4))
        self.a, self.b, self.last = nn.Linear(SIZE, 2 * SIZE), nn.Linear(2 * SIZE, SIZE), nn.Linear(SIZE, K)

    def forward(self, win):  # no layer norm: nothing but sums, products, one softmax and max(0, x)
        own = win[:, W]
        x = self.emb(torch.cat([own[:, None], win[:, PLACES]], 1)) + self.at
        split = lambda t: t.view(len(x), -1, self.H, SIZE // self.H).transpose(1, 2)  # noqa: E731
        y = F.scaled_dot_product_attention(split(self.q(x[:, :1])), split(self.k(x)), split(self.v(x))).reshape(len(x), SIZE)
        y = x[:, 0] + self.o(y)
        y = y + self.b(F.relu(self.a(y)))
        return self.score(own, F.relu(self.last(y)))


KINDS = {"pick": Pick, "small": Small}


def data(folder, share):
    rng, parts = np.random.default_rng(0), []
    for file, sets in T.SETS.items():
        f = np.load(f"{folder}/{file}.npz")
        for name, many in sets.items():
            w, y = f[name + ".win"], f[name + ".y"]
            if many < 0:
                whole = f[name + ".view"] == 0
                w, y = w[whole], y[whole]
            parts.append((int(abs(many) * share), torch.from_numpy(w), torch.from_numpy(y), rng.permutation(len(y))))
    f = np.load(folder + "/dev.npz")
    return parts, [(torch.from_numpy(f[n + ".win"]), f[n + ".y"], f[n + ".view"]) for n in ("cc", "wiki", "tatoeba")]


def main(folder, kind, out, epochs=6, share=0.5):
    torch.set_num_threads(env("THREADS", 2))
    torch.manual_seed(0)
    cand = torch.from_numpy(np.load(folder + "/numbering.npz")["cand"]).long()
    net = KINDS[kind](cand)
    parts, dev = data(folder, float(share))
    train(net, kind, cand, parts, dev, int(epochs))
    torch.save({"kind": kind, "net": net.state_dict()}, out)


def train(net, kind, cand, parts, dev, epochs):
    B, soft = env("BATCH", 4096), getattr(net, "soft", 0.0)
    teachers = [T.load(p, cand) for p in os.environ.get("TEACHERS", "").split(",") if p]
    if os.environ.get("START"):
        net.load_state_dict(torch.load(os.environ["START"], weights_only=True)["net"])
    size = sum(p[0] for p in parts)
    steps, n = epochs * (size // B), 0
    opt = torch.optim.Adam(net.parameters(), lr=env("RATE", net.RATE))
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda k: min(1, (k + 1) / (0.02 * steps)) * (1 - 0.95 * min(1, k / steps)))
    for e in range(epochs):
        t0, run, X, Y = time.time(), 0.0, [], []
        for many, w, y, order in parts:
            at = torch.from_numpy(np.take(order, np.arange(e * many, (e + 1) * many), mode="wrap"))
            X.append(w[at])
            Y.append(y[at])
        X, Y, mixed = torch.cat(X), torch.cat(Y), torch.randperm(size)
        for k in range(0, size - B + 1, B):
            net.soft = soft * max(0.0, 1 - n / (0.5 * steps))  # the attention becomes hard over the first half
            n += 1
            at = mixed[k : k + B]
            x, y = X[at].long(), Y[at].long()
            x = torch.where((torch.rand(x.shape) < 0.02) & (torch.arange(2 * W + 1) != W) & (x > 0), T.UNKNOWN, x)
            p, ok = F.log_softmax(net(x), -1), cand[x[:, W]] >= 0
            doubt = -(p * ok).sum(-1) / ok.sum(-1)
            loss = torch.where(y < 0, doubt.clamp(max=20), -p.gather(1, y.clamp(min=0)[:, None])[:, 0]).mean()
            if teachers:
                with torch.no_grad():
                    t = F.softmax(sum(m(x) for m in teachers) / len(teachers), -1)
                loss = 0.5 * loss - 0.5 * (t * p.clamp(min=-30)).sum(-1).mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sched.step()
            run += float(loss.detach())
        was, net.soft = net.soft, 0.0
        print(f"{kind}, epoch {e + 1}: {time.time() - t0:.0f}s, loss {run / (size // B):.4f}; {T.test(net, dev)}", flush=True)
        net.soft = was


if __name__ == "__main__":
    main(*sys.argv[1:])
