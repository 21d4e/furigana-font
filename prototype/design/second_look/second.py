"""The second look: once every kanji has its first answer, the answers of the kanji beside it have a say too.

Scores for each reading of a kanji are added up from tables:
  first  the best reading of the first pass gets points for how far it led (five numbers, the same for all kanji)
  own    the same for each kanji and reading
  left, right    which kanji stands beside it, as what it was read, and whether that was shown
  lchar, rchar   the same with the neighbour's character instead of its reading: to see what the readings are worth
  tail, head     the same with only the last kana of the left reading, the first of the right one: for pairs of kanji never met
usage: second.py learn gsub-folder first.pkl out.npz terms [epochs] -- places.npz:name=weight ...      terms: some of own,left,right,tail,head
"""

import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from first import W, First

SURE = 3


def facts(F, win):
    """-> kanji, best, lead, shown; for each side: reading of the neighbour (0: no kanji beside, else its number + 1), whether it is shown"""
    own, beside = F.ask(win), []
    for at in (W - 1, W + 1):
        j, lead, _ = F.ask(win, at)
        n = win[:, at].astype(np.int64)
        r = np.where(j < F.top, F.cand[n, np.minimum(j, F.top - 1)] + 1, 0)
        beside.append((r, lead >= SURE, n))
    return win[:, W].astype(np.int64), own, beside


def sounds(F):
    """reading -> number of its last kana, of its first one"""
    r = ["", *(str(x).split("/")[0] for x in F.kana)]
    n = {c: i + 1 for i, c in enumerate(sorted({c for x in r for c in x}))}
    return np.array([n.get(x[-1:], 0) for x in r]), np.array([n.get(x[:1], 0) for x in r])


def keys(F, fact, ends):
    k, (best, lead, _), (left, right) = fact
    out = {"own": k * 125 + best * 5 + lead}
    for name, (r, sure, char), end in (("left", left, None), ("right", right, None), ("tail", left, ends[0]), ("head", right, ends[1])):
        x = r if end is None else end[r]
        out[{"left": "lchar", "right": "rchar"}.get(name, "-")] = np.where(r > 0, (k << 17 | char << 1) + 1, 0)
        out[name] = np.where(r > 0, (k << 17 | x << 1 | sure) + 1, 0)
    return out


class Second:
    def __init__(self, F, path):
        self.F, self.ends, z = F, sounds(F), np.load(path)
        self.t = {n: (z[n + ".key"], z[n + ".score"].astype(np.float32)) for n in z["terms"].tolist()}
        self.lead = z["lead"]

    def chance(self, fact):
        """-> chance of each reading; whether anything is known of the neighbours"""
        F, k, (best, lead, _) = self.F, fact[0], fact[1]
        s, key, any_known = np.zeros((len(k), F.top + 1), np.float32), keys(F, fact, self.ends), np.zeros(len(k), bool)
        if list(self.t) == ["own"]:
            any_known = (fact[2][0][0] > 0) | (fact[2][1][0] > 0)
        s[np.arange(len(k)), best] = self.lead[lead]
        s = s[:, : F.top]
        for n, (u, v) in self.t.items():
            at = np.searchsorted(u, key[n]).clip(max=len(u) - 1)
            hit = (u[at] == key[n]) & (key[n] > 0)
            s += v[at] * hit[:, None]
            if n != "own":
                any_known |= hit
        s = np.where(F.cand[k] >= 0, s, -1e9)
        s -= s.max(1, keepdims=True)
        p = np.exp(s)
        return p / p.sum(1, keepdims=True), any_known

    def ask(self, fact, cut=0.75):
        (p, any_known), show = self.chance(fact), fact[1][2]
        return np.where(any_known, np.where(p.max(1) > cut, p.argmax(1), self.F.top), show)


def learn(gsub, first, out, terms, *rest):
    import torch

    i = rest.index("--")
    EPOCHS, specs, t0 = int(rest[0]) if i else 6, rest[i + 1 :], time.time()
    RATE, SHRINK, LEAST, POWER = (float(os.environ.get(a, b)) for a, b in (("RATE", 0.1), ("SHRINK", 0.01), ("LEAST", 2), ("POWER", 0.5)))
    torch.manual_seed(0), torch.set_num_threads(int(os.environ.get("THREADS", 4)))
    say = lambda *x: print(f"{time.time() - t0:.0f}s:", *x, flush=True)  # noqa: E731
    F, terms = First(first, gsub), terms.split(",")
    ends, cols, ys, ws = sounds(F), [], [], []
    for s in specs:
        path, weight = s.rsplit("=", 1)
        win, y, *_ = F.A.read_places(path)
        ok = F.has[win[:, W]]
        if os.environ.get("SHARE"):  # only so many of 4 parts of the places: what would more text bring?
            ok &= np.arange(len(ok)) // 1000 % 4 < int(os.environ["SHARE"])
        fact = facts(F, win[ok].astype(np.int64))
        k = keys(F, fact, ends)
        use = (fact[2][0][0] > 0) | (fact[2][1][0] > 0) if os.environ.get("BESIDE", "1") == "1" else np.ones(len(fact[0]), bool)
        cols.append(np.stack([fact[0], *(k[n] for n in terms), *fact[1][:2]], 1)[use])
        ys.append(y[ok][use]), ws.append(np.full(use.sum(), float(weight), np.float32))
        say(path.rsplit("/", 1)[-1], f"{use.sum():,} places, first pass wrong {np.mean((fact[1][2] != y[ok])[use] & (fact[1][2] < F.top)[use]):.2%}, none {np.mean(fact[1][2][use] == F.top):.2%}")
    x, y, w = map(np.concatenate, (cols, ys, ws))
    o = np.lexsort((*x.T, y))
    x, y, w = x[o], y[o], w[o]
    new = np.flatnonzero(np.r_[True, (x[1:] != x[:-1]).any(1) | (y[1:] != y[:-1])])
    w = np.add.reduceat(w, new)
    x, y = x[new], y[new]
    say(f"{len(y):,} different places")
    u, at = {}, {}
    for j, n in enumerate(terms):
        v, of = np.unique(x[:, 1 + j], return_inverse=True)
        keep = (np.bincount(of, w) >= LEAST) & (v > 0)
        num = np.where(keep, np.cumsum(keep), 0)
        u[n], at[n] = v[keep], torch.from_numpy(num[of])
    say("rows of scores:", {n: len(v) for n, v in u.items()})
    P = {n: torch.zeros(len(v) + 1, F.top, requires_grad=True) for n, v in u.items()}
    lead = torch.tensor([0.5, 1.0, 1.5, 3.0, 4.0], requires_grad=True)
    best, led = (torch.from_numpy(v) for v in (x[:, 1 + len(terms)], x[:, 2 + len(terms)]))
    opt = torch.optim.Adam([*P.values(), lead], lr=RATE, betas=(0.9, 0.99))
    have, k, y, w = torch.from_numpy(F.cand >= 0), torch.from_numpy(x[:, 0]), torch.from_numpy(y), torch.from_numpy(w**POWER)
    steps, done = EPOCHS * (len(y) // 65536 + 1), 0
    for e in range(EPOCHS):
        total = mass = 0
        for i in torch.randperm(len(y)).split(65536):
            for g in opt.param_groups:
                g["lr"] = RATE * max(0.02, 1 - done / steps)
            rows = {n: P[n][at[n][i]] for n in terms}
            s = sum(rows.values())
            one = torch.zeros(len(i), F.top + 1).scatter(1, best[i][:, None], lead[led[i]][:, None])[:, : F.top]
            s = (s + one).masked_fill(~have[k[i]], -1e9)
            loss = torch.nn.functional.cross_entropy(s, y[i], reduction="none")
            off = sum(v.square().sum(1) for v in rows.values())
            opt.zero_grad(set_to_none=True)
            ((loss * w[i]).sum() / w[i].sum() + SHRINK * off.mean()).backward()
            for p in P.values():
                p.grad[0] = 0
            opt.step()
            done += 1
            total, mass = total + (loss * w[i]).sum().item(), mass + w[i].sum().item()
        say(f"epoch {e + 1}: {total / mass:.4f}")
    say("points for the lead", [round(v, 2) for v in lead.tolist()])
    np.savez(out, terms=np.array(terms), lead=lead.detach().numpy(), **{n + ".key": v for n, v in u.items()}, **{n + ".score": P[n].detach().numpy()[1:].astype(np.float16) for n in terms})


if __name__ == "__main__":
    {"learn": learn}[sys.argv[1]](*sys.argv[2:])
