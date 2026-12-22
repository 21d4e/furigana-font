"""Joins dictionary.py's outputs into one training file: words the teacher reads as the dictionary does, each once.

usage: merge_words.py words.jsonl sudachi.jsonl raw_folder common.jsonl with_names.jsonl units.txt
  common.jsonl: JMdict's words and SudachiDict's common ones; with_names.jsonl: also its undivided names (split mode A; units.txt lists them)
  the names alone, for build_combined.py's NAMES: grep '"kind"' with_names.jsonl | grep -v '"kind": "common"' > names.jsonl
"""

import csv
import glob
import json
import sys

jm, su, raw, common, names, units_path = sys.argv[1:]
units = {r[4] for n in ("small", "core", "notcore") for r in csv.reader(open(glob.glob(f"{raw}/{n}_lex*.csv")[0], encoding="utf-8")) if r[14] == "A" and 2 <= len(r[4]) <= 8}
open(units_path, "w", encoding="utf-8").write("\n".join(sorted(units)))
seen, n = set(), [0, 0]
with open(common, "w", encoding="utf-8") as a, open(names, "w", encoding="utf-8") as b:
    for path in (jm, su):
        for line in open(path, encoding="utf-8"):
            d = json.loads(line)
            is_name = d.get("kind", "common") != "common"
            if not d["same"] or d["t"] in seen or is_name and d["t"] not in units:
                continue
            seen.add(d["t"])
            b.write(line)
            n[1] += 1
            if not is_name:
                a.write(line)
                n[0] += 1
print(n)
