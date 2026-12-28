"""What discrete.py, tables.py and to_font.py share; without PyTorch."""

import os

import numpy as np

ML = os.environ.get("ML", "gsub/ml")
W = 4  # the kanji's column in the places


def kmeans(x, w, k, rounds=25):
    rng = np.random.default_rng(0)
    k = min(k, len(x))
    c = x[rng.choice(len(x), k, False, w / w.sum())].copy()
    for _ in range(rounds):
        d = (x**2).sum(1)[:, None] + (c**2).sum(1)[None] - 2 * x @ c.T
        to, far = d.argmin(1), d.min(1) * w
        n = np.bincount(to, w, k)
        c = np.stack([np.bincount(to, w * x[:, i], k) for i in range(x.shape[1])], 1) / np.maximum(n, 1e-9)[:, None]
        for j in np.flatnonzero(n == 0):
            c[j] = x[far.argmax()]
            far[far.argmax()] = 0
    return ((x**2).sum(1)[:, None] + (c**2).sum(1)[None] - 2 * x @ c.T).argmin(1), c.astype(np.float32)


class Attention:
    """win -> codes, (places, heads)"""

    def __init__(self, d):
        self.__dict__.update(d)
        self.places = [W - 1 - j for j in range(self.see)] + [W + 1 + j for j in range(self.see)]
        n, P = len(self.tokens), 2 * self.see
        self.code = np.zeros((P, n), np.int64)  # place, character -> code; 0: nothing
        for p in range(P):
            side, dist = divmod(p, self.see)
            self.code[p] = side * n + np.arange(n) if dist == 0 else 2 * n + (side * (self.see - 1) + dist - 1) * self.FAR + self.far[p]
        self.code[:, 0] = 0
        self.codes = 2 * n + 2 * (self.see - 1) * self.FAR + 4  # + the edges
        self.r = self.rank.reshape(-1)

    def __call__(self, win):
        out = np.zeros((len(win), len(self.rank) + 1), np.int32)  # the last: what stands beside it at all
        for i in range(0, len(win), 200000):
            w = win[i : i + 200000].astype(np.int64)
            near = w[:, self.places]
            tok = self.tokens[near]
            H, EE, GG, P, TT = self.rank.shape
            edge = (near[:, 0] > 0) + 2 * (near[:, self.see] > 0)
            for h in range(H):
                r = self.r[(((h * EE + edge) * GG + self.groups[h][w[:, W]])[:, None] * P + np.arange(P)) * TT + tok]
                r = np.where(near > 0, r, 1 << 30)
                j = r.argmin(1)
                out[i : i + 200000, h] = np.where(near.any(1), self.code[j, near[np.arange(len(w)), j]], 0)
            out[i : i + 200000, H] = self.codes - 4 + edge
        return out
