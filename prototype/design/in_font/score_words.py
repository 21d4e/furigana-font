"""Names and dictionary words read by the engine, scored as gsub/check/names_check.py and words_check.py score fonts.
usage: score_words.py tiny-cli model.bin names.json:start:end words.jsonl typeface.ttf"""

import json
import subprocess
import sys
from collections import Counter

from attention import ML

sys.path.insert(0, ML + "/../common")
from kana import canon
from rules import is_han

cli, model, names, words, face = sys.argv[1:]


def ask(lines):
    out = subprocess.run([cli, model], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True).stdout.split("\n")
    return [[x for x in line.split("\t") if x] for line in out]


def verdict(got, gold):
    if "?" in got or not any(r != "~" for r in got):
        return "bare"
    return "right" if canon("".join(r.split("/")[0] for r in got if r != "~")) in {canon(g) for g in gold} else "wrong"


path, a, b = names.split(":")
rows = [(n, g) for n, g, *_ in json.load(open(path))[int(a) : int(b)]]
c = Counter(verdict(x, g) for x, (_, g) in zip(ask([n for n, _ in rows]), rows))
print("names not taught: " + ", ".join(f"{k} {c[k] / len(rows):.1%}" for k in ("right", "wrong", "bare")) + f" of {len(rows)}")
import uharfbuzz as hb

have = set(hb.Face(hb.Blob.from_file_path(face)).unicodes)
rows = [d for d in map(json.loads, open(words, encoding="utf-8")) if all(map(is_han, d["t"])) and all(ord(x) in have for x in d["t"]) and d["same"] and d.get("kind") == "common"]
c = Counter(verdict(x, d["gold"]) for x, d in zip(ask([d["t"] for d in rows]), rows))
print("common words: " + ", ".join(f"{k} {c[k] / len(rows):.1%}" for k in ("right", "wrong", "bare")) + f" of {len(rows)}")
