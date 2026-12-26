"""Put what a person decided in the second review (review2_page.py) into the teaching text.

usage: review2_apply.py jamdict.db review2.json answers.json suspects.json in.jsonl=out.jsonl ...
The person's answer comes first, then our proposal.  "I do not know": what review2_looked_up.txt found, by the text near the word.  Not found, and "it changes with the sentence": the reading becomes "?", which
teaches the font to show nothing there.  Kind t: only at the places suspects.py found.  Kind p: wherever a word (or words) is read so.
Where a book's own ruby says the same as Mecari (novels), nothing is changed.  Tatoeba's sentences after the first 130,000 are for testing."""

import json
import os
import sqlite3
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path[:0] = [__file__.rsplit("/", 2)[0], __file__.rsplit("/", 3)[0] + "/common"]  # gsub/data/, gsub/common/
import dictionary as D
from doubtful import tokens
from genre_text import hira
from kana import canon
from rules import SENTENCES, is_han, load


def one(job):
    db, review, answers, suspects, pair = job
    src, out = pair.split("=")
    said = json.load(open(answers, encoding="utf-8"))["a"]
    at_places, everywhere, looked, told = {}, {}, {}, []
    for line in open(__file__.rsplit("/", 1)[0] + "/review2_looked_up.txt", encoding="utf-8"):
        if line[0] == "!":
            w, near, rs, right = (line[1:].rstrip("\n") + "|").split("|")[:4]
            told.append((w, near, rs.split(), right or w))
            assert len(w) == len(told[-1][2]) == len(told[-1][3])
        elif line[0] != "#":
            w, r, o, a, near = line.rstrip("\n").split("|")
            looked.setdefault((w, r, o), []).append(({"=": "keep", ">": "fix", "~": "vary"}[a[0]], a[1:], near))
    for x in json.load(open(review, encoding="utf-8"))["rows"]:
        a = said.get(x["i"], x)
        v = looked[x["w"], x["r"], x["o"]] if a["v"] == "unsure" else a["v"]
        if v != "keep":
            (at_places if x["k"] == "t" else everywhere)[(x["w"], x["r"], x["o"]) if x["k"] == "t" else (x["w"], canon(x["r"]))] = v, a["t"]
    places = {}
    for x in json.load(open(suspects, encoding="utf-8"))["rows"]:
        if x["rule"] and (x["w"], x["r"], x["to"]) in at_places:
            places[x["a"], x["w"], x["b"], x["r"]] = at_places[x["w"], x["r"], x["to"]]
    longest = max(len(w) for w, _ in everywhere)
    for t, lab in load("build/labelled.jsonl", SENTENCES):
        for ch, x in zip(t, lab):
            if x is not None:
                D.freq.setdefault(ch, Counter())[x] += 1
    split = D.splitter(D.freq, D.kanjidic(sqlite3.connect(f"file:{db}?mode=ro", uri=True)))
    book = {}
    if "novel" in src:
        for line in open("build/novel-train.gold.jsonl", encoding="utf-8"):
            g = json.loads(line)
            at, spans = 0, []
            for word, ruby in g["g"]:
                if any(map(is_han, word)) and ruby[0] != "?":
                    spans.append((at, at + len(word)))
                at += len(word)
            if spans:
                book[g["t"]] = spans
    stat, what = Counter(), Counter()
    with open(out + ".part", "w", encoding="utf-8") as f:
        for n, (line, (text, labels)) in enumerate(zip(open(src, encoding="utf-8"), load(src), strict=True)):
            if src.endswith("labelled.jsonl") and n >= 130000:
                f.write(line)
                continue
            d = json.loads(line)
            toks, found = tokens(d["s"]), {}
            for k, (at, w, r) in enumerate(toks):
                x = places.get((text[max(0, at - 14) : at], w, text[at + len(w) : at + len(w) + 14], r))
                if x:
                    found[at, at + len(w)] = *x, r, "t"
                ww = rr = ""
                for _, w2, r2 in toks[k : k + 4]:
                    ww, rr = ww + w2, rr + r2
                    if len(ww) > longest:
                        break
                    x = everywhere.get((ww, canon(rr)))
                    if x:
                        found[at, at + len(ww)] = *x, rr, "p"
            changed, end = False, 0
            for (a, b), (v, to, r, kind) in sorted(found.items(), key=lambda x: x[0]):
                if a < end:
                    continue
                w = text[a:b]
                if type(v) is list:
                    v, to = next(x[:2] for x in v if x[2] in text[max(0, a - 14) : b + 14])
                    stat["looked up: " + v] += 1
                    look = " looked up"
                    if v == "keep":
                        continue
                else:
                    look = ""
                if any(p < b and a < q for p, q in book.get(text, ())):
                    stat["the book agrees, left"] += 1
                    continue
                if v == "fix":
                    new = split(w, to)
                    if not new or "".join(hira(c) if x is None else "" if x == "~" else x.split("/")[0] for c, x in zip(w, new)) != to:
                        stat["cannot be split, left"] += 1
                        what["left", w, r, to] += 1
                        continue
                else:
                    new = [None if x is None else x if x == "~" else "?" + x[len(x.split("/")[0]) :] for x in labels[a:b]]
                labels[a:b] = new
                end, changed = b, True
                stat[v + " " + kind] += 1
                what[v + look, w, r, to] += 1
            for w, near, rs, right in told:
                a = text.find(w) if near in text else -1
                while a >= 0:
                    for i, x in enumerate(rs, a):
                        if x != "-":
                            labels[i] = x
                    text = d["t"] = text[:a] + right + text[a + len(w) :]
                    changed = True
                    stat["told"] += 1
                    what["told", w, near, " ".join(rs)] += 1
                    a = text.find(w, a + len(w))
            stat["sentences changed"] += changed
            starts, i = set(), 0
            for base, _, s in d["s"]:
                starts |= {i} if s else set()
                i += len(base)
            if changed:
                d["s"] = D.pieces(text, labels, starts)
            f.write(json.dumps(d, ensure_ascii=False) + "\n" if changed else line)
    os.replace(out + ".part", out)
    return out, stat, what


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        total = Counter()
        for out, stat, what in pool.map(one, [(*sys.argv[1:5], p) for p in sys.argv[5:]]):
            print(out, dict(stat))
            total += what
    for v in ("told", "fix looked up", "vary looked up", "fix", "vary", "left"):
        print(v, " ".join(f"{w}({r}{'→' + t if t else ''}){n}" for (k, w, r, t), n in total.most_common() if k == v)[:2200])
