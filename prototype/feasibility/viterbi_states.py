"""Feasibility 1b: how many states would a GSUB state machine need to reproduce a lattice + Viterbi model exactly?

Proxy model: MeCab + IPAdic (bigram costs). Mecari scores with a wider left context, so it needs at least as much state.
At a "clean" boundary (no lattice node spans it) everything the future needs from the past is the Viterbi frontier:
the best cost per right-context id, relative to the best. Each distinct frontier is one state of an exact machine.
usage: viterbi_states.py sentences.tsv.bz2 [max_sentences]
"""
import bz2
import struct
import sys
from collections import Counter

import ipadic
import MeCab
import numpy as np

raw = open(ipadic.DICDIR + "/matrix.bin", "rb").read()
lsize, rsize = struct.unpack("<HH", raw[:4])
M = np.frombuffer(raw, dtype="<i2", offset=4).reshape(rsize, lsize).astype(np.int32)  # M[left_id_of_next, right_id_of_prev]
tagger = MeCab.Tagger(ipadic.MECAB_ARGS)
lat = MeCab.Lattice()
limit = int(sys.argv[2]) if len(sys.argv) > 2 else 20000

exact, ordinal, idset = Counter(), Counter(), Counter()
glyph_exact, glyph_idset = set(), set()  # (character before the boundary, frontier): one glyph each
boundaries = clean = single = 0
checkpoints = {1000, 2000, 5000, 10000, 20000, 50000, 100000}
since_reset, reset_gaps = 0, Counter()
n = 0
for line in bz2.open(sys.argv[1], "rt", encoding="utf-8"):
    s = line.rstrip("\n").split("\t")[-1]
    if not s:
        continue
    n += 1
    lat.set_sentence(s)
    tagger.parse(lat)
    b = s.encode()
    spanned = np.zeros(len(b) + 1, dtype=bool)
    ends = {}
    for p in range(1, len(b) + 1):
        e = lat.end_nodes(p)
        while e:
            if e.stat in (0, 1):  # normal or unknown word
                spanned[p - e.length + 1 : p] = True
                ends.setdefault(p, []).append((e.rcAttr, e.cost))
            e = e.enext
    since_reset = 0
    for p in range(1, len(b)):
        if (b[p] & 0xC0) == 0x80:
            continue  # not a character boundary
        boundaries += 1
        since_reset += 1
        if spanned[p] or p not in ends:
            continue
        clean += 1
        best = {}
        for r, c in ends[p]:
            if r not in best or c < best[r]:
                best[r] = c
        ids = np.array(sorted(best))
        cost = np.array([best[r] for r in ids])
        alive = np.unique((cost[None, :] + M[:, ids]).argmin(axis=1))  # ids that win for some next left id
        ids, cost = ids[alive], cost[alive] - cost[alive].min()
        exact[tuple(zip(ids.tolist(), cost.tolist()))] += 1
        order = np.argsort(cost, kind="stable")
        ordinal[tuple(ids[order].tolist())] += 1
        idset[tuple(ids.tolist())] += 1
        prev = s[len(b[:p].decode()) - 1]
        glyph_exact.add((prev, tuple(zip(ids.tolist(), cost.tolist()))))
        glyph_idset.add((prev, tuple(ids.tolist())))
        if len(ids) == 1:
            single += 1
            reset_gaps[min(since_reset, 30)] += 1
            since_reset = 0
    if n in checkpoints or n == limit:
        print(f"sentences={n} char boundaries={boundaries} clean={clean} "
              f"distinct frontiers: exact costs={len(exact)} ranking only={len(ordinal)} id set only={len(idset)} "
              f"single-survivor={single} glyphs needed: exact={len(glyph_exact)} id set only={len(glyph_idset)}", flush=True)  # fmt: skip
    if n >= limit:
        break
once = sum(1 for v in exact.values() if v == 1)
print(f"exact frontiers seen only once: {once} ({once / len(exact):.0%})")
sizes = Counter(len(k) for k in idset.elements())
print("frontier size histogram (surviving right ids):", dict(sorted(sizes.items())))
tot = sum(reset_gaps.values())
acc, out = 0, {}
for g in sorted(reset_gaps):
    acc += reset_gaps[g]
    out[g] = round(acc / tot, 3)
print("chars between single-survivor boundaries, cumulative share:", out)
