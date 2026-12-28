"""Hard attention (nets.py: pick) as something GSUB can do without a sum.

usage: discrete.py places-folder pick.pt out.pkl [epochs 4] [share 0.5]        (SEE and HEADS as in the training)

  groups   the kanji fall into G groups for each head: one list of rules each
  tokens   all characters fall into TOKENS groups, alike to the attention of both heads
  rank     head, what stands beside the kanji at all, group, place, token -> the number of the rule that takes this character. Rules are tried in this order, so the taken character is
           the one with the highest score, in steps of 1/LEVELS of the range of scores
  code     what the taken character says: next to the kanji the character itself, further away one of FAR groups for each place
Only what the codes say is then trained again, for the attention is now a little different."""

import os
import pickle
import sys
import time

import nets
import numpy as np
import torch
from attention import Attention, kmeans
from torch.nn import functional as F

T, W, PLACES, SEE, K, HEADS, D = nets.T, nets.W, nets.PLACES, nets.SEE, nets.K, nets.HEADS, nets.D
G, TOKENS, LEVELS, FAR = (nets.env(*x) for x in (("G", 24), ("TOKENS", 96), ("LEVELS", 6), ("FAR", 64)))
NEAR = nets.env("NEAR", 2)  # rules only look this far; the network hardly ever takes anything beyond


def root(x, w):
    """the square root of the matrix of second moments: distances after it are differences in score"""
    v, u = np.linalg.eigh((x * w[:, None]).T @ x / w.sum())
    return (u * np.sqrt(np.maximum(v, 0))) @ u.T


def quantile(x, w, q):
    o = np.argsort(x)
    return x[o][np.searchsorted(np.cumsum(w[o]), q * w.sum())]


class Codes(nets.Out):
    """the codes of the taken characters add up"""

    def __init__(self, cand, codes):
        super().__init__(cand)
        self.says = torch.nn.Embedding(codes, K)

    def forward(self, own, code):
        return self.score(own, F.relu(self.says(code).sum(1)))


def test(net, dev):
    out = np.zeros((len(T.CUTS), 2))
    with torch.no_grad():
        for own, code, y, view in dev:
            p = torch.cat([F.softmax(net(own[k : k + 16384], code[k : k + 16384]), -1) for k in range(0, len(own), 16384)])
            sure, says = (x.numpy() for x in p.max(-1))
            for v in (0, 1):
                m = view == v
                out += [[((sure > c) & (says != y))[m].mean(), (sure <= c)[m].mean()] for c in T.CUTS]
    return ", ".join(f"{c}: {a:.2%} / {b:.2%}" for c, (a, b) in zip(T.CUTS, out / 2 / len(dev)))


def cluster(net, seen, own):
    """-> the group of each kanji for each head, the kind of each character, and what they share: a query, a key"""
    n = len(seen)
    q, k, at, pb = (x.detach().numpy().astype(np.float64) for x in (net.q.weight, net.k.weight, net.at, net.pb))
    q, k = q.reshape(n, HEADS, D), k.reshape(n, HEADS, D)
    use, kan = np.flatnonzero(seen > 0), np.flatnonzero((own > 0) & (net.cand[:, 0].numpy() >= 0))
    use = use[use > 0]
    sw, kw = np.sqrt(seen[use]), np.sqrt(own[kan])
    x = np.concatenate([k[use, h] @ root(q[kan, h], kw) for h in range(HEADS)], 1)
    tokens = np.zeros(n, np.int64)  # 0: characters never seen
    t, _ = kmeans(x, sw, TOKENS - 1)
    tokens[use] = t + 1
    mean = np.zeros((TOKENS, HEADS, D))
    for h in range(HEADS):
        for i in range(D):
            mean[1:, h, i] = np.bincount(t, sw * k[use, h, i], TOKENS - 1) / np.maximum(np.bincount(t, sw, TOKENS - 1), 1e-9)
    P, groups, qc = 2 * SEE, np.zeros((HEADS, n), np.int64), np.zeros((HEADS, G, D), np.float32)
    for h in range(HEADS):
        look = (mean[:, h][None] + at[h][:, None]).reshape(-1, D)
        g, _ = kmeans(q[kan, h] @ root(look, np.repeat(np.ones(P), TOKENS)), kw, G)
        groups[h, kan] = g
        for i in range(D):
            qc[h, :, i] = np.bincount(g, kw * q[kan, h, i], G) / np.maximum(np.bincount(g, kw, G), 1e-9)
    return groups, tokens, qc, mean.astype(np.float32)


def main(folder, path, out, epochs=4, share=0.5):
    t0, epochs, B = time.time(), int(epochs), 4096
    torch.set_num_threads(nets.env("THREADS", 2))
    torch.manual_seed(0)
    cand = torch.from_numpy(np.load(folder + "/numbering.npz")["cand"]).long()
    saved = torch.load(path, weights_only=True)
    tied = saved["kind"] == "tied"
    net = nets.Tied(cand, *(saved["net"][x] for x in ("groups", "kinds", "qc", "kc"))) if tied else nets.Pick(cand)
    net.load_state_dict(saved["net"])
    net.soft = 0.0
    parts, dev = nets.data(folder, float(share))
    n = len(cand)
    seen, own = np.zeros(n), np.zeros(n)
    for _, w, _, order in parts:
        x = w[torch.from_numpy(order[:300000])].numpy()
        seen += np.bincount(x[:, PLACES].ravel(), minlength=n)
        own += np.bincount(x[:, W], minlength=n)
    use = np.flatnonzero(seen > 0)
    use, sw = use[use > 0], np.sqrt(seen[use[use > 0]])
    if not tied:
        groups, tokens, qc, kc = cluster(net, seen, own)
        print(f"{time.time() - t0:.0f}s: {G} groups of kanji for each head, {TOKENS} kinds of characters", flush=True)
        net = nets.Tied(cand, *(torch.from_numpy(x) for x in (groups, tokens, qc, kc)), )
        net.load_state_dict({**{k: v for k, v in saved["net"].items() if k not in ("q.weight", "k.weight")}, "groups": net.groups, "kinds": net.kinds, "qc": net.qc.data, "kc": net.kc.data})
        print("in groups:", nets.T.test(net, dev), flush=True)
        if not os.environ.get("FIXED"):
            nets.train(net, "tied", cand, parts, dev, epochs)
            torch.save({"kind": "tied", "net": net.state_dict()}, out + ".pt")
    qc, kc, at, pb = (x.detach().numpy().astype(np.float64) for x in (net.qc, net.kc, net.at, net.pb))
    groups, tokens = net.groups.numpy(), net.kinds.numpy()
    often = np.bincount(tokens, seen, TOKENS) + 1e-3
    P = 2 * SEE
    turn = np.array([(p % SEE) * 2 + p // SEE for p in range(P)])  # within a level: left 1, right 1, left 2 ... (rules of 1 share a subtable)
    rank, rules = np.zeros((HEADS, 4, G, P, TOKENS), np.int64), 0
    for h in range(HEADS):
        look = (kc[:, h][None] + at[h][:, None]).reshape(-1, D)
        for j in range(G):
            alone = (qc[h, j] @ look.T).reshape(P, TOKENS)
            for e in range(1, 4):
                there = np.array([e >> (p // SEE) & 1 and p % SEE < NEAR for p in range(P)], bool)  # places where something can stand
                s = (alone + pb[h, e][:, None])[there]
                near_ones = [i for i, p in enumerate(np.flatnonzero(there)) if p % SEE == 0]
                # one of the neighbours is always there, so what scores below both hardly ever wins: no steps are spent on it
                low = max(quantile(s[i], often, 0.02) for i in near_ones)
                high = max(quantile(s[i], often, 0.98) for i in range(len(s)))
                v = np.floor((high - s) / max(high - low, 1e-9) * LEVELS).clip(0, LEVELS).astype(int)
                first = np.empty(len(s), int)  # within a step: the place that scores higher on the whole
                first[np.argsort(-(s * often).sum(1) / often.sum())] = np.arange(len(s))
                u, r = np.unique(v * P + first[:, None], return_inverse=True)
                rank[h, e, j] = 1 << 20
                rank[h, e, j, there], rules = r.reshape(s.shape), rules + len(u)
    if os.environ.get("FIXED"):  # for comparison: no attention, always the places the training starts with
        for h in range(HEADS):
            for e in range(1, 4):
                want = (0, SEE)[h] if e == 3 else (0, 1)[h] if e == 1 else (SEE + 1, SEE)[h]
                order = sorted(range(P), key=lambda p: (p != want, turn[p]))
                rank[h, e] = np.argsort(order)[None, :, None]
    near = net.near.detach().numpy()
    far, FARS = np.zeros((P, n), np.int64), FAR
    for p in range(P):
        if p % SEE:
            f, _ = kmeans(near[p][use].astype(np.float64), sw, FAR - 1, 10)
            far[p, use] = f + 1
    d = {"see": SEE, "FAR": FARS, "tokens": tokens, "groups": groups, "rank": rank, "far": far}
    a = Attention(d)
    print(f"{time.time() - t0:.0f}s: {rules} rules of attention for {HEADS} heads x {G} groups of kanji; {a.codes} codes", flush=True)
    w = dev[0][0]
    with torch.no_grad():
        near_ = w[:, PLACES].long()
        there = near_ > 0
        best = net.look(w[:, W].long(), near_, there[:, 0] + 2 * there[:, SEE]).masked_fill(~there[:, None], -99).argmax(-1).numpy()
    c = a(w.numpy())
    want = np.where(there.any(1).numpy()[:, None], a.code[best, near_.numpy()[np.arange(len(w))[:, None], best]], 0)
    print("the rules take what the network takes: " + ", ".join(f"head {h + 1} {np.mean(want[:, h] == c[:, h]):.1%}" for h in range(HEADS)), flush=True)
    new = Codes(cand, a.codes)
    new.out.load_state_dict(net.out.state_dict())
    new.bias.load_state_dict(net.bias.state_dict())
    first, w = np.zeros((a.codes, K)), np.zeros(a.codes)
    for p in range(P):
        np.add.at(first, a.code[p], near[p] * (seen + 0.01)[:, None])
        np.add.at(w, a.code[p], seen + 0.01)
    first[0] = 0
    first[-4:], w[-4:] = net.edge.detach().numpy(), 1
    new.says.weight.data = torch.from_numpy((first / np.maximum(w, 1e-9)[:, None]).astype(np.float32))
    dev = [(w[:, W].long(), torch.from_numpy(a(w.numpy())).long(), y, v) for w, y, v in dev]
    print(f"{time.time() - t0:.0f}s: before training: {test(new, dev)}", flush=True)
    parts = [(many, w[:, W], torch.from_numpy(a(w.numpy())), y, order) for many, w, y, order in parts]
    print(f"{time.time() - t0:.0f}s: all places looked at", flush=True)
    size = sum(p[0] for p in parts)
    steps = epochs * (size // B)
    opt = torch.optim.Adam(new.parameters(), lr=0.006)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda k: 1 - 0.95 * min(1, k / max(steps, 1)))
    for e in range(epochs):
        t1, got = time.time(), []
        for many, o, c, y, order in parts:
            i = torch.from_numpy(np.take(order, np.arange(e * many, (e + 1) * many), mode="wrap"))
            got.append((o[i], c[i], y[i]))
        O, C, Y = (torch.cat(x) for x in zip(*got))
        mixed, run = torch.randperm(size), 0.0
        for i in range(0, size - B + 1, B):
            i = mixed[i : i + B]
            o, y = O[i].long(), Y[i].long()
            p, ok = F.log_softmax(new(o, C[i].long()), -1), cand[o] >= 0
            doubt = -(p * ok).sum(-1) / ok.sum(-1)
            loss = torch.where(y < 0, doubt.clamp(max=20), -p.gather(1, y.clamp(min=0)[:, None])[:, 0]).mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            sched.step()
            run += float(loss.detach())
        print(f"epoch {e + 1}: {time.time() - t1:.0f}s, loss {run / (size // B):.4f}; {test(new, dev)}", flush=True)
    d |= {"says": new.says.weight.detach().numpy(), "out": new.out.weight.detach().numpy(), "bias": new.bias.weight.detach().numpy()[:, 0]}
    pickle.dump(d, open(out, "wb"))


if __name__ == "__main__":
    main(*sys.argv[1:])
