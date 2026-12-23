"""A network of small tables that reads a run of kanji: one state carried from the left, one from the right (net_layer.py puts it in a font).

usage: runnet.py out.npz classes states epochs texts.jsonl ...      (needs torch)
  left[p]  = STEP_L[left[p-1], class of kanji p]      from the first kanji of the run
  right[p] = STEP_R[right[p+1], class of kanji p]     from the last
  reading of kanji i = ANSWER[kanji, left[i-1], right[i+1]], with how sure the network is
Anything but a kanji ends the run. Learned from the runs of two or more kanji in the texts, as lutnet.py: hard choices from the start, so the
tables say what the network says. out.npz: chars, pairs (kanji + reading), cls (2 x chars), start/step (2 x ...), answer, sure (chars x left x
right; the last left/right index is "no kanji there").
"""

import sys
import time

import numpy as np

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
W, TOP = 4, 16


def places(paths):
    from distill import is_han, load

    for path in paths:
        for text, labels in load(path):
            a = 0
            for i in range(len(text) + 1):
                if i == len(text) or not is_han(text[i]):
                    if i - a > 1:
                        for j in range(a, i):
                            if labels[j]:
                                lo, hi = max(a, j - W), min(i, j + W + 1)
                                yield (0,) * (W - j + lo) + tuple(map(ord, text[lo:hi])) + (0,) * (W + 1 - hi + j), labels[j]
                    a = i + 1


def main():
    import torch
    from collections import Counter
    from torch import nn
    from torch.nn import functional as F
    from lutnet import hard

    out, classes, states, epochs, *paths = sys.argv[1:]
    classes, states, epochs = int(classes), int(states), int(epochs)
    torch.manual_seed(0)
    seen = Counter(places(paths))
    chars = {c: n + 2 for n, c in enumerate(sorted({c for w, _ in seen for c in w} - {0}))}  # 0 no kanji, 1 unknown
    per = {}
    for (w, r), n in seen.items():
        per.setdefault(w[W], Counter())[r] += n
    pairs, cand = [], np.full((len(chars) + 2, TOP), -1)
    for c, rs in per.items():
        for j, (r, _) in enumerate(rs.most_common(TOP)):
            cand[chars[c], j] = len(pairs)
            pairs.append(chr(c) + r)
    at = {p: n for n, p in enumerate(pairs)}
    items = [(w, at[chr(w[W]) + r], n) for (w, r), n in seen.items() if chr(w[W]) + r in at]
    win = torch.tensor([[chars.get(c, 0) for c in w] for w, _, _ in items])
    y = torch.tensor([p for _, p, _ in items])
    weight = torch.tensor([n for *_, n in items]).float().sqrt()
    cand = torch.from_numpy(cand)
    target = (cand[win[:, W]] == y[:, None]).float().argmax(1)
    N, H = len(chars) + 2, 192

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.cls = nn.ModuleList(nn.Embedding(N, classes) for _ in range(2))
            self.inc = nn.ModuleList(nn.Linear(classes, 128, bias=False) for _ in range(2))
            self.ins = nn.ModuleList(nn.Linear(states, 128, bias=False) for _ in range(2))
            self.begin = nn.Parameter(torch.zeros(2, 128))
            self.step = nn.ModuleList(nn.Sequential(nn.ReLU(), nn.Linear(128, 128), nn.ReLU(), nn.Linear(128, states)) for _ in range(2))
            self.outs = nn.ModuleList(nn.Linear(states, H, bias=False) for _ in range(2))
            self.none = nn.Parameter(torch.zeros(2, H))
            self.own = nn.Embedding(N, H)
            self.mix = nn.Sequential(nn.ReLU(), nn.Linear(H, H), nn.ReLU())
            self.out, self.bias = nn.Embedding(len(pairs), H), nn.Embedding(len(pairs), 1)
            for c in self.cls:
                nn.init.normal_(c.weight, std=0.5)

        def side(self, win, k, noise):
            s = None
            for d in range(W, 0, -1):
                c = win[:, W - d if k == 0 else W + d]
                here = (c > 0)[:, None]
                before = self.begin[k].expand(len(win), -1)
                if s is not None:
                    before = torch.where(was, self.ins[k](s), before)
                new = hard(self.step[k](self.inc[k](hard(self.cls[k](c), noise)[0]) + before), noise)[0]
                s, was = new, here
            return torch.where(was, self.outs[k](s), self.none[k])

        def score(self, h, c):
            return ((self.out(c.clamp(min=0)) @ self.mix(h)[:, :, None])[..., 0] + self.bias(c.clamp(min=0))[..., 0]).masked_fill(c < 0, -1e9)

        def forward(self, win, noise=0):
            return self.score(self.side(win, 0, noise) + self.side(win, 1, noise) + self.own(win[:, W]), cand[win[:, W]])

    net = Net()
    print(f"{len(win)} different places, {len(pairs)} kanji + reading, {classes} classes, {states} states", flush=True)
    B = 4096
    steps = len(win) // B + 1
    opt = torch.optim.Adam(net.parameters(), 3e-3)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 6e-3, total_steps=epochs * steps, pct_start=0.15)
    for e in range(epochs):
        t0, run, order = time.time(), 0.0, torch.randperm(len(win))
        noise = max(0.0, 0.5 * (1 - e / max(1, epochs - 2)))
        for k in range(0, len(win), B):
            i = order[k : k + B]
            x = win[i]
            x = torch.where((torch.rand(x.shape) < 0.03) & (torch.arange(2 * W + 1) != W) & (x > 0), 1, x)
            loss = (F.cross_entropy(net(x, noise), target[i], reduction="none") * weight[i]).sum() / weight[i].sum()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sched.step()
            run += loss.item()
        print(f"epoch {e + 1} ({time.time() - t0:.0f}s) loss {run / steps:.3f}", flush=True)
    net.eval()
    with torch.no_grad():
        cls = np.stack([c.weight.argmax(-1).numpy() for c in net.cls])
        start = np.stack([net.step[k](net.inc[k].weight.T + net.begin[k]).argmax(-1).numpy() for k in range(2)])
        step = np.stack([net.step[k](net.ins[k].weight.T[:, None] + net.inc[k].weight.T[None]).argmax(-1).numpy() for k in range(2)])
        ls, rs = (torch.cat([net.outs[k].weight.T, net.none[k][None]]) for k in range(2))
        both = (ls[:, None] + rs[None]).flatten(0, 1)
        answer = np.full((N, (states + 1) ** 2), -1, np.int32)
        sure = np.zeros((N, (states + 1) ** 2), np.float16)
        for k in range(2, N):
            if cand[k, 0] < 0:
                continue
            n = int((cand[k] >= 0).sum())
            c = cand[k, :n].expand(len(both), n)
            p, j = F.softmax(net.score(both + net.own.weight[k], c), -1).max(-1)
            answer[k], sure[k] = c.gather(1, j[:, None])[:, 0].numpy(), p.numpy()
    shape = (N, states + 1, states + 1)
    np.savez(out, chars=np.array([chr(c) for c in chars]), pairs=np.array(pairs), cls=cls, start=start, step=step, answer=answer.reshape(shape), sure=sure.reshape(shape))
    r = Tables(out)
    got = [r.read("".join(chr(c) for c in w if c), W - sum(1 for c in w[:W] if not c)) for w, _, _ in items[:3000]]
    with torch.no_grad():
        want = cand[win[:3000, W]].gather(1, net(win[:3000]).argmax(-1)[:, None])[:, 0]
    print("tables say what the network says:", np.mean([g[0] == pairs[k][1:] for g, k in zip(got, want)]))


class Tables:
    """the tables alone, on a run of kanji"""

    def __init__(self, path):
        z = np.load(path)
        self.id = {c: n + 2 for n, c in enumerate(z["chars"])}
        self.pairs, self.cls, self.start, self.step, self.answer, self.sure = (z[k] for k in ("pairs", "cls", "start", "step", "answer", "sure"))
        self.none = self.step.shape[1]

    def ends(self, run):
        """for every kanji of the run, the state left of it and the state right of it"""
        out = []
        for k, seq in enumerate((run, run[::-1])):
            s, at = None, []
            for ch in seq:
                at.append(self.none if s is None else s)
                c = self.cls[k][self.id.get(ch, 1)]
                s = int(self.start[k][c] if s is None else self.step[k][s, c])
            out.append(at if k == 0 else at[::-1])
        return list(zip(*out))

    def read(self, run, i):
        k = self.id.get(run[i], 1)
        l, r = self.ends(run)[i]
        a = self.answer[k, l, r]
        return (self.pairs[a][1:], float(self.sure[k, l, r])) if a >= 0 else (None, 0.0)


if __name__ == "__main__":
    main()
