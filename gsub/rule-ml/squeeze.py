"""The places of places.py as different (kanji, two characters on each side, reading of the rules, right reading) with how often each was met:
all that counting needs, in a tenth of the room.  usage: squeeze.py places.npz:name out.npz"""

import os
import sys

import numpy as np
from places import W, read_places

def read_squeezed(path):
    """-> kanji, ((nearest, next) on the left, on the right), reading of the rules, right reading, how often"""
    with np.load(path) as f:
        a, b, n = f["a"], f["b"].astype(np.int64), f["n"]
    return a >> 39, ((a >> 26 & 8191, a >> 13 & 8191), (a & 8191, b >> 10)), b >> 5 & 31, b & 31, n


if __name__ == "__main__":
    win, y, rule, _ = read_places(sys.argv[1])
    a, b, c, d, e = (win[:, W + i].astype(np.int64) for i in (0, -1, -2, 1, 2))
    assert win.max() < 1 << 13 and max(y.max(), rule.max()) < 32
    key = np.stack([(a << 39) | (b << 26) | (c << 13) | d, (e << 10) | (rule << 5) | y], 1)
    key = key[np.lexsort(key.T)]
    new = np.flatnonzero(np.r_[True, (key[1:] != key[:-1]).any(1)])
    n = np.diff(np.r_[new, len(key)])
    np.savez_compressed(sys.argv[2], a=key[new, 0], b=key[new, 1].astype(np.int32), n=n.astype(np.int32))
    print(f"{len(win)} places, {len(new)} different, {os.path.getsize(sys.argv[2]) >> 20} MB")
