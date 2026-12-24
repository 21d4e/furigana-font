"""A network that knows what the rules said and learns only to put them right (boosting: rules first, the network on what is left).

usage: fixnet.py lut-data.npz places.npz other.npz out.pt start.pt epochs      places.npz: fixnet_data.py; other.npz: the same test
       places read by the font whose RULES were taught the training text instead: the fair rival
start.pt: a network of lutnet.py (lut) or zoo_nets.py (grnn), taught sentences and words; here it goes on from there, on text the font's
rules have not seen. Its score for the reading the font shows gets a bonus of its own for each kanji and reading: how far to trust the rule.
The font's answer is changed where the network prefers another reading and is surer than t. t is chosen on cctest; the rest is the test.
start.pt,start.pt,...: several lut networks learning together, their scores added; in the test each score is one of 8 whole numbers, so
the adding is a table as well.
For lut nothing but tables is needed: (kanji, left state, right state, the rule's reading) -> new reading, and only changes are written.
SPLIT=1 (grnn): the left and the right side give their scores apart, and the two are added: one addition per reading. In the test each
side's score is one of 8 whole numbers. What one side says depends on the kanji and at most 4 characters, as a rule does.
"as a table": with the changes met in the training text only, which is what a font would hold.
"""

import os
import sys
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

base, places, other, out, start, epochs = sys.argv[1:]
sys.argv = sys.argv[:1]
from lutnet import HEAT, Lut, W  # noqa: E402
from zoo_nets import Net  # noqa: E402

torch.set_num_threads(2)
torch.manual_seed(0)
B, epochs = 8192, int(epochs)
z0, z, zo = np.load(base), np.load(places), np.load(other)
cand = torch.from_numpy(z0["cand"]).long()
TOP, pairs = cand.shape[1], int(cand.max()) + 1
saved = torch.load(start.split(",")[0])
lut, many = "net" in saved, "," in start


class Sum(nn.Module):
    """networks whose scores are added; each score is measured from that network's favourite, in steps of 0.7, 7 at the most"""

    def __init__(self, nets):
        super().__init__()
        self.nets = nn.ModuleList(nets)

    def forward(self, x, c):
        no = cand[x[:, W]] < 0
        each = [F.log_softmax(n(x, c).masked_fill(no, -1e9), -1).clamp(min=-50) for n in self.nets]
        if not self.training:
            each = [-((e.max(-1, keepdim=True).values - e) / 0.7).round().clamp(max=7) * 0.7 for e in each]
        return sum(each)

    def states(self, x):
        return [n.states(x) for n in self.nets]


def loaded(p):
    d = torch.load(p)
    n = Lut(len(cand), pairs, d["classes"], d["states"])
    n.load_state_dict(d["net"])
    return n


if lut:
    net = Sum([loaded(p) for p in start.split(",")]) if many else loaded(start)
    HEAT.update(tau=0.3, soft=False)
else:
    net = Net(start.rsplit("-", 1)[1][:-3], len(cand), pairs)
    net.load_state_dict(saved)


class Split(nn.Module):
    def __init__(self, whole):
        super().__init__()
        g = whole.body
        self.emb, self.w, self.u, self.zeta, self.nu, self.h = whole.emb, g.w, g.u, g.zeta, g.nu, g.h
        self.mix, self.own, self.out = (nn.ModuleList(m() for _ in range(2)) for m in (lambda: nn.Linear(g.h, 256), lambda: nn.Linear(g.own.in_features, 256), lambda: nn.Embedding(pairs, 256)))
        with torch.no_grad():
            for k in range(2):
                self.mix[k].weight.copy_(g.mix.weight[:, k * g.h : (k + 1) * g.h]), self.mix[k].bias.copy_(g.mix.bias / 2)
                self.own[k].weight.copy_(g.own.weight / 2), self.own[k].bias.copy_(g.own.bias / 2)
                self.out[k].weight.copy_(whole.out.weight)
        self.bias = whole.bias

    def forward(self, win, c):
        e, no, total = self.emb(win), cand[win[:, W]] < 0, self.bias(c)[..., 0] * 0
        for k, order in enumerate((range(W), range(2 * W, W, -1))):
            h = e.new_zeros(len(e), self.h)
            for i in order:
                a = self.w[k](e[:, i]) + self.u[k](h)
                gate = torch.sigmoid(a)
                h = (torch.sigmoid(self.zeta[k]) * (1 - gate) + torch.sigmoid(self.nu[k])) * torch.tanh(a) + gate * h
            one = (self.out[k](c) @ F.relu(self.mix[k](h) + self.own[k](e[:, W]))[:, :, None])[..., 0] + self.bias(c)[..., 0] / 2
            one = one.masked_fill(no, -1e9)
            if not self.training:
                one = -((one.max(-1, keepdim=True).values - one) / STEP).round().clamp(max=LEVELS - 1) * STEP
            total = total + one.clamp(min=-1e6)
        return total


STEP, LEVELS = float(os.environ.get("STEP", 1.5)), int(os.environ.get("LEVELS", 8))
if os.environ.get("SPLIT"):
    net = Split(net)
trust = nn.Embedding(pairs, 1)
nn.init.constant_(trust.weight, 3.0)


def logits(x, rule):
    c = cand[x[:, W]]
    s = net(x, c.clamp(min=0)).masked_fill(c < 0, -1e9)
    has = rule < TOP
    r = rule.clamp(max=TOP - 1)
    bonus = trust(c.gather(1, r[:, None]).clamp(min=0))[:, 0, 0] * has
    return s + F.one_hot(r, TOP) * bonus[:, None]


win, y, rule = (torch.from_numpy(z["train." + k]).long() for k in ("win", "y", "rule"))
keep = y >= 0
win, y, rule = win[keep], y[keep], rule[keep]
opt = torch.optim.Adam([{"params": net.parameters(), "lr": 1e-3}, {"params": trust.parameters(), "lr": 2e-2}])
total = max(1, epochs * (len(win) // B + 1))
sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda k: 1 - 0.95 * k / total)
print(f"{'sum' if many else 'lut' if lut else 'grnn'}: {len(win)} places, the font right at {(rule == y).float().mean():.2%}", flush=True)
for e in range(epochs):
    net.train()
    t0, run, order = time.time(), 0.0, torch.randperm(len(win))
    for k in range(0, len(win), B):
        at = order[k : k + B]
        x = win[at]
        x = torch.where((torch.rand(x.shape) < 0.02) & (torch.arange(2 * W + 1) != W) & (x > 0), 1, x)
        loss = F.cross_entropy(logits(x, rule[at]), y[at])
        opt.zero_grad(set_to_none=True)
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        opt.step()
        sched.step()
        run += float(loss.detach())
    print(f"epoch {e + 1} ({time.time() - t0:.0f}s) loss {run / (len(win) // B + 1):.4f}", flush=True)
if not epochs:  # epochs = 0: only the test, of a network learned before; for several t
    d = torch.load(out)
    net.load_state_dict(d["net"]), trust.load_state_dict(d["trust"])
else:
    torch.save({"net": net.state_dict(), "trust": trust.state_dict(), "start": start}, out)


def answer(name):
    """-> what it would say, how sure, and for lut the key of the table (kept beside out.pt, for the runs with 0 epochs)"""
    keep = f"{out}.{name}.npz"
    if not epochs and os.path.exists(keep):
        return [a if a.ndim else None for a in np.load(keep).values()]
    w, r = (torch.from_numpy(z[f"{name}.{k}"]).long() for k in ("win", "rule"))
    said, sure, keys = [], [], []
    net.eval()
    with torch.no_grad():
        for k in range(0, len(w), 16384):
            x, q = w[k : k + 16384], r[k : k + 16384]
            s, j = F.softmax(logits(x, q), -1).max(-1)
            said.append(j), sure.append(s)
            if lut:
                ends = net.states(x) if many else [net.states(x)]
                keys.append(torch.stack([((x[:, W] * 1024 + a) * 1024 + b) * 32 + (0 if many else q) for (_, a), (_, b) in ends], 1))
    res = torch.cat(said).numpy(), torch.cat(sure).numpy(), torch.cat(keys).numpy() if lut else None
    np.savez(keep, *(np.float32(0) if a is None else a for a in res))
    return res


def count(y, r):
    return np.array([(r == y).sum(), ((r != y) & (r != TOP)).sum(), (r == TOP).sum()])


line = lambda c: " / ".join(f"{x / c.sum():.2%}" for x in c)  # noqa: E731
sets = ["cctest", "web", "wiki", "tatoeba", "news", "novels"] if epochs else os.environ.get("SETS", "web,news,tatoeba,novels").split(",")
got = {n: answer(n) for n in sets}
if not epochs:
    s, p, k = answer("train") if lut and not many else (None,) * 3
    if k is not None:
        s, p, k = (a[(s != z["train.rule"]) & (p > 0.5)] for a in (s, p, k[:, 0]))
    print("right / wrong / bare per kanji; in brackets: with the changes met in the training text only")
    for n in sets:
        for v, title in enumerate(("whole line", "Chromium")):
            at = z[n + ".view"] == v
            yy, r0, (s1, p1, k1) = z[n + ".y"][at], z[n + ".rule"][at], [a if a is None else a[at] for a in got[n]]
            print(f"{n}, {title}: the font {line(count(yy, r0))} | same text to the rules {line(count(yy, zo[n + '.rule'][zo[n + '.view'] == v]))}")
            for t in (0.5, 0.7, 0.8, 0.9, 0.95, 0.98):
                row = f"   > {t:<4}  {line(count(yy, np.where(p1 > t, s1, r0)))}"
                if lut and not many:
                    row += f"   ({line(count(yy, np.where((p1 > t) & np.isin(k1[:, 0], np.unique(k[p > t])), s1, r0)))})"
                print(row, flush=True)
    sys.exit()
best = {}
for v in (0, 1):
    at, (s, p, _) = z["cctest.view"] == v, got["cctest"]
    yy, r = z["cctest.y"][at], z["cctest.rule"][at]
    score = {t: (lambda c: c[1] + 0.33 * c[2])(count(yy, np.where(p[at] > t, s[at], r))) for t in (0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.98)}
    best[v] = min(score, key=score.get)
t = {v: best[v] for v in best}
print("surer than", t, "(a wrong reading counts as three bare ones)")
known = None
if lut:
    s, p, k = answer("train")
    r, v = z["train.rule"], z["train.view"]
    use = np.ones(len(s), bool) if many else (s != r) & (p > np.where(v == 0, t[0], t[1]))
    keys = [np.unique(k[use, j], return_counts=True) for j in range(k.shape[1])]
    known = [u for u, _ in keys]
    print("as a table: " + ", ".join(f"{len(u)} {'scores' if many else 'changes'} met in the training text ({(n > 1).sum()} more than once)" for u, n in keys))
print("right / wrong / bare per kanji, against the teacher")
for n in sets:
    for v, title in enumerate(("whole line", "Chromium")):
        at = z[n + ".view"] == v
        yy, r, (s, p, k) = z[n + ".y"][at], z[n + ".rule"][at], got[n]
        rows = [("the font", r), ("same text to the rules", zo[n + ".rule"][zo[n + ".view"] == v]), ("same text to the network", np.where(p[at] > t[v], s[at], r))]
        if lut:
            rows.append(("  as a table", np.where((p[at] > t[v]) & np.all([np.isin(k[at][:, j], u) for j, u in enumerate(known)], 0), s[at], r)))
        print(f"{n}, {title}: " + " | ".join(f"{a} {line(count(yy, b))}" for a, b in rows), flush=True)
