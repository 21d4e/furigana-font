"""fallback.py's table written as defaults and exceptions, scored as the font would read it.  usage: as fallback.py; CARES="0.1 0.3 1" """
import os

import fallback as F
import numpy as np

top = F.top


def write(keys, says, often, care):
    """-> for each kanji the side that needs fewer rules: defaults of its states, exceptions"""
    m = often >= care
    k, s, w = keys[m], says[m], often[m]
    done = []
    for side in (0, 1):
        g = (k >> 19 << 8 | side) << 7 | (k >> 7 & 127 if side == 0 else k & 127)
        u, of = np.unique(g, return_inverse=True)
        n = np.bincount(of * 32 + s, minlength=len(u) * 32).reshape(-1, 32)
        full = n.argmax(1)
        differ = s != full[of]
        kanji = u >> 15
        cost = np.bincount(k[differ] >> 19, minlength=8192) + np.bincount(kanji[full != top], minlength=8192)
        done.append((u, full, k[differ], s[differ], cost))
    side = (done[1][4] < done[0][4]).astype(int)  # of each kanji
    return done, side, int(np.minimum(done[0][4], done[1][4]).sum())


def read(done, side, key):
    out = np.full(len(key), top)
    kanji = key >> 19
    for s, (u, full, ek, es, _) in enumerate(done):
        m = side[kanji] == s
        g = (kanji << 8 | s) << 7 | (key >> 7 & 127 if s == 0 else key & 127)
        i = np.searchsorted(u, g).clip(max=len(u) - 1)
        v = np.where(u[i] == g, full[i], top)
        i = np.searchsorted(ek, key).clip(max=len(ek) - 1)
        v = np.where(ek[i] == key, es[i], v)
        out[m] = v[m]
    return out


if __name__ == "__main__":
    for show, alone in ((0.75, 0.75), (0.72, 0.7)):
        keys, says, often = F.decide(3, show, alone)
        for care in map(float, os.environ.get("CARES", "0.03 0.1 0.3 1").split()):
            done, side, count = write(keys, says, often, care)
            row, cost = [], 0
            for name, key, right in F.dev:
                g = read(done, side, key)
                w, b = np.mean((g != right) & (g != top)), np.mean(g == top)
                cost += w + b / 4
                row.append(f"{name} {w:.2%} {b:.2%}")
            print(f"== above {show}, {alone}; care {care}: {count:,} rules; {'|'.join(row)}  cost {cost / 6:.3%}", flush=True)
