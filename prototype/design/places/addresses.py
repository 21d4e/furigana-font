"""Place names of addresses with their readings (Geolonia, CC BY 4.0): what to teach and what to keep for testing.

usage: addresses.py latest.csv jamdict.db labelled.jsonl build-folder out-folder      (from prototype/)
Kept from teaching: a fifth of the names of three characters or more that no taught word or name holds, and every name that holds one of those.
out: cities.jsonl (cities, wards, towns, villages, counties, prefectures, and the same without 市 and so on: 福生市, 福生), teach.jsonl (names not taught before), again.jsonl (names already taught), test.json [[name, [readings], kind]]
kind: new = never taught; known = the name is taught already (whole); city = prefecture, city, ward, town or village (many are taught);
place, name = of jmnedict-test.json (the part nothing was chosen by), only what neither the old nor the new names hold"""

import csv
import json
import os
import random
import re
import sqlite3
import sys
import zlib
from collections import Counter, defaultdict

sys.path[:0] = ["design", "feasibility/distill"]
import dictionary as d
from distill import load

path, db, data, build, out = sys.argv[1:]
HAN = "[一-鿿㐀-䶿々]"
gold, city, main = defaultdict(set), set(), defaultdict(set)
for r in list(csv.reader(open(path, encoding="utf-8")))[1:]:
    parts = [(r[1], r[2]), (r[8], r[9])]
    m = re.fullmatch("(.+?郡)?(.+)", r[5]), re.fullmatch("(.+?グン)?(.+)", r[6])
    parts += list(zip(m[0].groups(), m[1].groups())) if bool(m[0][1]) == bool(m[1][1]) else [(r[5], r[6])]
    for i, (a, b) in enumerate(parts):
        if not a or not b:
            continue
        a = re.sub("[〇一二三四五六七八九十]+丁目$", "", a)
        b = d.hira(re.sub("[ 　]*[0-9０-９]+$", "", b)).replace(" ", "").replace("　", "")
        if re.search(HAN, a) and re.fullmatch("[ぁ-ゖー]+", b) and re.fullmatch(f"(?:{HAN}|[ぁ-ゖァ-ヶー])+", a):
            gold[a].add(b)
            if i != 1:
                city.add(a)
                main[a].add(b)
for t, lab in load(data, 130000):
    for ch, x in zip(t, lab):
        if x is not None:
            d.freq.setdefault(ch, Counter())[x] += 1
split = d.splitter(d.freq, d.kanjidic(sqlite3.connect(f"file:{db}?mode=ro", uri=True)))
taught, runs = set(), set()
for p in ("words-all", "names-all", "jmnedict"):
    for line in open(f"{build}/{p}.jsonl", encoding="utf-8"):
        t = json.loads(line)["t"]
        taught.add(t)
for t in taught:
    for a in range(len(t)):
        for b in range(a + 2, len(t) + 1):
            if t[a:b] in gold:
                runs.add(t[a:b])
new = sorted(t for t in gold if t not in runs and t not in taught)
held = {t for t in new if len(t) > 2 and zlib.crc32(t.encode()) % 5 == 0}
holds = lambda t: any(t[a:b] in held for a in range(len(t)) for b in range(a + 3, len(t) + 1))  # noqa: E731
n = Counter()
shown = set(taught)
files = {k: open(os.path.join(out, k + ".jsonl"), "w", encoding="utf-8") for k in ("teach", "again")}
for t in sorted(gold):
    if holds(t):
        n["kept from teaching"] += 1
        continue
    for r in sorted(gold[t]):
        lab = split(t, r)
        n["split" if lab else "not split"] += 1
        if lab:
            k = "again" if t in taught else "teach"
            n[k] += 1
            shown.add(t)
            files[k].write(json.dumps({"t": t, "s": d.pieces(t, lab, {0})}, ensure_ascii=False) + "\n")
END = {"市": ("し",), "区": ("く",), "町": ("ちょう", "まち"), "村": ("むら", "そん"), "郡": ("ぐん",), "県": ("けん",), "府": ("ふ",)}
for t in sorted(main.copy()):  # without the last character; 札幌市厚別区 -> 札幌市, 厚別区 are not taken apart
    for r in sorted(main[t]):
        e = next((e for e in END.get(t[-1], ()) if r.endswith(e)), None)
        if e and len(t) > 2:
            main[t[:-1]].add(r[: -len(e)])
with open(os.path.join(out, "cities.jsonl"), "w", encoding="utf-8") as f:
    for t in sorted(main):
        for r in sorted(main[t]):
            if not holds(t) and (lab := split(t, r)):
                f.write(json.dumps({"t": t, "s": d.pieces(t, lab, {0})}, ensure_ascii=False) + "\n")
                n["cities"] += 1
            else:
                n["cities not split or kept"] += 1
rows = [[t, sorted(gold[t]), "city" if t in city else "new" if t in held else "known"] for t in sorted(gold) if t in held or t in taught or t in city]
runs = {t[a:b] for t in shown for a in range(len(t)) for b in range(a + 2, min(len(t), a + 6) + 1)}
rows += [[t, g, "place" if "place" in k else "name"] for t, g, k in json.load(open(f"{build}/jmnedict-test.json"))[13000:] if t not in runs]
random.seed(7)
random.shuffle(rows)
# whole addresses as people write them: prefecture, city, town
full = {}
for r in csv.reader(open(path, encoding="utf-8")):
    a = re.sub("[〇一二三四五六七八九十]+丁目$", "", r[8])
    if a in gold and r[1] in gold and r[2] and r[6] and r[9]:
        for c in {d.hira(r[2] + r[6] + x).replace(" ", "").replace("　", "") for x in gold[a]}:
            full.setdefault((r[1] + r[5] + a, "address, new" if a in held else "address"), set()).add(c)
whole = [[t, sorted(g), k] for (t, k), g in full.items()]
for k, m in (("address", 6000), ("address, new", 99999)):
    rows += random.sample(x := [y for y in whole if y[2] == k], min(m, len(x)))
json.dump(rows, open(os.path.join(out, "test.json"), "w", encoding="utf-8"), ensure_ascii=False)
print(len(gold), "names;", len(new), "never taught;", dict(n), Counter(k for *_, k in rows))
