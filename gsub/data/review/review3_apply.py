"""Put the third round of checked readings into the teaching text: each place by itself, found by the text around it.

usage: review3_apply.py jamdict.db review3.json answers.json|- in.jsonl=out.jsonl ...
review3.json: the places of review3_verdicts.txt (keep, fix, hide, ask).  answers.json: what a person chose on the page {"a": {id: {"v": "fix", "t": reading} or {"v": "unsure"}}}.
Asked but not answered, and hide: the reading becomes "?", which teaches the font to show nothing there."""

import hashlib
import json
import os
import sqlite3
import sys
from collections import Counter

sys.path[:0] = [__file__.rsplit("/", 2)[0], __file__.rsplit("/", 3)[0] + "/common"]  # gsub/data/, gsub/common/


def ident(x):
    return hashlib.sha1("|".join((x["a"], x["w"], x["b"], x["r"])).encode()).hexdigest()[:10]


if __name__ == "__main__":
    import dictionary as D
    from doubtful import tokens
    from genre_text import hira
    from rules import SENTENCES, load

    db, review, answers, *pairs = sys.argv[1:]
    said = {} if answers == "-" else json.load(open(answers, encoding="utf-8"))["a"]
    places = {}
    for x in json.load(open(review, encoding="utf-8")):
        k, to = x["k"], x["t"]
        if k == "ask" and said.get(ident(x), {}).get("t"):
            k, to = "fix", said[ident(x)]["t"]
        if k != "keep" and to != x["r"]:
            places[x["a"], x["w"], x["b"], x["r"]] = to if k == "fix" else None
    for t, lab in load("build/labelled.jsonl", SENTENCES):
        for ch, x in zip(t, lab):
            if x is not None:
                D.freq.setdefault(ch, Counter())[x] += 1
    split = D.splitter(D.freq, D.kanjidic(sqlite3.connect(f"file:{db}?mode=ro", uri=True)))
    used, left = set(), Counter()
    for pair in pairs:
        src, out = pair.split("=")
        stat = Counter()
        with open(out + ".part", "w", encoding="utf-8") as f:
            for line, (text, labels) in zip(open(src, encoding="utf-8"), load(src), strict=True):
                d = json.loads(line)
                changed = False
                for at, w, r in tokens(d["s"]):
                    b = at + len(w)
                    key = text[max(0, at - 14) : at], w, text[b : b + 14], r
                    if key not in places:
                        continue
                    to = places[key]
                    if to:
                        new = split(w, to)
                        if len(w) == 1 and not new:
                            new = [to]
                        if not new or "".join(hira(c) if x is None else "" if x == "~" else x.split("/")[0] for c, x in zip(w, new)) != to:
                            left[w, r, to] += 1
                            continue
                    else:
                        new = [None if x is None else x if x == "~" else "?" + x[len(x.split("/")[0]) :] for x in labels[at:b]]
                    labels[at:b] = new
                    changed = True
                    used.add(key)
                    stat["fixed" if to else "hidden"] += 1
                if changed:
                    starts, i = set(), 0
                    for base, _, s in d["s"]:
                        starts |= {i} if s else set()
                        i += len(base)
                    d["s"] = D.pieces(text, labels, starts)
                    stat["sentences"] += 1
                    line = json.dumps(d, ensure_ascii=False) + "\n"
                f.write(line)
        os.replace(out + ".part", out)
        print(out, dict(stat))
    print("places to change", len(places), "found", len(used))
    print("cannot be split, left:", " ".join(f"{w}({r}→{t}){n}" for (w, r, t), n in left.items()))
    print("not found:", " ".join(f"{k[1]}({k[3]})" for k in places if k not in used and not any((k[1], k[3]) == x[:2] for x in left))[:600])
