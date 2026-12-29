"""Tables of the model adding, reckoned without a font.  usage: score.py gsub-folder test.json words.jsonl name=readings.pkl[+list.json] ...      (from prototype/)
Sentences: wrong / bare words, readings by people. Names, words: right / wrong, the rest has a kanji without ruby."""

import json
import sys
from collections import Counter, defaultdict

sys.path[:0] = ["design", "design/second_look", "design/places"]
import listed
from first import First
from other_text import KANA, canon, chromium_runs, hira, is_han, spoken, teacher, verdict, words

gsub, names, common, *models = sys.argv[1:]
texts = []
for part, folder in (("web", "build/web"), ("news", "build/genre/news-gsd")):
    data = []
    for g, toks in teacher(folder):
        if toks is not None:
            t = g["t"]
            data.append((t, [(a, b, gold) for a, b, gold, _ in words(g["g"], toks) if any(map(is_han, t[a:b])) and all(is_han(c) or KANA.fullmatch(hira(c)) for c in t[a:b])
                             and gold and all(map(KANA.fullmatch, map(hira, gold)))]))  # fmt: skip
    texts.append((part, data))
rows = [tuple(x) for x in json.load(open(names))]
rows += [(x["t"], x["gold"], "words") for x in map(json.loads, open(common, encoding="utf-8")) if x["same"] and x["common"] and all(map(is_han, x["t"]))]
kinds = ["city", "known", "address", "new", "address, new", "place", "name", "words"]
size = Counter(k for *_, k in rows)
print("\t".join(["", "web, line", "web, Chromium", "news, line", "news, Chromium", *(f"{k} ({size[k]})" for k in kinds)]))
for spec in models:
    m, path = spec.split("=")
    path, _, more = path.partition("+")
    F = First(path, gsub)

    names_listed = json.load(open(more)) if more else None
    read = lambda ts: listed.read(F, ts, names_listed)  # noqa: E731
    out = []
    for part, data in texts:
        for view in ("line", "Chromium"):
            cuts = [[(0, len(t))] if view == "line" else chromium_runs(t) for t, _ in data]
            v = iter(read([t[a:b] for (t, _), c in zip(data, cuts) for a, b in c]))
            r = [[x for _ in c for x in next(v)] for c in cuts]
            c = Counter(verdict(spoken(t, x, a, b), gold) for (t, ws), x in zip(data, r) for a, b, gold in ws)
            out.append(f"{c['wrong'] / c.total():.2%}/{c['bare'] / c.total():.2%}")
    c = defaultdict(Counter)
    for (t, gold, kind), x in zip(rows, read([x[0] for x in rows])):
        v = spoken(t, ["?" if a is None else a for a in x], 0, len(t))
        c[kind]["bare" if v is None else "right" if canon(v) in {canon(g) for g in gold} else "wrong"] += 1
    out += [f"{c[k]['right'] / size[k]:.1%}/{c[k]['wrong'] / size[k]:.1%}" for k in kinds]
    print(m, *out, sep="\t", flush=True)
