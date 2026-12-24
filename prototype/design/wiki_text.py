"""Sentences of the Japanese Wikipedia as training text (wiki40b, CC BY-SA; the text is not kept in this repository).

usage: wiki_text.py wiki40b-train.tfrecord-00000-of-00016|slice.jsonl,slice.jsonl,... count out-prefix [prefix-of-test-text ...]
  https://storage.googleapis.com/tfds-data/datasets/wiki40b/ja/1.3.0/   (one file of 16, 135 MB, holds more than enough)
  slices: any part (curl -r from-to) of the files of ABEJA CC JA, web pages from Common Crawl: https://registry.opendata.aws/abeja-cc-ja/
Writes prefix.txt and prefix.gold.jsonl for other_text.py label. At most 5 sentences from an article; sentences of the test texts are left out.
"""

import json
import random
import re
import struct
import sys

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/feasibility/distill")
from distill import is_han


def articles(path):  # -> the paragraphs of each article or page
    if "," in path or not "tfrecord" in path:  # slices of ABEJA CC JA: the first and last line of a slice are cut off
        for p in path.split(","):
            for line in open(p, encoding="utf-8", errors="ignore"):
                try:
                    yield json.loads(line)["content"].split("\n")
                except (ValueError, KeyError, TypeError):
                    pass
        return
    with open(path, "rb") as f:
        while head := f.read(12):
            data = f.read(struct.unpack("<Q", head[:8])[0])
            f.read(4)
            yield [x.split("_START_")[0].replace("_NEWLINE_", "\n") for x in data.decode("utf-8", "ignore").split("_START_PARAGRAPH_")[1:]]


src, count, out, *tests = sys.argv[1:]
tested = {re.sub(r"\W", "", x) for p in tests for x in open(p + ".txt", encoding="utf-8")}
rnd = random.Random(1)
found, seen = [], set()
for a in articles(src):
    got = []
    for para in a:
        for s in re.findall(r"[^。\n]+。", para):
            if 10 <= len(s) <= 100 and any(map(is_han, s)) and ("tfrecord" in src or re.search("[ぁ-ん]", s)) and re.fullmatch(r"[ぁ-ゖァ-ヺー一-鿿㐀-䶿々、。・「」『』（）()0-9０-９A-Za-zＡ-Ｚａ-ｚ％%.,，．〜～−\-/／：:！？!?]+", s) and s.count("（") == s.count("）") and s.count("「") == s.count("」"):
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
