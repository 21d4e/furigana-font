"""A network that knows what the rules said and learns only to put them right (boosting: rules first, the network on what is left).

usage: fixnet.py lut-data.npz places.npz other.npz out.pt start.pt epochs      places.npz: fixnet_data.py; other.npz: the same test
       places read by the font whose RULES were taught the training text instead: the fair rival
start.pt: a network of lutnet.py (lut) or zoo_nets.py (grnn), taught sentences and words; here it goes on from there, on text the font's
rules have not seen. Its score for the reading the font shows gets a bonus of its own for each kanji and reading: how far to trust the rule.
The font's answer is changed where the network prefers another reading and is surer than t. t is chosen on cctest; the rest is the test.
For lut nothing but tables is needed: (kanji, left state, right state, the rule's reading) -> new reading, and only changes are written.
"as a table": with the changes met in the training text only, which is what a font would hold.
"""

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
saved = torch.load(start)
lut = "net" in saved
if lut:
    net = Lut(len(cand), pairs, saved["classes"], saved["states"])
    net.load_state_dict(saved["net"])
    HEAT.update(tau=0.3, soft=False)
else:
    net = Net(start.rsplit("-", 1)[1][:-3], len(cand), pairs)
    net.load_state_dict(saved)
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
total = epochs * (len(win) // B + 1)
sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda k: 1 - 0.95 * k / total)
print(f"{'lut' if lut else 'grnn'}: {len(win)} places, the font right at {(rule == y).float().mean():.2%}", flush=True)
for e in range(epochs):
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
torch.save({"net": net.state_dict(), "trust": trust.state_dict(), "start": start}, out)


def answer(name):
    """-> what it would say, how sure, and for lut the key of the table"""
    w, r = (torch.from_numpy(z[f"{name}.{k}"]).long() for k in ("win", "rule"))
    said, sure, keys = [], [], []
    net.eval()
    with torch.no_grad():
        for k in range(0, len(w), 16384):
            x, q = w[k : k + 16384], r[k : k + 16384]
            s, j = F.softmax(logits(x, q), -1).max(-1)
            said.append(j), sure.append(s)
            if lut:
                (_, a), (_, b) = net.states(x)
                keys.append(((x[:, W] * 256 + a) * 256 + b) * 32 + q)
    return torch.cat(said).numpy(), torch.cat(sure).numpy(), torch.cat(keys).numpy() if lut else None


def count(y, r):
    return np.array([(r == y).sum(), ((r != y) & (r != TOP)).sum(), (r == TOP).sum()])


line = lambda c: " / ".join(f"{x / c.sum():.2%}" for x in c)  # noqa: E731
sets = [n for n in ("cctest", "web", "wiki", "tatoeba", "news", "novels")]
got = {n: answer(n) for n in sets}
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
    use = (s != r) & (p > np.where(v == 0, t[0], t[1]))
    keys, n = np.unique(k[use], return_counts=True)
    known = keys
    print(f"as a table: {len(keys)} changes met in the training text, {(n > 1).sum()} of them more than once")
print("right / wrong / bare per kanji, against the teacher")
for n in sets:
    for v, title in enumerate(("whole line", "Chromium")):
        at = z[n + ".view"] == v
        yy, r, (s, p, k) = z[n + ".y"][at], z[n + ".rule"][at], got[n]
        rows = [("the font", r), ("same text to the rules", zo[n + ".rule"][zo[n + ".view"] == v]), ("same text to the network", np.where(p[at] > t[v], s[at], r))]
        if lut:
            rows.append(("  as a table", np.where((p[at] > t[v]) & np.isin(k[at], known), s[at], r)))
        print(f"{n}, {title}: " + " | ".join(f"{a} {line(count(yy, b))}" for a, b in rows), flush=True)
