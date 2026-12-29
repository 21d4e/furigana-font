"""How much could a second look mend at all?  usage: room.py gsub-folder readings.pkl     (from prototype/)
Words read by people (KWDLC, GSD) that come out wrong or without all their ruby: is there a kanji right beside the one to blame, and is it read?"""

import sys
from collections import Counter

sys.path[:0] = ["design", "design/second_look"]
from first import First
from other_text import KANA, chromium_runs, hira, is_han, spoken, teacher, verdict, words

gsub, path = sys.argv[1:]
F = First(path, gsub)
for part, folder in (("web", "build/web"), ("news", "build/genre/news-gsd")):
    data = []
    for g, toks in teacher(folder):
        if toks is None:
            continue
        t = g["t"]
        data.append((t, [(a, b, gold) for a, b, gold, _ in words(g["g"], toks) if any(map(is_han, t[a:b])) and all(is_han(c) or KANA.fullmatch(hira(c)) for c in t[a:b])
                         and gold and all(map(KANA.fullmatch, map(hira, gold)))]))  # fmt: skip
    for view in ("line", "Chromium"):
        cuts = [[(0, len(t))] if view == "line" else chromium_runs(t) for t, _ in data]
        at, win = F.windows([t[a:b] for (t, _), c in zip(data, cuts) for a, b in c])
        best, lead, show = F.ask(win)
        starts = [(n, a, b) for n, c in enumerate(cuts) for a, b in c]
        said = [["?" if is_han(c) else None for c in t] for t, _ in data]
        run = [[0] * len(t) for t, _ in data]
        for m, (n, a, b) in enumerate(starts):
            run[n][a:b] = [m] * (b - a)
        for (m, i), j, w in zip(at, show, win):
            n, a, _ = starts[m]
            said[n][a + i] = F.kana[F.cand[w[4], j]] if j < F.top else "?"
        c = Counter()
        for (t, ws), r, u in zip(data, said, run):
            for a, b, gold in ws:
                v = verdict(spoken(t, r, a, b), gold)
                c["all"] += 1
                if v not in ("wrong", "bare"):
                    continue
                blame = [i for i in range(a, b) if is_han(t[i]) and (r[i] == "?" or v == "wrong")]
                beside = [j for i in blame for j in (i - 1, i + 1) if 0 <= j < len(t) and u[j] == u[i] and is_han(t[j])]
                c[v, "no kanji beside" if not beside else "one beside has a reading" if any(r[j] != "?" for j in beside) else "those beside have none either"] += 1
        print(part, view, c["all"], "words;", "; ".join(f"{k[0]}, {k[1]}: {v / c['all']:.2%}" for k, v in sorted((k, v) for k, v in c.items() if k != "all")))
