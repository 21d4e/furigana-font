"""Sentences of the Japanese Wikipedia as training text (wiki40b, CC BY-SA; the text is not kept in this repository).

usage: wiki_text.py wiki40b-train.tfrecord-00000-of-00016 count out-prefix [prefix-of-test-text ...]
  https://storage.googleapis.com/tfds-data/datasets/wiki40b/ja/1.3.0/   (one file of 16, 135 MB, holds more than enough)
Writes prefix.txt and prefix.gold.jsonl for other_text.py label. At most 5 sentences from an article; sentences of the test texts are left out.
"""

import json
import random
import re
import struct
import sys

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/feasibility/distill")
from distill import is_han


def articles(path):
    with open(path, "rb") as f:
        while head := f.read(12):
            data = f.read(struct.unpack("<Q", head[:8])[0])
            f.read(4)
            yield data.decode("utf-8", "ignore")


src, count, out, *tests = sys.argv[1:]
tested = {re.sub(r"\W", "", x) for p in tests for x in open(p + ".txt", encoding="utf-8")}
rnd = random.Random(1)
found, seen = [], set()
for a in articles(src):
    got = []
    for para in a.split("_START_PARAGRAPH_")[1:]:
        para = para.split("_START_")[0].replace("_NEWLINE_", "\n")
        for s in re.findall(r"[^。\n]+。", para):
            if 10 <= len(s) <= 100 and any(map(is_han, s)) and re.fullmatch(r"[ぁ-ゖァ-ヺー一-鿿㐀-䶿々、。・「」『』（）()0-9０-９A-Za-zＡ-Ｚａ-ｚ％%.,，．〜～−\-/／：:！？!?]+", s) and s.count("（") == s.count("）") and s.count("「") == s.count("」"):
                k = re.sub(r"\W", "", s)
                if k not in seen and k not in tested:
                    seen.add(k)
                    got.append(s)
    found += rnd.sample(got, min(5, len(got)))
rnd.shuffle(found)
print(f"{len(found)} sentences found, {min(int(count), len(found))} kept")
with open(out + ".txt", "w", encoding="utf-8") as f, open(out + ".gold.jsonl", "w", encoding="utf-8") as g:
    for s in found[: int(count)]:
        f.write(s + "\n")
        g.write(json.dumps({"t": s, "g": []}, ensure_ascii=False) + "\n")
