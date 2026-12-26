"""Put the fourth round of answers into the teaching text: one answer for each kind of context (hidden_patterns.py).

usage: review4_apply.py jamdict.db hidden.json answers.json in.jsonl=out.jsonl ...      (from prototype/)
hidden.json: the places without ruby (hidden_groups.py), found again by file name, line and character.
answers.json: {"a": {id of the kind: {"v": "fix", "t": reading} or {"v": "varies"}}}; what is not "fix" stays without ruby."""

import json
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
import hidden_patterns as H

# four words turned out to be mixed when the sentences were read: the answer goes only where it fits, the rest stays without ruby
FOOD = re.compile(r"カレー|鍋|ラーメン|料理|えびせん|物(を|が|は)|モノ|もの(が|など|は案外|を|ば)|の(を食|がダメ|が苦手|や)")
TOKYO = re.compile(r"橋|国技館|界隈|広小路|夕涼|方面|駅|の(橋|袂|釣|広小路|川)|）出身|という名前|を渡|に住")
FITS = {
    "辛い": lambda a, b: bool(FOOD.match(b) or re.search("韓国|唐辛子|ドンタコ|甘いのや$", a[-14:])),
    "両国": lambda a, b: bool(TOKYO.match(b) or re.search("(本所|墨田区|東京・|江戸、)$", a)),
    "前頭": lambda a, b: not (re.match("[0-9０-９一二三四五六七八九十]|筆頭|格|まで", b) or re.search("[東西]$", a)),
    "清浄": lambda a, b: not (re.search("[空大]気", a[-20:]) or re.match("機|化|器|な空気|で滋味", b)),
}
# taught かた though the answer for this kind is ほう: 昨日より今日の方がずっと元気
BETTER = next(i for i, k in enumerate(H.kinds) if k[4] == "〜の方がいい")


def main(db, hidden, answers, *pairs):
    import dictionary as D
    from distill import load
    from doubtful import tokens
    from genre_text import hira

    said = json.load(open(answers, encoding="utf-8"))["a"]
    todo, skipped = defaultdict(dict), Counter()
    for w, was, a, b, path, line, at in json.load(open(hidden, encoding="utf-8")):
        i = H.kind_of(w, was, a, b)
        x = said.get(H.ident(i), {}) if i is not None else {}
        if x.get("v") != "fix":
            skipped["answered: varies" if x else "not asked"] += 1
        elif w in FITS and not FITS[w](a, b):
            skipped["does not fit " + w] += 1
        else:
            todo[os.path.basename(path)][line, at] = w, x["t"]
    for t, lab in load("build/labelled.jsonl", 130000):
        for ch, x in zip(t, lab):
            if x is not None:
                D.freq.setdefault(ch, Counter())[x] += 1
    split = D.splitter(D.freq, D.kanjidic(sqlite3.connect(f"file:{db}?mode=ro", uri=True)))
    left, done = Counter(), Counter()
    for pair in pairs:
        src, out = pair.split("=")
        places, stat = todo[os.path.basename(src)], Counter()
        with open(src, encoding="utf-8") as lines, open(out + ".part", "w", encoding="utf-8") as f:
            for n, (line, (text, labels)) in enumerate(zip(lines, load(src), strict=True)):
                d, changed = json.loads(line), False
                for at, w, r in tokens(d["s"]):
                    b = at + len(w)
                    if (n, at) in places:
                        word, to = places[n, at]
                        assert word == w and "?" in r, (src, n, at, word, w, r)
                        kind = "fixed"
                    elif w == "方" and r == "かた" and text[at - 1 : at] == "の" and H.kind_of(w, None, text[:at], text[b:]) == BETTER:
                        to, kind = "ほう", "かた -> ほう"
                    else:
                        continue
                    new = split(w, to)
                    if len(w) == 1 and not new:
                        new = [to]
                    if not new or "".join(hira(c) if x is None else "" if x == "~" else x.split("/")[0] for c, x in zip(w, new)) != to:
                        left[w, r, to] += 1
                        continue
                    labels[at:b] = new
                    changed = True
                    stat[kind] += 1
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
        done += stat
        print(out, dict(stat), flush=True)
    print("places to change", sum(map(len, todo.values())), "in all", dict(done), "stay without ruby", dict(skipped))
    print("cannot be split, left:", " ".join(f"{w}({r}→{t}){n}" for (w, r, t), n in left.items()))


if __name__ == "__main__":
    main(*sys.argv[1:])
