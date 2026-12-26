"""fixnet.py's SPLIT network (left score + right score + trust in the rule's reading), taught names and lone words as well as sentences.

usage: sidenet.py lut-data.npz start.pt out.pt epochs group=places.npz:prefix:samples-an-epoch[:view] ... -- dev=places.npz:prefix ... names=names.pkl
       epochs 0: only the test, of out.pt
groups: places the font's rules have not seen teach how often the rules are wrong; places they have seen teach that they are mostly right.
A place whose reading the kanji has no slot for teaches doubt: all its readings alike.
environment: LR (0.001), MASK: how often a neighbour is hidden (0.02), CTX=1: each side also says how far to trust the rule HERE, SMOOTH,
ERR: places where the font is wrong or bare are drawn this many times as often (1), LONE: share of the kanji with nothing on either side to
keep, as nothing can be learnt there (1), DEEP: characters seen on each side (4; the tables hold 2).
THREADS, TESTS=1: print every set at the chosen thresholds.
A change needs to be surer than t; t differs for mending a reading and for filling in a missing one. Both are chosen on the dev sets: least
wrong + bare / 3 on average, with whole names at most 1 point more wrong than the font and words at most 0.15."""

import os
import pickle
import sys
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

E = os.environ.get
W, STEP, LEVELS = 4, 1.5, 8
B, LR, MASK, CTX, SMOOTH = 8192, float(E("LR", 1e-3)), float(E("MASK", 0.02)), bool(E("CTX")), float(E("SMOOTH", 0))
ERR, LONE, DEEP = float(E("ERR", 1)), float(E("LONE", 1)), int(E("DEEP", 4))


class Side(nn.Module):
    def __init__(self, cand, pairs, d=64, h=128):
        super().__init__()
        self.register_buffer("cand", cand, persistent=False)
        self.emb = nn.Embedding(len(cand), d)
        two = lambda f: nn.ModuleList(f() for _ in range(2))  # noqa: E731
        self.w, self.u, self.mix, self.own = two(lambda: nn.Linear(d, h)), two(lambda: nn.Linear(h, h, bias=False)), two(lambda: nn.Linear(h, 256)), two(lambda: nn.Linear(d, 256))
        self.out, self.bias = two(lambda: nn.Embedding(pairs, 256)), nn.Embedding(pairs, 1)
        self.zeta, self.nu = nn.Parameter(torch.zeros(2)), nn.Parameter(torch.zeros(2))
        self.trust, self.here = nn.Embedding(pairs, 1), two(lambda: nn.Linear(256, 1))
        for m in self.here:
            nn.init.zeros_(m.weight), nn.init.zeros_(m.bias)

    def side(self, k, own, near):
        """kanji, its neighbours on one side, nearest first -> scores in steps below the favourite, and trust in the rule in steps"""
        c = self.cand[own]
        if DEEP < W:  # beyond: nothing if the last one seen is nothing, else unknown
            near = torch.cat([near[:, :DEEP], (near[:, DEEP - 1 : DEEP] != 0).long().expand(-1, W - DEEP)], 1)
        e, h = self.emb(near), None
        h = e.new_zeros(len(e), self.w[k].out_features)
        for j in range(W - 1, -1, -1):
            a = self.w[k](e[:, j]) + self.u[k](h)
            g = torch.sigmoid(a)
            h = (torch.sigmoid(self.zeta[k]) * (1 - g) + torch.sigmoid(self.nu[k])) * torch.tanh(a) + g * h
        f = F.relu(self.mix[k](h) + self.own[k](self.emb(own)))
        q = c.clamp(min=0)
        s = ((self.out[k](q) @ f[:, :, None])[..., 0] + self.bias(q)[..., 0] / 2).masked_fill(c < 0, -1e9)
        return (s - s.max(-1, keepdim=True).values) / STEP, self.here[k](f)[:, 0] / STEP if CTX else f.new_zeros(len(f))

    def forward(self, win, rule):
        c = self.cand[win[:, W]]
        (s0, t0), (s1, t1) = self.side(0, win[:, W], win[:, W - 1 - torch.arange(W)]), self.side(1, win[:, W], win[:, W + 1 :])
        if not self.training:  # as the tables hold it
            s0, s1, t0, t1 = s0.round().clamp(min=1 - LEVELS), s1.round().clamp(min=1 - LEVELS), t0.round().clamp(-4, 3), t1.round().clamp(-4, 3)
        s = ((s0.clamp(min=-1e6) + s1.clamp(min=-1e6)) * STEP).masked_fill(c < 0, -1e9)
        top = c.shape[1]
        r = rule.clamp(max=top - 1)
        bonus = (self.trust(c.gather(1, r[:, None]).clamp(min=0))[:, 0, 0] + (t0 + t1) * STEP) * (rule < top)
        return s + F.one_hot(r, top) * bonus[:, None]


def load_net(base, path):
    z = np.load(base)
    cand = torch.from_numpy(z["cand"]).long()
    net, d = Side(cand, int(cand.max()) + 1), torch.load(path)
    state = {**d["net"], "trust.weight": d["trust"]["weight"]} if "trust" in d else d  # "trust": fixnet.py's file
    miss = net.load_state_dict(state, strict=False)
    assert all(k.startswith("here") for k in miss.missing_keys) and not miss.unexpected_keys, miss
    return net, z


def ask(net, win, rule):
    said, sure = [], []
    net.eval()
    with torch.no_grad():
        for k in range(0, len(win), 16384):
            s, j = F.softmax(net(win[k : k + 16384], rule[k : k + 16384]), -1).max(-1)
            said.append(j), sure.append(s)
    return torch.cat(said).numpy(), torch.cat(sure).numpy()


def change(rule, said, sure, t, top):
    return np.where((said != rule) & (sure > np.where(rule == top, t[1], t[0])), said, rule)


def judge(names, new, kana, cand):  # whole names: right, wrong, not all shown
    from kana import canon

    c, k = [0, 0, 0], 0
    for _, gold, got, at, win, rule in names:
        got = list(got)
        for i, w, r in zip(at, win, rule):
            if new[k] != r:
                got[i] = kana[cand[w[W]][new[k]]] if new[k] < cand.shape[1] else "?"
            k += 1
        said = "".join(r.split("/")[0] for r in got if r not in (None, "~"))
        c[2 if "?" in got or not said else int(canon(said) not in gold)] += 1
    return np.array(c) / sum(c)


def main():
    cut = sys.argv.index("--")
    base, start, out, epochs, *groups = sys.argv[1:cut]
    torch.set_num_threads(int(E("THREADS", 2)))
    torch.manual_seed(0)
    np.random.seed(0)
    epochs = int(epochs)
    net, z = load_net(base, start if epochs else out)
    cand, kana, top = z["cand"], [str(x)[1:] for x in z["kana"]], z["cand"].shape[1]
    if epochs:
        parts = []
        for g in groups:
            name, spec = g.split("=")
            path, prefix, many, *view = spec.split(":")
            f = np.load(path)
            w, y, r = (f[f"{prefix}.{x}"] for x in ("win", "y", "rule"))
            if view:
                ok = f[prefix + ".view"] == int(view[0])
                w, y, r = w[ok], y[ok], r[ok]
            if LONE < 1:
                ok = (w[:, W - 1] != 0) | (w[:, W + 1] != 0) | (np.random.rand(len(w)) < LONE)
                w, y, r = w[ok], y[ok], r[ok]
            parts.append((name, int(many), torch.from_numpy(w), torch.from_numpy(y), torch.from_numpy(r)))
            print(f"{name}: {len(y)} places, {many} an epoch; the font right at {(r == y).mean():.1%}, bare {(r == top).mean():.1%}, no slot {(y < 0).mean():.1%}", flush=True)
        slow = [p for n, p in net.named_parameters() if not n.startswith(("trust", "here"))]
        opt = torch.optim.Adam([{"params": slow, "lr": LR}, {"params": [net.trust.weight, *net.here.parameters()], "lr": LR * 10}])
        size = sum(p[1] for p in parts)
        total = epochs * (size // B)
        sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda k: 1 - 0.95 * min(1, k / total))
        orders = [np.random.permutation(len(p[3])) for p in parts]
        chance = [np.cumsum(np.where((p[3] != p[4]).numpy(), ERR, 1.0)) for p in parts]
        used = [0] * len(parts)
        for e in range(epochs):
            t0, run, xs, ys, rs = time.time(), 0.0, [], [], []
            for n, (_, many, w, y, r) in enumerate(parts):
                at = torch.from_numpy(np.take(orders[n], np.arange(used[n], used[n] + many), mode="wrap"))
                used[n] += many
                if ERR != 1:
                    at = torch.from_numpy(np.minimum(np.searchsorted(chance[n], np.random.rand(many) * chance[n][-1]), len(y) - 1))
                xs.append(w[at]), ys.append(y[at]), rs.append(r[at])
            xs, ys, rs = torch.cat(xs), torch.cat(ys), torch.cat(rs)
            net.train()
            mixed = torch.randperm(len(ys))
            for k in range(0, len(ys) - B + 1, B):
                at = mixed[k : k + B]
                x, y, r = xs[at].long(), ys[at].long(), rs[at].long()
                x = torch.where((torch.rand(x.shape) < MASK) & (torch.arange(2 * W + 1) != W) & (x > 0), 1, x)
                p, ok = F.log_softmax(net(x, r), -1), net.cand[x[:, W]] >= 0
                even = -(p * ok).sum(-1) / ok.sum(-1)
                hit = -p.gather(1, y.clamp(min=0)[:, None])[:, 0]
                loss = torch.where(y < 0, even.clamp(max=20), hit * (1 - SMOOTH) + even.clamp(max=20) * SMOOTH).mean()
                opt.zero_grad(set_to_none=True)
                loss.backward()
                nn.utils.clip_grad_norm_(net.parameters(), 1.0)
                opt.step()
                sched.step()
                run += float(loss.detach())
            print(f"epoch {e + 1} ({time.time() - t0:.0f}s) loss {run / (len(ys) // B):.4f}", flush=True)
            torch.save({**net.state_dict()}, out)
    # ---- the test
    res = {}
    for spec in sys.argv[cut + 1 :]:
        name, spec = spec.split("=")
        if spec.endswith(".pkl"):
            data = pickle.load(open(spec, "rb"))
            w, r = torch.tensor([x for n in data for x in n[4]]), torch.tensor([x for n in data for x in n[5]])
            said, sure = ask(net, w, r)
            res[name] = lambda t, d=data, r=r.numpy(), s=said, p=sure: judge(d, change(r, s, p, t, top), kana, cand)
        else:
            path, prefix = spec.split(":")
            f = np.load(path)
            for v, title in enumerate(("line", "Chromium")):
                ok = np.flatnonzero((f[prefix + ".view"] == v) & (f[prefix + ".y"] >= 0))
                w, y, r = (f[f"{prefix}.{x}"][ok] for x in ("win", "y", "rule"))
                said, sure = ask(net, torch.from_numpy(w).long(), torch.from_numpy(r).long())

                def score(t, y=y, r=r, s=said, p=sure):
                    g = change(r, s, p, t, top)
                    return np.array([(g == y).mean(), ((g != y) & (g != top)).mean(), (g == top).mean()])

                res[f"{name} {title}"] = score
    font = {n: f((2, 2)) for n, f in res.items()}
    ts = (0.5, 0.7, 0.8, 0.9, 0.95, 0.98, 0.99, 0.995, 2)
    cost = lambda c: c[1] + c[2] / 3  # noqa: E731
    grid, fits = {}, {}
    for a in ts:
        for b in ts:
            c = {n: f((a, b)) for n, f in res.items()}
            grid[a, b] = np.mean([cost(c[n]) - cost(font[n]) for n in c])
            fits[a, b] = all(c[n][1] - font[n][1] <= (0.01 if n.startswith("names") else 0.0015 if n.startswith("words") else 1) for n in c)
    show = lambda t: "  ".join(f"{n} {f(t)[0]:.2%} / {f(t)[1]:.2%}" for n, f in res.items())  # noqa: E731
    print("right / wrong\nfont " + show((2, 2)))
    for title, pool in (("best", list(grid)), ("best within the limits", [t for t in grid if fits[t]])):
        t = min(pool, key=grid.get)
        print(f"{title}: mend > {t[0]}, fill > {t[1]}: cost {grid[t] * 100:+.3f} points\n     " + show(t), flush=True)
    for t in ((0.7, 0.9), (0.9, 0.9), (0.98, 0.98)):
        print(t, f"cost {grid[t] * 100:+.3f}\n     " + show(t))


if __name__ == "__main__":
    sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
    main()
