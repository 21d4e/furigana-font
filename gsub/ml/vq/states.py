"""Around fit.py: what it learns from, and the table that comes of it.

usage: states.py contexts numbering.npz net.pt[,net.pt ...] contexts.pkl places.npz:name ...      the contexts worth telling apart, not yet joined to states
       states.py count contexts.pkl counts.npz name=places.npz:name|squeezed.npz ...              how every pair of contexts reads in the texts
       states.py table contexts.pkl counts.npz states.npz out                                     -> out.pkl, out.npz for ../common/finish.py

contexts.pkl: "contexts": {kanji: (contexts, their numbers in the networks, how often each speaks, the states of ../count-transformer: what
fit.py starts from), each a pair (left, right)}; "M", "bias": the networks' weights of the readings; the rest as in ../count-transformer/to_table.py.
counts.npz: as of ../../rule-ml/answers.py count, but with a context where a state stands there, and room for 4,096 of them on a side.
states.npz: "kanji.0", "kanji.1": the state of each context on its left and right."""

import os
import pickle
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../common"))
import contexts as C  # before numpy: it sets the number of threads
import numpy as np

BITS = 12  # of a context's number


def contexts(numbering, models, out, *specs):
    t0 = time.time()
    use = lambda k, m, b, slots, ctx, vec, often, states, D: (ctx, tuple(v.astype(np.float16) for v in vec), often, states)  # noqa: E731
    d, M, bias, done = C.every_kanji(numbering, models, specs, use)
    assert max(len(c) for v in done.values() for c in v[0]) <= 1 << BITS
    pickle.dump({"contexts": done, "M": M, "bias": bias, **d}, open(out, "wb"))
    print(f"{time.time() - t0:.0f}s: {len(done)} kanji, {sum(len(c) for v in done.values() for c in v[0]):,} contexts", flush=True)


def count(path, out, *specs):
    import answers as A

    d = pickle.load(open(path, "rb"))
    A.BASE = np.array([1 << 13, 1 << 5, 1 << BITS, 1 << BITS, 1 << 5], np.int64)
    d["table"] = {k: tuple(C.side_of(g, c, range(len(c))) for g, c in zip(d["groups"], v[0])) for k, v in d["contexts"].items()}
    A.count(d, out, list(specs))


def split_key(key):
    """a key of counts.npz -> kanji, slot of the rules, left context, right context, slot of the reading"""
    room = (1 << BITS) - 1
    return key >> (10 + 2 * BITS), key >> (5 + 2 * BITS) & 31, key >> (5 + BITS) & room, key >> 5 & room, key & 31


def table(path, counts, states, out):
    t0, d = time.time(), pickle.load(open(path, "rb"))
    given = dict(np.load(states).items())  # all at once: forked processes cannot share an open file
    M, bias, cand = d.pop("M"), d.pop("bias"), d["cand"]
    ctx = d.pop("contexts")
    order = sorted(ctx, key=lambda k: -len(ctx[k][0][0]) * len(ctx[k][0][1]))

    def one(k):
        _, vec, often, start = ctx[k]
        st = [np.unique(given.get(f"{k}.{s}", start[s]), return_inverse=True)[1].reshape(-1) for s in (0, 1)]
        size = int(st[0].max()) + 1, int(st[1].max()) + 1
        assert max(size) <= 127  # answers.py has room for no more
        slots = np.flatnonzero(cand[k] >= 0)
        return st, size, C.said(k, M[cand[k][slots]], bias[cand[k][slots]], slots, [v.astype(np.float32) for v in vec], often, st, size)

    PARTS = 64
    job = lambda n: [(k, one(k)) for k in order[n::PARTS]]  # noqa: E731
    done = dict(sorted((x for part in C.forked(job, PARTS) for x in part), key=lambda x: x[0]))
    to = np.zeros((2, len(cand), 1 << BITS), np.int64)
    for k, (st, _, _) in done.items():
        for s in (0, 1):
            to[s, k, : len(st[s])] = st[s]
    save, z = {}, np.load(counts)
    for name in [x[:-4] for x in z.files if x.endswith(".key")]:
        k, rule, a, b, y = split_key(z[name + ".key"])
        key, inv = np.unique((((k << 5 | rule) << 7 | to[0, k, a]) << 7 | to[1, k, b]) << 5 | y, return_inverse=True)
        save |= {name + ".key": key, name + ".n": np.bincount(inv, z[name + ".n"])}
    np.savez(out + ".npz", **save)
    d["table"] = {k: (*(C.side_of(g, c, x) for g, c, x in zip(d["groups"], ctx[k][0], st)), [], *size) for k, (st, size, _) in done.items()}
    d["said"] = C.joined(v[2] for v in done.values())
    pickle.dump(d, open(out + ".pkl", "wb"))
    print(f"{time.time() - t0:.0f}s: states {[sum(v[1][s] for v in done.values()) for s in (0, 1)]}, {len(d['said'][0]):,} pairs", flush=True)


if __name__ == "__main__":
    {"contexts": contexts, "count": count, "table": table}[sys.argv[1]](*sys.argv[2:])
