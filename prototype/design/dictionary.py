"""Dictionary words as training text: read by the Rust Mecari, split into kanji, and checked against the dictionary's own readings.

usage: dictionary.py jamdict.db labelled.jsonl rust_tokens.jsonl out.jsonl
  rust_tokens.jsonl: mecari-cli's output for the headwords, one per line (words.txt, written by --list)
       dictionary.py --list jamdict.db words.txt
Each line of out.jsonl is a line as teacher.js writes ("t", "s") with "same" (the teacher's reading is one of the dictionary's),
"gold" (the dictionary's readings) and "alt" (the word split by the dictionary's reading, when it has exactly one), "common" (marked as a common word).
A folder in place of jamdict.db is SudachiDict's source (small_lex.csv, core_lex.csv, notcore_lex.csv); then KANJIDIC=jamdict.db names the kanji readings,
and "kind" says what the word is: common, place, person or other (names of works, firms ...). Conjugated forms are left out.
A folder with dictionary00.txt is Mozc's (src/data/dictionary_oss), handled the same way; it is IPAdic (NAIST licence) with compounds Google added (BSD).
SudachiDict is Apache-2.0 (with parts of UniDic, BSD, and NEologd). JMdict is CC BY-SA 4.0 (EDRDG); jamdict-data 1.5 on PyPI holds the 2020 edition.
"""

import csv
import glob
import json
import math
import os
import sqlite3
import sys
from collections import Counter, defaultdict
from functools import lru_cache

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from distill import is_han, load
from kana import canon

hira = lambda s: "".join(chr(ord(c) - 96) if "ァ" <= c <= "ヶ" else c for c in s)  # noqa: E731
freq = {}


VOICED = dict(zip("かきくけこさしすせそたちつてとはひふへほ", "がぎぐげござじずぜぞだぢづでどばびぶべぼ"))


def forms(r):
    """a reading as it can sound inside a word: voiced, half-voiced, its end doubled"""
    first = {r, VOICED.get(r[0], r[0]) + r[1:]} | ({chr(ord(r[0]) + 2) + r[1:]} if r[0] in "はひふへほ" else set())
    return first | {x[:-1] + "っ" for x in first if len(x) > 1 and x[-1] in "つちくき"}


def kanjidic(c):
    """kanji -> readings of KANJIDIC2 (without okurigana)"""
    out = defaultdict(set)
    for k, r in c.execute("select ch.literal, r.value from reading r join rm_group g on r.gid = g.ID join character ch on g.cid = ch.ID where r.r_type in ('ja_on', 'ja_kun')"):
        r = hira(r.replace("-", "").split(".")[0])
        if r:
            out[k] |= forms(r)
    return out


def splitter(kanji_freq, listed):
    def split(word, reading):
        """labels as distill.load gives them, or None. A kanji may take a reading nobody has seen (dear); two such in a row are read together."""
        w, reading = hira(word), hira(reading).replace(" ", "")

        @lru_cache(None)
        def go(i, j):
            if i == len(w):
                return (0.0, ()) if j == len(reading) else None
            c, best = w[i], None
            if not is_han(c):
                x = reading[j : j + 1]
                if x and (x == c or (c, x) in {("は", "わ"), ("へ", "え"), ("を", "お"), ("ヶ", "か"), ("ヶ", "が")} or x == "ー" and c in "あいうえお"):
                    r = go(i + 1, j + 1)
                    return r and (r[0], (None, *r[1]))
                return None
            f = kanji_freq.get(c, {})
            total = sum(f.values()) + 1
            options = [(r, *((r.split("/")[0], int(r.split("/")[1])) if "/" in r else (r, 1)), -math.log(n / total)) for r, n in f.items() if r != "~"]
            known = {r for r, *_ in options}
            options += [(r, r, 1, 8.0) for r in sorted(listed.get(c, ())) if r not in known]
            known |= listed.get(c, set())
            for k in (1, 2, 3):
                if i + k <= len(w) and all(map(is_han, w[i : i + k])):
                    for m in range(1, 4 * k + 1):
                        r = reading[j : j + m] + (f"/{k}" if k > 1 else "")
                        if j + m <= len(reading) and r not in known:
                            options.append((r, reading[j : j + m], k, 12.0 + 6 * k))
            for r, kana, k, cost in options:
                if kana and reading.startswith(kana, j) and i + k <= len(w) and all(map(is_han, w[i : i + k])) and kana[0] not in "ーんっゃゅょ":
                    rest = go(i + k, j + len(kana))
                    if rest and (best is None or cost + 3 * (k - 1) + rest[0] < best[0]):
                        best = (cost + 3 * (k - 1) + rest[0], (r, *["~"] * (k - 1), *rest[1]))
            return best

        r = go(0, 0)
        return r and r[1]

    return split


def pieces(word, labels, starts):
    out, i = [], 0
    while i < len(word):
        lab = labels[i]
        k = int(lab.split("/")[1]) if lab and "/" in lab else 1
        out.append([word[i : i + k], (lab or "").split("/")[0], int(i in starts)])
        i += k
    return out


def wanted(t):
    return 2 <= len(t) <= 8 and sum(map(is_han, t)) >= 2 and "\n" not in t


def sudachi(folder):
    """word -> (readings, kind); a word that is also a common word keeps only the readings it has as one"""
    out = {}
    rank = {"common": 0, "place": 1, "person": 2, "other": 3}
    for name in ("small", "core", "notcore"):
        for r in csv.reader(open(glob.glob(f"{folder}/{name}_lex*.csv")[0], encoding="utf-8")):
            t, pos, reading = r[4], r[5:11], r[11]
            if not wanted(t) or pos[5] not in ("*", "終止形-一般") or not reading or pos[0] in ("記号", "補助記号"):
                continue
            kind = {"地名": "place", "人名": "person"}.get(pos[2], "other") if pos[1] == "固有名詞" else "common"
            if t not in out or rank[kind] < rank[out[t][1]]:
                out[t] = ({hira(reading)}, kind)
            elif kind == out[t][1]:
                out[t][0].add(hira(reading))
    return out


def mozc(folder):
    """word -> (readings, kind), as sudachi()"""
    pos = dict(line.rstrip("\n").split(" ", 1) for line in open(f"{folder}/id.def", encoding="utf-8"))
    out = {}
    rank = {"common": 0, "place": 1, "person": 2, "other": 3}
    for path in sorted(glob.glob(f"{folder}/dictionary0*.txt")):
        for line in open(path, encoding="utf-8"):
            reading, left, _, _, t, *_ = line.rstrip("\n").split("\t")
            p = pos[left].split(",")
            if not wanted(t) or p[0] in ("記号", "補助記号") or p[5] not in ("*", "基本形"):
                continue
            kind = {"地域": "place", "人名": "person"}.get(p[2], "other") if p[1] == "固有名詞" else "common"
            if t not in out or rank[kind] < rank[out[t][1]]:
                out[t] = ({hira(reading)}, kind)
            elif kind == out[t][1]:
                out[t][0].add(hira(reading))
    return out


def source(path):
    return (jmdict if not os.path.isdir(path) else mozc if os.path.exists(f"{path}/dictionary00.txt") else sudachi)(path)


def jmdict(db):
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    limit = defaultdict(set)
    for kid, t in c.execute("select kid, text from KNR"):  # a reading that belongs to some of the written forms only
        limit[kid].add(t)
    readings = defaultdict(list)
    for idseq, i, t in c.execute("select idseq, ID, text from Kana"):
        readings[idseq].append((i, t))
    gold = defaultdict(set)
    for idseq, t in c.execute("select idseq, text from Kanji"):
        gold[t] |= {hira(r) for i, r in readings[idseq] if not limit[i] or t in limit[i]}
    return {t: (g, None) for t, g in gold.items()}


if __name__ == "__main__":
    if sys.argv[1] == "--list":
        words = sorted(filter(wanted, source(sys.argv[2])))
        open(sys.argv[3], "w").write("\n".join(words) + "\n")
        sys.exit()
    db, data, tokens, out = sys.argv[1:]
    is_sudachi = os.path.isdir(db)
    gold = source(db)
    c = sqlite3.connect(f"file:{os.environ['KANJIDIC'] if is_sudachi else db}?mode=ro", uri=True)
    for t, lab in load(data, 130000):
        for ch, x in zip(t, lab):
            if x is not None:
                freq.setdefault(ch, Counter())[x] += 1
    split = splitter(freq, kanjidic(c))
    frequent = {t for (t,) in c.execute("select k.text from Kanji k join KJP p on p.kid = k.ID where p.text in ('ichi1', 'news1', 'spec1', 'gai1')")}
    stat = Counter()
    with open(out, "w", encoding="utf-8") as f:
        for line in open(tokens, encoding="utf-8"):
            d = json.loads(line)
            word, toks = d["t"], d["s"]
            stat["words"] += 1
            if sum(len(w) for w, *_ in toks) != len(word) or any(r.startswith("sil") or not r for _, r, *_ in toks):
                stat["not read"] += 1
                continue
            labels, starts, pos = [], set(), 0
            for w, r, *_ in toks:
                starts.add(pos)
                got = split(word[pos : pos + len(w)], r)
                pos += len(w)
                labels += got if got else [False]
            if False in labels:
                stat["not split"] += 1
                continue
            g, kind = gold[word]
            same = canon(hira("".join(r for _, r, *_ in toks)).replace(" ", "")) in {canon(x) for x in g}
            stat["teacher agrees with the dictionary" if same else "teacher differs"] += 1
            stat[f"{kind}: " + ("agrees" if same else "differs")] += kind is not None
            common = word in frequent
            rec = {"t": word, "common": common, "s": pieces(word, labels, starts), "same": same, "gold": sorted(g)}
            if kind:
                rec["kind"], rec["common"] = kind, False
            if not same and len(g) == 1:
                alt = split(word, next(iter(g)))
                if alt:
                    rec["alt"] = pieces(word, alt, {0})
                    stat["of these: split by the dictionary's only reading"] += 1
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(dict(stat))
