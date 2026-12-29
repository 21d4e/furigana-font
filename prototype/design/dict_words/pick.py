"""Common words whose reading the dictionaries agree on but Mecari misread, so that the fonts never learnt them.

usage: pick.py gsub-folder jamdict.db build-folder texts.jsonl[:first:last],... out.jsonl      (texts: the data set's checked sentences)
Left out: words with several readings, words that are also a name read otherwise, words the checked sentences mostly read otherwise,
and words that cannot be split into kanji. Every fifth word is marked "held": it is not taught, only measured."""

import json
import re
import sqlite3
import sys
import zlib
from collections import Counter, defaultdict

gsub, db, build, texts, out = sys.argv[1:]
sys.path[:0] = [gsub + "/common"]
from kana import canon

hira = lambda s: "".join(chr(ord(c) - 96) if "ァ" <= c <= "ヶ" else c for c in s)  # noqa: E731
rows, gold, kinds = {}, defaultdict(set), defaultdict(set)
for src in ("words", "sudachi", "mozc"):
    for line in open(f"{build}/{src}.jsonl", encoding="utf-8"):
        d = json.loads(line)
        gold[d["t"]] |= {canon(hira(r).replace(" ", "")) for r in d["gold"]}
        kinds[d["t"]].add(d.get("kind") or "common")
        r = rows.setdefault(d["t"], {"src": [], "same": False, "common": False})
        r["src"].append(src)
        r["same"] |= d["same"]
        r["common"] |= bool(d["common"])
        r.setdefault("mecari", d["s"])
        if "alt" in d:
            r.setdefault("alt", d["alt"])
name = defaultdict(set)
c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
for t, r in c.execute("select k.text, r.text from NEKanji k join NEKana r on k.idseq = r.idseq"):
    if t in rows:
        name[t].add(canon(hira(r).replace(" ", "").replace("・", "")))
n, todo = Counter(), {}
for t, r in rows.items():
    if "common" not in kinds[t] or r["same"]:
        continue
    n["Mecari never agrees"] += 1
    if len(gold[t]) > 1:
        n["several readings"] += 1
    elif "alt" not in r:
        n["not split"] += 1
    elif name[t] - gold[t] or kinds[t] - {"common"}:
        n["also a name"] += 1
    else:
        todo[t] = r | {"t": t, "s": r["alt"], "seen": Counter()}
han = re.compile("[一-鿿㐀-䶿々〆ヶ]")
size = sorted({len(t) for t in todo}, reverse=True)
for p in texts.split(","):
    path, *cut = p.split(":")
    lines = open(path, encoding="utf-8").read().splitlines()[slice(*[int(x) if x else None for x in [*cut, ""][:2]])]
    for line in lines:
        d = json.loads(line)
        t, at, start, i = d["t"], {}, set(), 0
        for w, r, b in d["s"]:
            at[i] = (len(w), r or w)
            if b:
                start.add(i)
            i += len(w)
        start.add(i)
        for i in sorted(start):
            for m in size:
                w = t[i : i + m]
                if w in todo and i + m in start:
                    j, said = i, ""
                    while j < i + m and j in at:
                        said += at[j][1]
                        j += at[j][0]
                    if j == i + m:
                        todo[w]["seen"][canon(hira(said))] += 1
                    break
with open(out, "w", encoding="utf-8") as f:
    for t, r in sorted(todo.items()):
        want = next(iter(gold[t]))
        total, good = sum(r["seen"].values()), r["seen"][want]
        n["seen in the checked sentences"] += total > 0
        n["places"] += total
        n["places read as the dictionary does"] += good
        if total and good < 0.8 * total:
            n["the sentences read it otherwise"] += 1
            r["drop"] = True
        else:
            n["kept"] += 1
        r |= {"gold": want, "held": zlib.crc32(t.encode()) % 5 == 0, "seen": dict(r["seen"])}
        del r["alt"]
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
for k, v in n.items():
    print(f"{v:8,} {k}")
