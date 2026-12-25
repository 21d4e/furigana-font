"""Words whose reading has to be chosen, with people's readings: a test for models that choose one of a list (decide.py).

usage: decide_data.py jamdict.db out-prefix [name=corpus-prefix ...] -- taught.jsonl ...
The candidates never come from the test text: every reading Mecari gave the word in our teaching text (2 times or more and 0.3% or more) and JMdict's readings of the same writing."""

import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from distill import is_han
from doubtful import tokens
from genre_text import hira
from kana import canon
from other_text import KANA, teacher, words


def count(path):
    n = defaultdict(Counter)
    for line in open(path, encoding="utf-8"):
        toks = tokens(json.loads(line)["s"])
        for k, (_, w, r) in enumerate(toks):
            if any(map(is_han, w)) and "?" not in r:
                n[w][r] += 1
            if k + 1 < len(toks):  # corpora often cut words longer than Mecari
                _, w2, r2 = toks[k + 1]
                if any(map(is_han, w + w2)) and "?" not in r + r2 and len(w + w2) < 7:
                    n[w + w2][r + r2] += 1
    return {w: c for w, c in n.items() if c.total() > 1}


def plain(r):
    """ほー -> ほう, as people write it (a guess between おう and おお, えい and ええ)"""
    return re.sub("(.)ー", lambda m: m[1] + ("う" if m[1] in "おこそとのほもよろごぞどぼぽょうくすつぬふむゆるぐずづぶぷゅ" else "い" if m[1] in "えけせてねへめれげぜでべぺ" else "ー"), r)


if __name__ == "__main__":
    i = sys.argv.index("--")
    db, out, *tests = sys.argv[1:i]
    seen = defaultdict(Counter)
    with ProcessPoolExecutor(2) as pool:
        for n in pool.map(count, sys.argv[i + 1 :]):
            for w, c in n.items():
                seen[w].update(c)
    dic = defaultdict(list)
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    odd = {k for (k,) in c.execute("select kid from KNI where text like '%obsolete%' or text like '%irregular%'")}
    for kid, w, r in c.execute("select n.ID, k.text, n.text from Kanji k join Kana n on n.idseq = k.idseq where n.nokanji = 0 or n.nokanji is null"):
        if kid not in odd:
            dic[w].append(hira(r))
    for t in tests:
        name, prefix = t.split("=")
        rows, stat = [], Counter()
        for g, toks in teacher(prefix):
            for a, b, gold, said in words(g["g"], toks) if toks else ():
                w = g["t"][a:b]
                if not any(map(is_han, w)) or not all(is_han(x) or KANA.fullmatch(hira(x)) for x in w) or not gold or not all(map(KANA.fullmatch, map(hira, gold))) or not KANA.fullmatch(hira(said)):
                    continue
                stat["words"] += 1
                known = {canon(x) for x in gold}
                ok = canon(said) in known
                stat["teacher wrong"] += not ok
                n = seen.get(w, Counter())
                cand, freq = {}, Counter()
                for r, k in n.items():
                    freq[canon(r)] += k
                for r, k in [(said, 0), *n.most_common()]:
                    if r == said or k > 1 and k >= 0.003 * n.total():
                        cand.setdefault(canon(r), hira(r))
                cand = {k: plain(r) for k, r in cand.items()}
                for r in dic.get(w, ()):
                    cand[canon(r)] = r
                if len(cand) > 1:
                    stat["more than one reading"] += 1
                    stat["of them teacher wrong"] += not ok
                    stat["of them right one among the candidates"] += not ok and bool(known & set(cand))
                    rows.append({"t": g["t"], "a": a, "b": b, "g": sorted(gold), "m": cand[canon(said)], "ok": ok, "c": list(cand.values())[:8], "n": [freq.get(k, 0) for k in list(cand)[:8]], "right": [k in known for k in list(cand)[:8]]})
        with open(f"{out}-{name}.jsonl", "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
        print(name, dict(stat))
