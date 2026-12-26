"""Put what a person decided about doubtful readings into the teaching text.

usage: review_apply.py jamdict.db doubtful.json review.json answers.json in.jsonl=out.jsonl ...
The person's answer comes first, then our proposal (review_advice.txt, in review.json).  x should be y: the reading is changed; it changes
with the sentence, or Mecari could not read it: the reading becomes "?", which teaches the font to show nothing there; right as it is:
nothing. Where people mostly read as Mecari does, only the places that are odd by themselves are changed. Slips too rare for the page are mended when they are of the same mechanical kind (ゆうしゆう, 十二三 as じゅうまんにじゅうさん).
Where a book's own ruby says the same as Mecari (novels: x.jsonl made from prefix novel-train), nothing is changed.
Only Tatoeba's first 130,000 sentences are changed: the rest are for testing."""

import json
import os
import sqlite3
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path[:0] = [__file__.rsplit("/", 2)[0], __file__.rsplit("/", 3)[0] + "/common"]  # gsub/data/, gsub/common/
import dictionary as D
from doubtful import judging, kanji_words
from genre_text import hira
from kana import canon
from review_page import approx
from rules import SENTENCES, is_han, load


def one(job):
    db, doubtful, review, answers, pair = job
    src, out = pair.split("=")
    judge, listed = judging(db)
    said = {tuple(k): v for k, v in ((((x["w"], x["r"])), (x["v"], x["t"])) for x in json.load(open(review, encoding="utf-8"))["rows"])}
    asked = {(x["w"], x["r"]) for x in json.load(open(answers, encoding="utf-8"))["a"].values()}
    said.update({(x["w"], x["r"]): (x["v"], x["t"]) for x in json.load(open(answers, encoding="utf-8"))["a"].values() if x["v"] != "unsure"})
    # how often people agree with Mecari on this word and reading, of the times they had it
    agree = {(x["word"], x["reading"]): x["agree"] / (x["agree"] + x["differ"]) for x in json.load(open(doubtful, encoding="utf-8"))["rows"] if x["kind"] == "people"}

    def everywhere(k, v):
        """or only where the reading is odd for this place? A reading people mostly confirm (君 きみ, the 組 of 三年B組) stays"""
        return k in agree and (k in asked or agree[k] <= {"fix": 0.25, "vary": 0.5}.get(v, 1))

    for t, lab in load("build/labelled.jsonl", SENTENCES):
        for ch, x in zip(t, lab):
            if x is not None:
                D.freq.setdefault(ch, Counter())[x] += 1
    split = D.splitter(D.freq, D.kanjidic(sqlite3.connect(f"file:{db}?mode=ro", uri=True)))
    small = str.maketrans("ゅょゃ", "ゆよや")

    def decide(w, r, joined):
        kind = None
        if (w, r) in said:
            if everywhere((w, r), said[w, r][0]) or judge(w, r, joined):
                return said[w, r]
            return None
        kind = judge(w, r, joined)
        if kind in ("other", "nowhere"):
            s = [y for y in listed.get(w, ()) if y != r and y.translate(small) == r]
            if s:
                return "fix", s[0]
            if approx(w) and canon(approx(w)) != canon(r):
                return "fix", approx(w)
        return None

    memo, book = {}, {}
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
            d, starts, i = json.loads(line), set(), 0
            for base, _, w in d["s"]:
                starts |= {i} if w else set()
                i += len(base)
            before = list(labels)
            for i, x in enumerate(labels):
                if x and not all("ぁ" <= c <= "ー" for c in x.split("/")[0]) and x != "~":
                    labels[i] = "?" + x[len(x.split("/")[0]) :]
                    stat["unread"] += 1
            for at, w, r, joined in kanji_words(d):
                key = w, r, joined
                if key not in memo:
                    memo[key] = decide(*key)
                if not memo[key] or memo[key][0] == "keep":
                    continue
                end = at + len(w)
                if any(a < end and at < b for a, b in book.get(text, ())):
                    stat["the book agrees, left"] += 1
                    continue
                v, to = memo[key]
                new = split(w, to) if v == "fix" else tuple(None if x is None else x if x == "~" else "?" + x[len(x.split("/")[0]) :] for x in labels[at:end])
                if not new or "".join(hira(c) if x is None else "" if x == "~" else x.split("/")[0] for c, x in zip(w, new)) != to and v == "fix":
                    stat["cannot be split, left"] += 1
                    what["left", w, r, to] += 1
                    continue
                labels[at:end] = new
                stat[v] += 1
                what[v, w, r, to] += 1
            stat["sentences changed"] += before != labels
            d["s"] = D.pieces(text, labels, starts) if before != labels else d["s"]
            f.write(json.dumps(d, ensure_ascii=False) + "\n" if before != labels else line)
    os.replace(out + ".part", out)
    return out, stat, what


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        total = Counter()
        for out, stat, what in pool.map(one, [(*sys.argv[1:5], p) for p in sys.argv[5:]]):
            print(out, dict(stat))
            total += what
    for v in ("fix", "vary", "left"):
        print(v, " ".join(f"{w}({r}{'→' + t if t else ''}){n}" for (k, w, r, t), n in total.most_common() if k == v)[:2600])
