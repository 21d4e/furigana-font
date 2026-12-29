"""Between the networks and the font, where is accuracy lost? The networks with less and less to see, and with only the contexts of the font.
usage: where_lost.py gsub-folder numbering.npz contexts.pkl count.pt,transformer.pt dev.npz names.json words.jsonl numbers.npz      (from prototype/)
Sentences: wrong / bare; web and news: readings by people. Names, words: right / wrong / some or all bare."""

import json
import pickle
import sys
from collections import Counter, defaultdict

sys.path.insert(0, "design")
gsub, numbering, ctx, now, dev, names, common, *added = sys.argv[1:]
sys.path[:0] = [gsub + "/rule-ml", gsub + "/common", gsub + "/ml/common"]
import answers as A
import finish as F
import numpy as np
from other_text import KANA, canon, chromium_runs, hira, is_han, spoken, teacher, verdict, words

z = np.load(numbering)
cand, kana, char = z["cand"], [str(x)[1:] for x in z["kana"]], {str(c): i + 2 for i, c in enumerate(z["chars"])}
top, W = cand.shape[1], A.W
d = pickle.load(open(ctx, "rb"))


def states(d, win):
    memo, out = {}, np.full((len(win), 2), -1, np.int64)
    for n, x in enumerate(win.tolist()):
        v = d["table"].get(x[W])
        if v is not None:
            for s, key in ((0, (x[W], x[W - 1], x[W - 2])), (1, (x[W], x[W + 1], x[W + 2]))):
                y = memo.get((s, key))
                if y is None:
                    y = memo[s, key] = A.state(v[s], d["groups"][s], *key[1:])
                out[n, s] = y
    return out


def present():
    path, counts = now.split(",")
    t = pickle.load(open(path, "rb"))
    rows = F.rows_of(t, *F.decide(t, *A.read_counts(counts, F.WEIGHTS)))
    says = {k: {(a, b): j for _, a, b, j in v} for k, v in rows.items()}

    def ask(win):
        return np.array([says[k].get((a, b), says[k].get((a, -1), top)) if k in says else top for k, (a, b) in zip(win[:, W].tolist(), states(t, win).tolist())])

    return ask


def floats(path, cut):
    f = np.load(path)

    def ask(win, at):
        k, ok = win[:, W], at[:, 0] >= 0
        s = np.full((len(win), top), -1e9, np.float32)
        s[ok] = f["left"][f["first0"][k[ok]] + at[ok, 0]] + f["right"][f["first1"][k[ok]] + at[ok, 1]].astype(np.float32) + f["base"][k[ok]]
        s = np.where(cand[k] >= 0, s, -1e9)
        s -= s.max(1, keepdims=True)
        p = 1 / np.exp(s).sum(1)
        return np.where(ok & (p > cut), s.argmax(1), top)

    return ask


def whole(path):
    """as in the font: R readings, whole numbers, best so far with its lead"""
    f = dict(np.load(path))

    def ask(win, at):
        k, ok = win[:, W], at[:, 0] >= 0
        s = np.zeros((len(win), f["code0"].shape[1]), np.int64)
        s[ok] = f["code0"][f["of0"][f["first0"][k[ok]] + at[ok, 0]]].astype(np.int64) + f["code1"][f["of1"][f["first1"][k[ok]] + at[ok, 1]]]
        o = np.sort(s, 1)
        j = s.argmax(1)
        g = np.where(ok & (o[:, -1] - o[:, -2] >= f["lead"]), f["slots"][k, j], top)
        if "but" in f:
            a, b = (f[f"of{i}"][f[f"first{i}"][k] + np.maximum(at[:, i], 0)].astype(np.int64) for i in (0, 1))
            pair = (k.astype(np.int64) << 18 | a) << 18 | b
            q = np.searchsorted(f["but"], pair).clip(max=len(f["but"]) - 1)
            g = np.where(ok & (f["but"][q] == pair), f["say"][q], g)
        return g

    return ask


import torch

torch.set_num_threads(2)
from train import load as network

nets = [network(p, torch.from_numpy(cand).long()) for p in now.split(",")]
z2 = np.load(added[0])
V, M, bias, first = [z2["v0"], z2["v1"]], torch.from_numpy(z2["M"]), torch.from_numpy(z2["bias"]), [z2["first0"], z2["first1"]]
seen = [set(), set()]  # kanji + nearest character that has a context of its own
for k, v in d["table"].items():
    for i in (0, 1):
        seen[i] |= {(k, x) for x in v[i]["x1"]} | {(k, x[0]) for x in v[i]["x2"]}


def cut(s, k, c=0.75):
    p, j = torch.softmax(s.masked_fill(torch.from_numpy(cand[k]) < 0, -1e9), -1).max(-1)
    return np.where(p.numpy() > c, j.numpy(), top)


def direct(far):
    """the networks, seeing `far` characters a side"""

    def ask(win, at):
        w = win.astype(np.int64).copy()
        for i in range(2 * W + 1):
            if abs(i - W) > far:
                w[:, i] = (w[:, i] > 0) & (w[:, W + (far if i > W else -far)] > 0)
        out = []
        with torch.no_grad():
            for i in range(0, len(w), 8192):
                x = torch.from_numpy(w[i : i + 8192])
                out.append(cut(sum(n(x) for n in nets) / len(nets), w[i : i + 8192, W]))
        return np.concatenate(out)

    return ask


def contexts(win, at):
    """the networks' numbers of the contexts the font tells apart"""
    k, ok, out = win[:, W], at[:, 0] >= 0, []
    slot = torch.from_numpy(np.maximum(cand, 0)).long()
    for i in range(0, len(k), 8192):
        q, a = k[i : i + 8192], np.maximum(at[i : i + 8192], 0)
        h = torch.relu(torch.from_numpy(V[0][first[0][q] + a[:, 0]].astype(np.float32) + V[1][first[1][q] + a[:, 1]].astype(np.float32)))
        s = torch.einsum("bk,brk->br", h, M[slot[q]]) + bias[slot[q]]
        out.append(cut(s, q))
    return np.where(ok, np.concatenate(out), top)


models = {"net, 4 a side": direct(4), "net, 2 a side": direct(2), "net, 1 a side": direct(1), "net, font contexts": contexts}

total = defaultdict(list)
show = defaultdict(dict)
for name in ("cc", "wiki", "tatoeba"):
    win, y, _, view = A.read_places(f"{dev}:{name}")
    at = states(d, win)
    for m, ask in models.items():
        g = ask(win, at)
        for v in (0, 1):
            q = view == v
            total[m].append((np.mean((g[q] != y[q]) & (g[q] != top)), np.mean(g[q] == top)))
for m, x in total.items():
    w, b = np.mean(x, 0)
    show[m]["dev"] = f"{w:.2%} / {b:.2%} ({w + b / 4:.3%})"


def read(texts):
    """-> {model: [readings of each text, one for each character]}"""
    place, wins = [], []
    for n, t in enumerate(texts):
        for i, c in enumerate(t):
            if is_han(c) and c in char and cand[char[c], 0] >= 0:
                place.append((n, i))
                wins.append([char.get(t[j], 1) if 0 <= j < len(t) else 0 for j in range(i - W, i + W + 1)])
    win = np.array(wins)
    at, out = states(d, win), {}
    for m, ask in models.items():
        r = [["?" if is_han(c) else None for c in t] for t in texts]
        for (n, i), k, j in zip(place, win[:, W].tolist(), ask(win, at).tolist()):
            if j != top:
                r[n][i] = kana[cand[k, j]]
        out[m] = r
    return out


for part, folder in (("web", "build/web"), ("news", "build/genre/news-gsd")):
    texts, want = [], []
    for g, toks in teacher(folder):
        if toks is None:
            continue
        t, one = g["t"], []
        for a, b, gold, _ in words(g["g"], toks):
            s = t[a:b]
            if any(map(is_han, s)) and all(is_han(c) or KANA.fullmatch(hira(c)) for c in s) and gold and all(map(KANA.fullmatch, map(hira, gold))):
                one.append((a, b, gold))
        texts.append(t)
        want.append(one)
    for view, cuts in (("line", [[(0, len(t))] for t in texts]), ("Chromium", [chromium_runs(t) for t in texts])):
        for m, v in read([t[a:b] for t, c in zip(texts, cuts) for a, b in c]).items():
            v = iter(v)
            r = [[x for _ in c for x in next(v)] for c in cuts]
            c = Counter(verdict(spoken(t, x, a, b), gold) for t, x, w in zip(texts, r, want) for a, b, gold in w)
            show[m][f"{part}, {view}"] = f"{c['wrong'] / c.total():.2%} / {c['bare'] / c.total():.2%}"
rows = [(n, g, "places" if "place" in k else "other names") for n, g, k in json.load(open(names))[13000:]]
rows += [(x["t"], x["gold"], "words") for x in map(json.loads, open(common, encoding="utf-8")) if x["same"] and x["common"] and all(map(is_han, x["t"]))]
for m, r in read([x[0] for x in rows]).items():
    c = defaultdict(Counter)
    for (t, gold, kind), x in zip(rows, r):
        v = spoken(t, ["?" if a is None else a for a in x], 0, len(t))
        c[kind]["bare" if v is None else "right" if canon(v) in {canon(g) for g in gold} else "wrong"] += 1
    for kind, n in c.items():
        show[m][kind] = " / ".join(f"{n[x] / n.total():.1%}" for x in ("right", "wrong", "bare"))
n = Counter()
for t, _, kind in rows:
    for i, c in enumerate(t):
        if is_han(c) and char.get(c) in d["table"]:
            for q, j in ((0, i - 1), (1, i + 1)):
                if 0 <= j < len(t):
                    n[kind, (char[c], char.get(t[j], 1)) in seen[q]] += 1
print("neighbours with a context of their own:", {k: f"{n[k, True] / (n[k, True] + n[k, False]):.0%}" for k in sorted({k for k, _ in n})})
for m, x in show.items():
    print(m)
    for a, b in x.items():
        print(f"   {a:16} {b}")
