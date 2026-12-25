"""Set a quarter of all teaching data aside, so that a network can learn how the rules err on what they never saw.
usage: hold_out.py out-dir name=texts.jsonl[:first n lines] ...      -> name.taught.jsonl (3/4), name.unseen.jsonl (1/4)"""

import json
import sys
import zlib
from itertools import islice

out, *parts = sys.argv[1:]
for p in parts:
    name, spec = p.split("=")
    path, _, many = spec.partition(":")
    n = [0, 0]
    with open(path) as f, open(f"{out}/{name}.taught.jsonl", "w") as a, open(f"{out}/{name}.unseen.jsonl", "w") as b:
        for line in islice(f, int(many) if many else None):
            k = zlib.crc32(json.loads(line)["t"].encode()) % 4 == 0
            (a, b)[k].write(line)
            n[k] += 1
    print(name, *n)
