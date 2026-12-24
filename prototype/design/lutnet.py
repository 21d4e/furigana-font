"""A network whose every step can be written as a small table, beside the rule table (after LogicNets, arXiv 2004.03021).

usage: lutnet.py data.npz out.pt float|lut [epochs] [classes] [states]      data.npz: lutnet_data.py
float  real numbers all the way: characters beside the kanji -> two layers -> a score for each reading of the kanji. The ceiling.
lut    character -> one of `classes`; from the outside in, (state so far, class of the next character) -> one of `states`, three tables on
       each side; (kanji, left state, right state) -> reading. Each choice is made hard while learning (straight-through), so a table
       of whole numbers says exactly the same. In a font: a cell on each side, three passes each, and rules on the kanji's two cells.
TUNE=teach,start,cool (any of them; lut only; TEACHER=float.pt):
  teach  half of the loss is to answer like the float network, doubts included (both softened by 2)
  start  the classes begin as groups of characters the float network treats alike, not at random
  cool   the choices are soft in the first half of the learning and hard after it, the temperature falling from 1 to 0.3 all the while
RATE=0.006 (top learning rate), BATCH=8192, HIDE=0.03 (share of neighbours hidden while learning): other values to try.
Both choose among the readings the kanji had in training. Beside: the share right and wrong of the rule table, of the network, and of the
rule table with the network speaking only where the table shows nothing and the network is surer than t.
"""

import os
import sys
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

W, D = 4, 96
torch.manual_seed(0)


TUNE = set(filter(None, os.environ.get("TUNE", "").split(",")))
RATE, B, HIDE = float(os.environ.get("RATE", 6e-3)), int(os.environ.get("BATCH", 8192)), float(os.environ.get("HIDE", 0.03))
HEAT = {"tau": 1.0, "soft": False}


def hard(logits, noise):
    """the best choice as a one-hot vector, with the gradient of the soft one"""
    if HEAT["soft"]:
        g = -torch.log(-torch.log(torch.rand_like(logits).clamp(1e-9, 1 - 1e-7)))
        soft = F.softmax((logits + noise * g) / HEAT["tau"], -1)
        return soft, soft.argmax(-1)
    soft = F.softmax(logits / HEAT["tau"], -1)
    best = (logits + noise * -torch.log(-torch.log(torch.rand_like(logits).clamp(1e-9, 1 - 1e-7))) if noise else logits).argmax(-1)
    return F.one_hot(best, logits.shape[-1]).float() + soft - soft.detach(), best


class Float(nn.Module):
    def __init__(self, chars, pairs, *_):
        super().__init__()
        self.emb = nn.Embedding(chars, D)
        self.net = nn.Sequential(nn.Linear(D * (2 * W + 1), 512), nn.ReLU(), nn.Linear(512, 192), nn.ReLU())
        self.out, self.bias = nn.Embedding(pairs, 192), nn.Embedding(pairs, 1)

    def forward(self, win, cand, noise=0):
        h = self.net(self.emb(win).flatten(1))
        return (self.out(cand) @ h[:, :, None])[..., 0] + self.bias(cand)[..., 0]


class Lut(nn.Module):
    def __init__(self, chars, pairs, classes, states):
        super().__init__()
        self.cls = nn.ModuleList(nn.Embedding(chars, classes) for _ in range(2))
        self.incls = nn.ModuleList(nn.Linear(classes, 128, bias=False) for _ in range(2 * 3))
        self.instate = nn.ModuleList(nn.Linear(states, 128, bias=False) for _ in range(2 * 3))
        self.step = nn.ModuleList(nn.Sequential(nn.ReLU(), nn.Linear(128, 128), nn.ReLU(), nn.Linear(128, states)) for _ in range(2 * 3))
        self.start = nn.Parameter(torch.zeros(2, states))
        self.left, self.right, self.own = nn.Linear(states, 192, bias=False), nn.Linear(states, 192, bias=False), nn.Embedding(chars, 192)
        self.mix = nn.Sequential(nn.ReLU(), nn.Linear(192, 192), nn.ReLU())
        self.out, self.bias = nn.Embedding(pairs, 192), nn.Embedding(pairs, 1)
        for c in self.cls:
            nn.init.normal_(c.weight, std=0.5)

    def states(self, win, noise=0):
        ends = []
        for side, order in enumerate(((W - 3, W - 2, W - 1), (W + 3, W + 2, W + 1))):
            s = None
            for d, at in enumerate(order):
                x = self.incls[side * 3 + d](hard(self.cls[side](win[:, at]), noise)[0])
                if s is not None:
                    x = x + self.instate[side * 3 + d](s)
                s, best = hard(self.step[side * 3 + d](x), noise)
            ends.append((s, best))
        return ends

    def forward(self, win, cand, noise=0):
        (left, _), (right, _) = self.states(win, noise)
        h = self.mix(self.left(left) + self.right(right) + self.own(win[:, W]))
        return (self.out(cand) @ h[:, :, None])[..., 0] + self.bias(cand)[..., 0]


def group(teacher, classes, count):
    """for each side: character -> class, by what the teacher's first layer makes of the character at the three places of that side"""
    from sklearn.cluster import KMeans

    emb, first = teacher.emb.weight.detach(), teacher.net[0].weight.detach()
    seen = count > 0
    for order in ((W - 3, W - 2, W - 1), (W + 3, W + 2, W + 1)):
        x = torch.cat([emb @ first[:, at * D : (at + 1) * D].T for at in order], 1)
        km = KMeans(classes, n_init=2, random_state=0).fit(x[seen].numpy(), sample_weight=np.sqrt(count[seen]))
        yield torch.from_numpy(km.predict(x.numpy())).long()


def main():
    path, out, kind, *more = sys.argv[1:]
    epochs, classes, states = [int(x) for x in more] + [6, 64, 64][len(more) :]
    z = np.load(path)
    cand = torch.from_numpy(z["cand"]).long()
    pairs = int(cand.max()) + 1
    last = int(os.environ.get("LAST", 0))  # learn from the last n places only (words and names come after the sentences)
    win, y = z["train.win"][-last:], z["train.y"][-last:]
    keep = y >= 0
    # a place seen n times counts as sqrt(n): the rare places are what the network is for
    both, n = np.unique(np.concatenate([win[keep].astype(np.int32), y[keep, None]], 1), axis=0, return_counts=True)
    win, y, weight = torch.from_numpy(both[:, :-1]).long(), torch.from_numpy(both[:, -1]).long(), torch.from_numpy(np.sqrt(n)).float()
    own = cand[win[:, W]]
    target = (own == y[:, None]).float().argmax(1)
    ok = (own == y[:, None]).any(1)
    win, target, weight = win[ok], target[ok], weight[ok]
    net = {"float": Float, "lut": Lut}[kind](len(cand), pairs, classes, states)
    print(f"{kind}: {len(win)} different places, {sum(p.numel() for p in net.parameters())} numbers, {pairs} kanji+reading", flush=True)
    assert not TUNE - {"teach", "start", "cool"} and (kind == "lut" or not TUNE), TUNE
    if TUNE & {"teach", "start"}:
        teacher = Float(len(cand), pairs)
        teacher.load_state_dict(torch.load(os.environ["TEACHER"])["net"])
        teacher.requires_grad_(False)
    if "start" in TUNE:
        with torch.no_grad():
            for c, g in zip(net.cls, group(teacher, classes, np.bincount(win.numpy().ravel(), minlength=len(cand)))):
                c.weight += 4 * F.one_hot(g, classes)
    opt = torch.optim.Adam(net.parameters(), 3e-3)
    total = epochs * (len(win) // B + 1)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, RATE, total_steps=total, pct_start=0.15)
    first, part = 0, out + ".part"
    if os.path.exists(part):  # stopped earlier with the same settings: go on after the last whole epoch
        d = torch.load(part)
        assert d["of"] == [kind, epochs, classes, states, len(win), sorted(TUNE), RATE, B, HIDE], f"{part} is of another run: {d['of']}"
        net.load_state_dict(d["net"]), opt.load_state_dict(d["opt"]), sched.load_state_dict(d["sched"])
        torch.set_rng_state(d["rng"])
        first = d["done"]
        print(f"going on after epoch {first}", flush=True)
    for e in range(first, epochs):
        t0, run = time.time(), 0.0
        order = torch.randperm(len(win))
        noise = max(0.0, 0.5 * (1 - e / max(1, epochs - 2)))
        w_all = win
        for k in range(0, len(win), B):
            at = order[k : k + B]
            x = w_all[at]
            if e < epochs:  # a neighbour is hidden now and then, as an unknown character
                x = torch.where((torch.rand(x.shape) < HIDE) & (torch.arange(2 * W + 1) != W) & (x > 0), 1, x)
            c = cand[x[:, W]]
            if "cool" in TUNE:
                done = (e * (len(win) // B + 1) + k // B) / total
                HEAT.update(tau=0.3**done, soft=done < 0.5)
            logits = net(x, c.clamp(min=0), noise if kind == "lut" else 0).masked_fill(c < 0, -1e9)
            loss = (F.cross_entropy(logits, target[at], reduction="none") * weight[at]).sum() / weight[at].sum()
            if "teach" in TUNE:
                goal = F.softmax(teacher(x, c.clamp(min=0)).masked_fill(c < 0, -1e9) / 2, -1)
                like = -(goal * F.log_softmax(logits / 2, -1).masked_fill(c < 0, 0)).sum(-1) * 4
                loss = (loss + (like * weight[at]).sum() / weight[at].sum()) / 2
            opt.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sched.step()
            run += float(loss.detach())
        print(f"epoch {e + 1} ({time.time() - t0:.0f}s) loss {run / (len(win) // B + 1):.3f}", flush=True)
        torch.save({"of": [kind, epochs, classes, states, len(win), sorted(TUNE), RATE, B, HIDE], "done": e + 1, "net": net.state_dict(), "opt": opt.state_dict(), "sched": sched.state_dict(),
                    "rng": torch.get_rng_state()}, part + ".new")  # fmt: skip
        os.replace(part + ".new", part)
    torch.save({"net": net.state_dict(), "kind": kind, "classes": classes, "states": states}, out)
    os.remove(part)
    HEAT.update(tau=1.0, soft=False)
    report(net, z, cand)


def answers(net, win, cand):
    got, sure = [], []
    net.eval()
    with torch.no_grad():
        for k in range(0, len(win), 16384):
            x = torch.from_numpy(win[k : k + 16384]).long()
            c = cand[x[:, W]]
            p = F.softmax(net(x, c.clamp(min=0)).masked_fill(c < 0, -1e9), -1)
            s, j = p.max(-1)
            got.append(c.gather(1, j[:, None])[:, 0])
            sure.append(s)
    return torch.cat(got).numpy(), torch.cat(sure).numpy()


def report(net, z, cand):
    for name in dict.fromkeys(k.split(".")[0] for k in z.files if "." in k):
        if name == "train":
            continue
        for v, view in enumerate(("whole", "Chromium")):
            at = z[f"{name}.view"] == v
            if name.startswith("unseen") and v:
                continue
            y, rule = z[f"{name}.y"][at], z[f"{name}.rule"][at]
            got, sure = answers(net, z[f"{name}.win"][at], cand)
            y = np.where(y < 0, -9, y)
            say = lambda a: f"{np.mean(a == y):.2%} right {np.mean((a != y) & (a != -1)):.2%} wrong {np.mean(a == -1):.1%} bare"  # noqa: E731
            print(f"{name}, {view} ({len(y)}): rules {say(rule)}; network {say(got)}")
            bare = rule == -1
            print("    where the rules show nothing, network surer than t: " + "; ".join(
                f"{t}: +{((got == y) & bare & (sure > t)).sum()} right +{((got != y) & bare & (sure > t)).sum()} wrong" for t in (0.5, 0.7, 0.8, 0.9, 0.95)))  # fmt: skip
            n_rule = np.mean(rule != -1)  # the network alone, showing as many readings as the rules do
            cut = np.quantile(sure, 1 - n_rule)
            print(f"    network alone, as many shown as the rules: {say(np.where(sure > cut, got, -1))}", flush=True)


if __name__ == "__main__":
    main()
