"""Hard attention (discrete.py) as tables: for each kanji, the character each head takes -> a state; the two states -> a reading.

usage: tables.py places-folder discrete.pkl out        (writes out.pkl, and out.json as gsub/rule-ml/correct.py reads it, but without the contexts)

Works like gsub/ml/to_table.py and finish.py, which it uses; a context is here not what stands next to the kanji but what a head has taken.
State of the left cell: from the character head 1 takes, and whether anything stands on the left. Right cell: head 2, and the right."""

import json
import os
import pickle
import sys
import time

os.environ["OMP_NUM_THREADS"] = os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np
from attention import ML, Attention, W, kmeans

G = ML + "/.."
sys.path[:0] = [G + "/rule-ml", G + "/common", G + "/ml"]
import answers as A
import finish as F
import table as T
from forked import forked
from rules import BARE as NO_RUBY

ROW, OTHERS, GROUPS, SURE, FAIR = float(os.environ.get("ROW", 1)), 12, 64, 0.75, 0.5
T.MAXS = 120
SETS = {"texts": ("tatoeba", "wiki", "cc", "novels", "newcc", "newwiki"), "words": ("words", "names", "real", "han")}
E = None  # says of the edges


def log_chance(M, bias, V, ev, O, eo, s):
    """rows V (edge flags ev) of side s with rows O of the other"""
    e = ev[:, None] * (1 + s) + eo[None] * (2 - s)
    x = np.maximum(V[:, None] + O[None] + E[e], 0) @ M.T + bias
    x -= x.max(-1, keepdims=True)
    return x - np.log(np.exp(x).sum(-1, keepdims=True))


def keep_rows(M, bias, codes, e, n, V, O, eo, share, g, s):
    """-> [(level, group or code, flag)], their numbers, how often each speaks"""
    w = np.sqrt(n.astype(np.float32))
    p = (np.exp(log_chance(M, bias, V, e, O, eo, s)) * share[None, :, None] * w[:, None, None]).reshape(len(V), -1)
    now, speaks, level, held = np.zeros_like(p), np.zeros(len(V), np.int64), np.zeros(len(V), np.int64), []
    for lv, key in enumerate((e, g[codes] * 2 + e, codes * 2 + e)):
        u, first, of = np.unique(key, return_index=True, return_inverse=True)
        mass = np.bincount(of, w)
        mean = (np.stack([np.bincount(of, w * V[:, j]) for j in range(V.shape[1])], 1) / mass[:, None]).astype(np.float32)
        q = log_chance(M, bias, mean, e[first], O, eo, s).reshape(len(u), -1)
        keep = np.ones(len(u), bool) if lv == 0 else np.bincount(of, ((q[of] - now) * p).sum(1)) > ROW
        if lv == 1:
            keep &= g[codes[first]] >= 0
        if lv == 2:
            keep |= codes[first] == 0  # nothing stands there: its own state
        num = np.cumsum(keep) - 1
        held.append((mean[keep], first[keep]))
        m = keep[of]
        now[m], level[m], speaks[m] = q[of[m]], lv, num[of[m]]
    ctx, vec, flag, often = [], [], [], []
    for lv, (mean, first) in enumerate(held):
        m = level == lv
        often.append(np.bincount(speaks[m], n[m], minlength=len(mean)))
        vec.append(mean), flag.append(e[first])
        ctx += [(lv, int(x), int(f)) for x, f in zip((first * 0, g[codes[first]], codes[first])[lv], e[first])]
    return ctx, np.concatenate(vec), np.concatenate(flag), np.concatenate(often).astype(np.float32)


def side_of(ctx, states):
    levels = [{}, {}, {}]
    for (lv, c, f), x in zip(ctx, states):
        levels[lv].setdefault(c, [None, None])[f] = int(x)
    own = levels[0].get(0, [0, 0])
    own = tuple(next((x for x in (own[f], own[1 - f]) if x is not None), 0) for f in (0, 1))
    return {"own": own, "g1": levels[1], "x1": levels[2], "g2": {}, "x2": {}}


def fill(side, g):
    """an entry without a state for one flag says what a shorter context says"""
    side["g1"] = {h: tuple(side["own"][f] if x is None else x for f, x in enumerate(v)) for h, v in side["g1"].items()}
    side["x1"] = {c: tuple(side["g1"].get(int(g[c]), side["own"])[f] if x is None else x for f, x in enumerate(v)) for c, v in side["x1"].items()}
    return side


def look(side, g, c, f):
    v = side["x1"].get(c)
    if v is None:
        v = side["g1"].get(int(g[c]), side["own"])
    return v[f]


ATT = None


def states(d, win):
    """in place of answers.states"""
    code = ATT(win)
    e = code[:, -1] - (ATT.codes - 4)
    out = np.full((len(win), 2), -1, np.int16)
    for s in (0, 1):
        key = (win[:, W].astype(np.int64) * ATT.codes + code[:, s]) * 2 + (e >> s & 1)
        u, inv = np.unique(key, return_inverse=True)
        say = np.array([look(d["table"][k][s], d["groups"][s], int(x // 2 % ATT.codes), int(x & 1)) if (k := int(x // 2 // ATT.codes)) in d["table"] else -1 for x in u], np.int16)
        out[:, s] = say[inv]
    return out


def shorter(sides, groups):
    out = []
    for t, g in zip(sides, groups):
        g1 = {h: x for h, x in t["g1"].items() if x != t["own"]}
        x1 = {c: x for c, x in t["x1"].items() if x != g1.get(int(g[c]), t["own"])}
        out.append({"own": t["own"], "g1": g1, "x1": x1, "g2": {}, "x2": {}})
    return out


A.states, F.shorter = states, shorter


def main(folder, path, out):
    global E, ATT
    t0, z = time.time(), np.load(folder + "/numbering.npz")
    d0 = pickle.load(open(path, "rb"))
    ATT = Attention(d0)
    cand, kana = z["cand"], [str(x)[1:] for x in z["kana"]]
    M, bias, says = d0["out"], d0["bias"], d0["says"]
    E = says[-4:]
    keys = [[], []]
    for file, names in SETS.items():
        f = np.load(f"{folder}/{file}.npz")
        for name in names:
            w = f[name + ".win"]
            w = w[cand[w[:, W], 0] >= 0]
            c = ATT(w)
            e = c[:, -1] - (ATT.codes - 4)
            for s in (0, 1):
                keys[s].append(np.unique((w[:, W].astype(np.int64) << 32) | (c[:, s].astype(np.int64) << 1) | (e >> s & 1), return_counts=True))
    sides, groups = [], []
    for s in (0, 1):
        k, inv = np.unique(np.concatenate([k for k, _ in keys[s]]), return_inverse=True)
        n = np.bincount(inv, np.concatenate([n for _, n in keys[s]]))
        code = (k >> 1) & ((1 << 31) - 1)
        sides.append((k >> 32, code, k & 1, n))
        seen, g = np.bincount(code, n, ATT.codes), np.full(ATT.codes, -1)
        for j in (0, 1):  # groups of the characters next to the kanji, left ones and right ones apart
            use = np.flatnonzero(seen[j * len(cand) : (j + 1) * len(cand)]) + j * len(cand)
            use = use[use > 0]
            g[use] = kmeans(says[use].astype(np.float64), np.sqrt(seen[use]), GROUPS)[0] + j * GROUPS
            rest = np.arange(j * len(cand) + 1, (j + 1) * len(cand))
            g[rest[g[rest] < 0]] = g[use[seen[use].argmax()]] if len(use) else 0
        groups.append(g)
    at = [dict(zip(*(x.tolist() for x in np.unique(r[0], return_index=True)))) for r in sides]
    end = [dict(zip(a, [*list(a.values())[1:], len(r[0])])) for a, r in zip(at, sides)]
    order = sorted(set(at[0]), key=lambda k: -(end[0][k] - at[0][k]) * (end[1][k] - at[1][k]))
    print(f"{time.time() - t0:.0f}s, {[len(r[0]) for r in sides]} contexts met", flush=True)

    def one(k):
        slots = np.flatnonzero(cand[k] >= 0)
        m, b = M[cand[k][slots]], bias[cand[k][slots]]
        rows = [[x[at[s][k] : end[s][k]] for x in sides[s][1:]] for s in (0, 1)]
        V = [says[r[0]] for r in rows]
        kept = []
        for s in (0, 1):
            o = np.argsort(-rows[1 - s][2], kind="stable")[:OTHERS]
            share = np.sqrt(rows[1 - s][2][o].astype(np.float32))
            kept.append(keep_rows(m, b, *rows[s], V[s], V[1 - s][o], rows[1 - s][1][o], share / share.sum(), groups[s], s))
        (cl, P, ep, wl), (cr, B, eb, wr) = kept
        chance = np.concatenate([np.exp(log_chance(m, b, P[a : a + 64], ep[a : a + 64], B, eb, 0)) for a in range(0, len(P), 64)]).astype(np.float32)
        j, v = chance.argmax(-1), chance.max(-1)
        D = np.where(v > SURE, slots[j], np.where(v > FAIR, slots[j] + 32, T.KEEP)).astype(np.int8)
        if (D == T.KEEP).all():
            return None
        often = rows[0][2].sum()
        wl, wr = np.maximum(wl, 0.1), np.maximum(wr, 0.1)
        wl, wr = wl / wl.sum() * often, wr / wr.sum()
        left, stand = T.merge(D, wl, wr)
        right, _ = T.merge(D[stand].T, wr * often, np.bincount(left, wl) / often)
        size = int(left.max()) + 1, int(right.max()) + 1
        sm = np.stack([np.stack([np.bincount(right, wr * np.bincount(np.arange(len(right)), chance[a, :, r]), size[1]) for r in range(len(slots))], 1) for a in range(len(P))])
        mean = np.zeros((*size, len(slots)))
        np.add.at(mean, left, sm * wl[:, None, None])
        weight = np.outer(np.bincount(left, wl, size[0]), np.bincount(right, wr, size[1]))
        mean /= np.maximum(weight, 1e-9)[:, :, None]
        j, v = mean.argmax(-1), mean.max(-1)
        x, y = np.nonzero((v > FAIR) & (weight > 0) | (weight > 0.1))
        said = np.stack([np.full(len(x), k), x, y, slots[j[x, y]]], 1).astype(np.int32), v[x, y], weight[x, y]
        return (*(fill(side_of(c, st), g) for c, st, g in zip((cl, cr), (left, right), groups)), [], *size), said

    PARTS = 64
    job = lambda n: [(k, v) for k in order[n::PARTS] if (v := one(k))]  # noqa: E731
    done = sorted((x for part in forked(job, PARTS) for x in part), key=lambda x: x[0])
    d = {"table": {k: v for k, (v, _) in done}, "cand": cand, "kana": kana, "chars": [str(x) for x in z["chars"]], "groups": groups,
         "said": [np.concatenate([said[i] for _, (_, said) in done]) for i in range(3)]}  # fmt: skip
    print(f"{time.time() - t0:.0f}s: {len(d['table'])} kanji, {len(d['said'][0]):,} pairs of states", flush=True)
    specs = [f"{n}={folder}/{file}.npz:{n}" for file, names in SETS.items() for n in names]
    A.count(d, out + "-counts.npz", specs)
    with np.load(out + "-counts.npz") as c:
        rows = F.rows_of(d, *F.decide(d, {k: c[k] for k in c.files}))
    del d["said"]
    d["table"] = {k: F.tidy((v[0], v[1], rows[k]), groups) for k, v in d["table"].items() if k in rows}
    A.quiet(d, [f"{folder}/texts.npz:newcc"])
    F.score(d, [f"{n}={folder}/dev.npz:{n}" for n in ("cc", "wiki", "tatoeba")])
    print(f"{len(d['table'])} kanji, {sum(len(v[s][p]) for v in d['table'].values() for s in (0, 1) for p in ('g1', 'x1')):,} contexts, {sum(len(v[2]) for v in d['table'].values()):,} answers; {time.time() - t0:.0f}s")
    top, ch = cand.shape[1], lambda i: d["chars"][i - 2]
    read = lambda k, r: NO_RUBY if r == top else kana[cand[k][r]]  # noqa: E731
    json.dump({"table": {ch(k): {"states": v[3:], "answers": [(read(k, r), a, b, read(k, j)) for r, a, b, j in v[2]]} for k, v in d["table"].items()}}, open(out + ".json", "w"), ensure_ascii=False)
    d["attention"] = {k: d0[k] for k in ("see", "FAR", "tokens", "groups", "rank", "far")}
    pickle.dump(d, open(out + ".pkl", "wb"))


if __name__ == "__main__":
    main(*sys.argv[1:])
