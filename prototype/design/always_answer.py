"""What if unsure readings were shown too, and what does each network read by itself? The networks asked directly (four characters a side, no
table), and fonts, on readings by people, on names never taught and on common words.

usage: always_answer.py gsub-folder numbering.npz count.pt transformer.pt part name=font.ttf ...      (from prototype/)
part: web | news-gsd (readings by people) | names.json (JMnedict names, [name, [readings], [kinds]]) | build/words.jsonl (common words alone)
Sentences: wrong / bare. Names and words: right / wrong / some or all bare. A cut of 0 shows the likeliest reading however unsure."""

import json
import sys
from collections import Counter, defaultdict

sys.path.insert(0, "design")
import numpy as np
import torch
from other_text import KANA, canon, chromium_runs, hira, is_han, reader, spoken, teacher, verdict, words

gsub, numbering, count, trans, part, *fonts = sys.argv[1:]
sys.path.insert(0, gsub + "/ml/common")
from train import W, load as network

torch.set_num_threads(2)
z = np.load(numbering)
cand, kana, char = z["cand"], [str(x)[1:] for x in z["kana"]], {str(c): i + 2 for i, c in enumerate(z["chars"])}
nets = {"count": network(count, torch.from_numpy(cand).long()), "transformer": network(trans, torch.from_numpy(cand).long())}
CUTS = (0.75, 0.5, 0)


def ask(texts):
    """-> {(network, cut): [readings of each text, as reader() gives them]}"""
    at, wins = [], []
    for n, t in enumerate(texts):
        for i, c in enumerate(t):
            if is_han(c) and c in char and cand[char[c], 0] >= 0:
                at.append((n, i))
                wins.append([char.get(t[j], 1) if 0 <= j < len(t) else 0 for j in range(i - W, i + W + 1)])
    w, s = torch.from_numpy(np.array(wins, np.int64)), {}
    with torch.no_grad():
        for k, net in nets.items():
            s[k] = torch.cat([net(w[i : i + 8192]) for i in range(0, len(w), 8192)])
    s["both"] = (s["count"] + s["transformer"]) / 2
    out = {}
    for k, x in s.items():
        p, j = torch.softmax(x, -1).max(-1)
        said = [kana[q] for q in cand[w[:, W].numpy(), j.numpy()]]
        for cut in CUTS:
            r = [["?" if is_han(c) else None for c in t] for t in texts]
            for (n, i), v, y in zip(at, p.tolist(), said):
                if v > cut:
                    r[n][i] = y
            out[f"{k:11} {'always' if not cut else f'> {cut}'}"] = r
    return out


if part in ("web", "news-gsd"):
    texts, want = [], []
    for g, toks in teacher("build/web" if part == "web" else "build/genre/news-gsd"):
        if toks is None:
            continue
        t, W1 = g["t"], []
        for a, b, gold, _ in words(g["g"], toks):
            s = t[a:b]
            if any(map(is_han, s)) and all(is_han(c) or KANA.fullmatch(hira(c)) for c in s) and gold and all(map(KANA.fullmatch, map(hira, gold))):
                W1.append((a, b, gold))
        texts.append(t)
        want.append(W1)
    views = {"whole line": [[(0, len(t))] for t in texts], "Chromium": [chromium_runs(t) for t in texts]}
    print(part, sum(map(len, want)), "words; wrong / bare")
    for view, cuts in views.items():
        got = {k: iter(v) for k, v in ask([t[a:b] for t, c in zip(texts, cuts) for a, b in c]).items()}
        res = {k: [[x for _ in c for x in next(v)] for c in cuts] for k, v in got.items()}
        for f in fonts:
            name, path = f.split("=")
            r = reader(path)[view == "Chromium"]
            res[name] = [r(t) for t in texts]
        for k, r in res.items():
            c = Counter(verdict(spoken(t, x, a, b), gold) for t, x, w in zip(texts, r, want) for a, b, gold in w)
            print(f"  {view:10} {k:20} {c['wrong'] / c.total():.2%} / {c['bare'] / c.total():.2%}")
else:
    if part.endswith(".jsonl"):
        rows = [(d["t"], d["gold"], "common words") for d in map(json.loads, open(part, encoding="utf-8")) if d["same"] and d["common"] and all(map(is_han, d["t"]))]
    else:
        rows = [(n, g, "place names" if "place" in k else "other names") for n, g, k in json.load(open(part))[13000:]]
    texts = [r[0] for r in rows]
    res = ask(texts)
    for f in fonts:
        name, path = f.split("=")
        r = reader(path)[0]
        res[name] = [r(t) for t in texts]
    for k, r in res.items():
        c = defaultdict(Counter)
        for (t, gold, kind), x in zip(rows, r):
            v = spoken(t, ["?" if a is None else a for a in x], 0, len(t))
            c[kind]["bare" if v is None else "right" if canon(v) in {canon(g) for g in gold} else "wrong"] += 1
        print(f"  {k:20} " + "   ".join(f"{q} ({n.total()}): " + " / ".join(f"{n[x] / n.total():.1%}" for x in ("right", "wrong", "bare")) for q, n in sorted(c.items())))
