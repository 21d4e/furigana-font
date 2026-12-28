"""places written with one numbering -> the same places in another"""
import sys
import numpy as np
a, b, src, out = sys.argv[1:]
A, B = np.load(a), np.load(b)
nb = {str(c): i + 2 for i, c in enumerate(B["chars"])}
to = np.array([0, 1] + [nb.get(str(c), 1) for c in A["chars"]], np.uint16)
ta, tb = A["cand"].shape[1], B["cand"].shape[1]
slot = np.full((len(to), ta + 2), -1, np.int8)
lost = 0
for i in range(2, len(to)):
    if A["cand"][i, 0] < 0: continue
    j = to[i]
    want = {str(B["kana"][p])[1:]: s for s, p in enumerate(B["cand"][j]) if p >= 0} if j > 1 else {}
    for s, p in enumerate(A["cand"][i]):
        if p >= 0:
            x = want.get(str(A["kana"][p])[1:], -1); slot[i, s] = x; lost += x < 0
print("chars", len(A["chars"]), len(B["chars"]), "missing", int((to[2:] == 1).sum()), "top", ta, tb, "readings lost", lost)
f, save = np.load(src), {}
for k in f.files:
    n, col = k.rsplit(".", 1)
    v = f[k]
    if col == "win": save[k] = to[v]
    elif col == "view": save[k] = v
    else:
        own = f[n + ".win"][:, 4]; v = v.astype(int)
        if col == "y": save[k] = np.where(v < 0, -1, slot[own, np.maximum(v, 0)]).astype(f[k].dtype)
        else:
            r = np.where(v < ta, slot[own, np.minimum(v, ta - 1)], v - ta + tb)
            save[k] = np.where(r < 0, tb + 1, r).astype(f[k].dtype)
np.savez(out, **save)
for n in sorted({k.rsplit(".",1)[0] for k in f.files}):
    r, y = save[n+".rule"], save[n+".y"]; r0, y0 = f[n+".rule"], f[n+".y"]
    print(n, len(y), f"rule right {np.mean(r==y):.4%} was {np.mean(r0==y0):.4%}; no slot {np.mean(y<0):.3%} was {np.mean(y0<0):.3%}")
