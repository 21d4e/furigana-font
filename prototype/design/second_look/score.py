"""The first pass alone and with second looks, before there is a font.
usage: score.py gsub-folder first.pkl names.json words.jsonl [dev.npz] name=second.npz[@cut][+] name=lead2 ...      (from prototype/)
Sentences: wrong / bare words, readings by people; dev: kanji of sentences kept for choosing. Names, words: right / wrong / some or all bare."""

import json
import sys
from collections import Counter, defaultdict

sys.path[:0] = ["design", "design/second_look"]
import numpy as np
from first import First
from other_text import KANA, canon, chromium_runs, hira, is_han, spoken, teacher, verdict, words
from second import Second, facts

gsub, path, names, common, *rest = sys.argv[1:]
F = First(path, gsub)
models, dev = {"first pass": lambda fact: fact[1][2]}, None
for a in rest:
    if "=" not in a:
        dev = a
        continue
    n, p = a.split("=", 1)
    if p.startswith("lead"):  # the first pass alone, sure or not from another lead on
        models[n] = lambda fact, m=int(p[4:]): np.where((fact[1][2] == F.top) & (fact[1][1] >= m), fact[1][0], fact[1][2])
        continue
    fill = p.endswith("+")  # only where the first pass showed nothing
    p = p.rstrip("+")
    p, _, cut = p.partition("@")
    models[n] = lambda fact, m=Second(F, p), cut=float(cut or 0.75), fill=fill: np.where(fill & (fact[1][2] < F.top), fact[1][2], m.ask(fact, cut))
show = defaultdict(dict)


def read(texts):
    at, win = F.windows(texts)
    fact = facts(F, win)
    for m, ask in models.items():
        r = [["?" if is_han(c) else None for c in t] for t in texts]
        for (n, i), k, j in zip(at, fact[0].tolist(), ask(fact).tolist()):
            if j != F.top:
                r[n][i] = F.kana[F.cand[k, j]]
        yield m, r


if dev:
    for name in ("cc", "wiki", "tatoeba"):
        win, y, _, view = F.A.read_places(f"{dev}:{name}")
        ok = F.has[win[:, 4]]
        fact = facts(F, win[ok].astype(np.int64))
        for m, ask in models.items():
            g = ask(fact)
            for v in (0, 1):
                q = view[ok] == v
                show[m].setdefault("_", []).append((np.mean((g[q] != y[ok][q]) & (g[q] != F.top)), np.mean(g[q] == F.top)))
    for m in models:
        w, b = np.mean(show[m].pop("_"), 0)
        show[m]["dev"] = f"{w:.2%}/{b:.2%}({w + b / 4:.3%})"
for part, folder in (("web", "build/web"), ("news", "build/genre/news-gsd")):
    data = []
    for g, toks in teacher(folder):
        if toks is not None:
            t = g["t"]
            data.append((t, [(a, b, gold) for a, b, gold, _ in words(g["g"], toks) if any(map(is_han, t[a:b])) and all(is_han(c) or KANA.fullmatch(hira(c)) for c in t[a:b])
                             and gold and all(map(KANA.fullmatch, map(hira, gold)))]))  # fmt: skip
    for view in ("line", "Chromium"):
        cuts = [[(0, len(t))] if view == "line" else chromium_runs(t) for t, _ in data]
        before = None
        for m, v in read([t[a:b] for (t, _), c in zip(data, cuts) for a, b in c]):
            v = iter(v)
            r = [[x for _ in c for x in next(v)] for c in cuts]
            says = [verdict(spoken(t, x, a, b), gold) for (t, ws), x in zip(data, r) for a, b, gold in ws]
            c = Counter(says)
            show[m][f"{part}, {view}"] = f"{c['wrong'] / c.total():.2%}/{c['bare'] / c.total():.2%}"
            if before is None:
                before = says
            else:
                k = Counter((a, b) for a, b in zip(before, says) if a != b)
                print(f"{part}, {view}, {m}: " + ", ".join(f"{a} -> {b} {n}" for (a, b), n in k.most_common()))
rows = [(n, g, "places" if "place" in k else "other names") for n, g, k in json.load(open(names))[13000:]]
rows += [(x["t"], x["gold"], "words") for x in map(json.loads, open(common, encoding="utf-8")) if x["same"] and x["common"] and all(map(is_han, x["t"]))]
for m, r in read([x[0] for x in rows]):
    c = defaultdict(Counter)
    for (t, gold, kind), x in zip(rows, r):
        v = spoken(t, ["?" if a is None else a for a in x], 0, len(t))
        c[kind]["bare" if v is None else "right" if canon(v) in {canon(g) for g in gold} else "wrong"] += 1
    for kind, n in c.items():
        show[m][kind] = "/".join(f"{n[x] / n.total():.1%}" for x in ("right", "wrong", "bare"))
cols = [*(["dev"] if dev else []), "web, line", "web, Chromium", "news, line", "news, Chromium", "places", "other names", "words"]
print("\t".join(["", *cols]))
for m, x in show.items():
    print(m, *(x[c] for c in cols), sep="\t")
