"""Set a quarter of all teaching data aside. A font made without it shows how the rules err on what they never saw.

usage: hold_out.py out-dir name=texts.jsonl[:first n lines] ...      -> out-dir/name.taught.jsonl (3/4), out-dir/name.unseen.jsonl (1/4)
"""

import json
import sys
import zlib
from itertools import islice

out, *parts = sys.argv[1:]
for p in parts:
    name, spec = p.split("=")
    path, _, many = spec.partition(":")
    n = [0, 0]
    with open(path, encoding="utf-8") as f, open(f"{out}/{name}.taught.jsonl", "w", encoding="utf-8") as a, open(f"{out}/{name}.unseen.jsonl", "w", encoding="utf-8") as b:
        for line in islice(f, int(many) if many else None):
            k = zlib.crc32(json.loads(line)["t"].encode()) % 4 == 0  # by its text, so that a sentence met twice stays on one side
            (a, b)[k].write(line)
            n[k] += 1
    print(f"{name}: {n[0]} taught, {n[1]} set aside")
