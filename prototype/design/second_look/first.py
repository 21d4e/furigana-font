"""What the adding font (gsub/ml/adding) says of every kanji, reckoned from its table: the best reading, how far it leads, and what is shown."""

import pickle
import sys

import numpy as np

W = 4


class First:
    def __init__(self, path, gsub):
        sys.path[:0] = [p for p in (gsub + "/rule-ml", gsub + "/common", gsub + "/ml/common") if p not in sys.path]
        import answers as A

        self.A, f = A, pickle.load(open(path, "rb"))
        self.f, self.d = f, f["contexts"]
        self.cand, self.kana, self.top = self.d["cand"], self.d["kana"], self.d["cand"].shape[1]
        self.char = {c: i + 2 for i, c in enumerate(self.d["chars"])}
        self.has = np.zeros(len(self.cand), bool)
        self.has[list(self.d["table"])] = True

    def vectors(self, s, k, a, b):
        """-> number of the vector of side s, for kanji k with a beside it and b beyond"""
        key = k.astype(np.int64) << 26 | a.astype(np.int64) << 13 | b
        u, of = np.unique(key, return_inverse=True)
        t, g, st = self.d["table"], self.d["groups"][s], self.A.state
        one = [st(t[x >> 26][s], g, x >> 13 & 8191, x & 8191) if x >> 26 in t else 0 for x in u.tolist()]
        return self.f[f"of{s}"][self.f[f"first{s}"][u >> 26] + np.array(one)][of]

    def ask(self, win, at=W):
        """win: rows of characters; at: the column to read -> best slot, lead (0..lead; + 1 more: written down as an exception), slot shown (top: none)"""
        k = win[:, at].astype(np.int64)
        ok, f = self.has[k], self.f
        n = len(k)
        best, lead, show = np.full(n, self.top), np.zeros(n, int), np.full(n, self.top)
        i = np.flatnonzero(ok)
        q = win[i]
        k = k[i]
        a, b = self.vectors(0, k, q[:, at - 1], q[:, at - 2]).astype(np.int64), self.vectors(1, k, q[:, at + 1], q[:, at + 2]).astype(np.int64)
        s = f["code0"][a].astype(np.int16) + f["code1"][b]
        j = s.argmax(1)
        o = np.sort(s, 1)
        L = int(f["lead"])
        le = np.minimum(o[:, -1] - o[:, -2], L)
        j = f["slots"][k, j]
        sh = np.where(le >= L, j, self.top)
        pair = (k << 18 | a) << 18 | b
        p = np.searchsorted(f["but"], pair).clip(max=len(f["but"]) - 1)
        hit = f["but"][p] == pair
        sh = np.where(hit, f["say"][p], sh)
        j = np.where(hit & (sh < self.top), sh, j)
        le = np.where(hit & (sh < self.top), L + 1, np.where(hit, np.minimum(le, L - 1), le))
        best[i], lead[i], show[i] = j, le, sh
        return best, lead, show

    def windows(self, texts):
        """-> [(text, place)], rows of characters, for every kanji of the texts that has a table"""
        at, wins = [], []
        for n, t in enumerate(texts):
            x = [0] * W + [self.char.get(c, 1) for c in t] + [0] * W
            for i in range(len(t)):
                if self.has[x[i + W]]:
                    at.append((n, i))
                    wins.append(x[i : i + 2 * W + 1])
        return at, np.array(wins, np.int64)
