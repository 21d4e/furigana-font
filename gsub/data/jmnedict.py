"""Names of JMnedict made of kanji only, split into kanji by the dictionary's own readings: what names really read like.

usage: jmnedict.py jamdict.db labelled.jsonl known.jsonl[,known.jsonl...] names_in.jsonl names_test.json
names_in.jsonl: nine names in ten, one line for each reading, as ask_demo.js writes them. names_test.json: of the tenth, names that no
known text holds: [[name, [readings], [kinds]], ...]. JMnedict is CC BY-SA 4.0 (EDRDG); the 2020 edition in jamdict-data 1.5.
"""

import json
import random
import re
import sqlite3
import sys
import zlib
from collections import Counter, defaultdict

import dictionary as d
from rules import SENTENCES, load

HAN = "[一-鿿㐀-䶿々]"
db, data, known, out, test = sys.argv[1:]
c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
gold, kinds = defaultdict(set), defaultdict(set)
for name, reading in c.execute("select k.text, r.text from NEKanji k join NEKana r on k.idseq = r.idseq"):
    if re.fullmatch(HAN + "{2,6}", name):
        gold[name].add(d.hira(reading).replace(" ", "").replace("・", ""))
for name, kind in c.execute("select k.text, t.text from NEKanji k join NETranslation n on k.idseq = n.idseq join NETransType t on t.tid = n.id"):
    if name in gold:
        kinds[name].add(kind)
for t, lab in load(data, SENTENCES):
    for ch, x in zip(t, lab):
        if x is not None:
            d.freq.setdefault(ch, Counter())[x] += 1
split = d.splitter(d.freq, d.kanjidic(c))
stat, held = Counter(), []
with open(out, "w", encoding="utf-8") as f:
    for name in sorted(gold):
        if zlib.crc32(name.encode()) % 10 == 0:
            held.append(name)
            continue
        for r in sorted(gold[name]):
            labels = split(name, r)
            stat["split" if labels else "not split"] += 1
            if labels:
                f.write(json.dumps({"t": name, "s": d.pieces(name, labels, {0})}, ensure_ascii=False) + "\n")
runs = {r[a:b] for p in known.split(",") for t, _ in load(p) for r in re.findall(HAN + "+", t) for a in range(len(r)) for b in range(a + 2, min(len(r), a + 6) + 1)}
held = [n for n in held if n not in runs]
random.seed(7)
random.shuffle(held)
json.dump([[n, sorted(gold[n]), sorted(kinds[n])] for n in held], open(test, "w", encoding="utf-8"), ensure_ascii=False)
print(dict(stat), len(held), "names to test on")
