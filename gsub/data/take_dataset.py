"""The teaching text of the private data set behind the fonts, in the form and under the names the programs here read.

usage: take_dataset.py dataset-folder old-folder out-folder      old-folder: the texts used until now, for what must not have changed
dataset-folder: a checkout, or only its train/ and train-net/. The test lines behind the teaching lines (labelled.jsonl from line 130,001 on, the
dev lines of new-cc and new-wikipedia) are taken from old-folder as they are. Lines the data set has emptied stay, as empty lines, so that line numbers hold."""

import json
import sys
from collections import Counter

NAMES = {"labelled": ("train/tatoeba", 130000), "wikipedia": ("train/wikipedia", None), "cc": ("train/web", None), "novel-taught": ("train/novels", None),
         "new-cc": ("train-net/web", 60000), "new-wikipedia": ("train-net/wikipedia", 53500)}  # fmt: skip

if __name__ == "__main__":
    new, old, out = sys.argv[1:]
    for name, (path, end) in NAMES.items():
        a = open(f"{old}/{name}.jsonl", encoding="utf-8").read().splitlines()
        b = open(f"{new}/{path}.jsonl", encoding="utf-8").read().splitlines()
        assert len(b) == (end or len(a)), (name, len(b), len(a))
        n = Counter()
        for x, y in zip(a, b):
            if x == y:
                continue
            x, y = json.loads(x), json.loads(y)
            if not y["t"]:
                n["emptied"] += 1
                continue
            assert x["t"] == y["t"], (name, "the text itself differs")
            n["sentences"] += 1
            n["pieces"] += sum(p != q for p, q in zip(x["s"], y["s"])) if len(x["s"]) == len(y["s"]) else 1
            n["cut otherwise"] += len(x["s"]) != len(y["s"])
        with open(f"{out}/{name}.jsonl", "w", encoding="utf-8") as f:
            f.write("\n".join(b + a[len(b) :]) + "\n")
        print(f"{name}: {len(b)} lines taken, {len(a) - len(b)} test lines kept; changed: {dict(n)}", flush=True)
