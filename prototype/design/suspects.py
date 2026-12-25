"""Places in our teaching text where the font's rules and the network are sure of another reading than Mecari's: wrong for this sentence, perhaps.

usage: suspects.py places font.ttf lut-data.npz texts.jsonl[:first:last] out.pkl         (the font must not have been taught these texts)
       suspects.py judge lut-data.npz net.pt least out.json places.pkl ...       (with torch)
judge: words where the network gives some kanji another reading with more than `least` certainty; {word, reading, suggestion, how sure,
does the font's rule say so too, the text around it}."""

import json
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
W = 4


def places(job):
    from distill import is_han, load
    from doubtful import kanji_words
    from other_text import reader

    font, base, path, a, b = job
    z = np.load(base)
    cand, kana, chars = z["cand"], z["kana"], {str(c): i + 2 for i, c in enumerate(z["chars"])}
    top = cand.shape[1]
    slot = {(c, str(kana[p])[1:]): j for c, i in chars.items() for j, p in enumerate(cand[i]) if p >= 0}
    shape, out = reader(font)[0], []
    lines = [json.loads(x) for x in open(path, encoding="utf-8")][a:b]
    labels = load(path)[a:b]
    for d, (t, lab) in zip(lines, labels):
        assert d["t"] == t
        got = None
        for at, w, r, _ in kanji_words(d):
            where = [i for i in range(at, at + len(w)) if is_han(t[i])]
            if any(lab[i] in (None, "?") or t[i] not in chars for i in where):
                continue
            got = got or shape(t)
            win = [[chars.get(t[j], 1) if 0 <= j < len(t) else 0 for j in range(i - W, i + W + 1)] for i in where]
            rule = [top if got[i] in (None, "?") else slot.get((t[i], got[i]), top + 1) for i in where]
            out.append((t[max(0, at - 14) : at], w, t[at + len(w) : at + len(w) + 14], r, [i - at for i in where], [lab[i] for i in where], win, rule, [got[i] for i in where]))
    return out


if sys.argv[1] == "places":
    font, base, spec, out = sys.argv[2:]
    path, *cut = spec.split(":")
    n = sum(1 for _ in open(path))
    a, b = (int(cut[0]), int(cut[1])) if cut else (0, n)
    with ProcessPoolExecutor(2) as pool:
        got = [x for part in pool.map(places, [(font, base, path, i, min(i + 5000, b)) for i in range(a, b, 5000)]) for x in part]
    pickle.dump((path, got), open(out, "wb"))
    print(path, len(got), "words with kanji")
elif sys.argv[1] == "judge":
    import torch
    from sidenet import ask, load_net

    base, model, least, out, *files = sys.argv[2:]
    torch.set_num_threads(3)
    net, z = load_net(base, model)
    net.eval()
    kana, cand, rows, total = [str(x)[1:] for x in z["kana"]], z["cand"], [], 0
    for f in files:
        path, words = pickle.load(open(f, "rb"))
        total += len(words)
        said, sure = ask(net, torch.tensor([w for x in words for w in x[6]]), torch.tensor([r for x in words for r in x[7]]))
        k = 0
        for before, w, after, r, at, lab, win, rule, got in words:
            s, p = said[k : k + len(at)], sure[k : k + len(at)]
            k += len(at)
            new = [kana[cand[x[W]][j]] if j < cand.shape[1] and cand[x[W]][j] >= 0 else "?" for x, j in zip(win, s)]
            bad = [i for i in range(len(at)) if new[i] != lab[i] and p[i] > float(least)]
            if not bad or any(c in x for x in [*new, *lab] for c in "~/?"):
                continue
            to = [new[i] if i in bad else lab[i] for i in range(len(at))]
            text = "".join(to[at.index(i)] if i in at else c for i, c in enumerate(w))
            rows.append({"w": w, "r": r, "to": text, "p": round(float(min(p[i] for i in bad)), 3), "rule": all(got[i] == new[i] for i in bad), "a": before, "b": after, "f": path.rsplit("/", 1)[1]})
    json.dump({"words": total, "rows": rows}, open(out, "w"), ensure_ascii=False)
    print(total, "words,", len(rows), "suspects,", len({(x["w"], x["r"], x["to"]) for x in rows}), "kinds")
