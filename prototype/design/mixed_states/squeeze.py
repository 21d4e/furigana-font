"""The places of places.py as different (kanji, two characters on each side, reading of the rules, right reading) with how often each was met:
all that counting needs, in a tenth of the room.  usage: squeeze.py places.npz:name out.npz      GSUB: the folder gsub"""

import os
import sys

sys.path[:0] = [os.environ.get("GSUB", "gsub") + "/" + x for x in ("rule-ml", "common")]
import numpy as np
from places import W, read_places

win, y, rule, _ = read_places(sys.argv[1])
a, b, c, d, e = (win[:, W + i].astype(np.int64) for i in (0, -1, -2, 1, 2))
assert win.max() < 1 << 13 and max(y.max(), rule.max()) < 32
key = np.stack([(a << 39) | (b << 26) | (c << 13) | d, (e << 10) | (rule << 5) | y], 1)
o = np.lexsort(key.T)
key = key[o]
new = np.flatnonzero(np.r_[True, (key[1:] != key[:-1]).any(1)])
n = np.diff(np.r_[new, len(key)])
np.savez_compressed(sys.argv[2], a=key[new, 0], b=key[new, 1].astype(np.int32), n=n.astype(np.int32))
print(f"{len(win)} places, {len(new)} different, {os.path.getsize(sys.argv[2]) >> 20} MB")
