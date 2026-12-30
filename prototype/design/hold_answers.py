"""A development set whose right answers are the data set's own, not Mecari's: every tenth sentence of the two texts the rules were never taught
(web-2 and wikipedia-2 of the data set, here newcc and newwiki) is set aside; the rest stays for teaching.

usage: hold_answers.py folder out-folder      folder: of dataset_take.py -> out-folder/{ccdev,wikidev,cctaught,wikitaught}.jsonl
Sentences are chosen by their text, so that a sentence met twice stays on one side."""

import json
import sys
import zlib

folder, out = sys.argv[1:]
for name, many, to in (("newcc", 60000, "cc"), ("newwiki", 53500, "wiki")):
    n = [0, 0]
    with open(f"{folder}/{name}.jsonl", encoding="utf-8") as f, open(f"{out}/{to}dev.jsonl", "w", encoding="utf-8") as dev, open(f"{out}/{to}taught.jsonl", "w", encoding="utf-8") as taught:
        for i, line in enumerate(f):
            t = json.loads(line)["t"]
            if i >= many or not t:
                continue
            k = zlib.crc32(t.encode()) % 10 == 0
            (dev if k else taught).write(line)
            n[k] += 1
    print(f"{name}: {n[1]} sentences set aside, {n[0]} left to teach")
