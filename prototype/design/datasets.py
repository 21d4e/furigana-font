"""What is in each data file: lines, kanji, how many of these carry a reading. usage: datasets.py file.jsonl ...   (docs/datasets.md)"""

import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor

HAN = re.compile("[一-鿿㐀-䶿々]")


def count(path):
    n = kanji = read = agree = checked = 0
    for line in open(path, encoding="utf-8"):
        d = json.loads(line)
        n += 1
        kanji += len(HAN.findall(d["t"]))
        for s in d.get("s", ()):
            if HAN.match(s[0]) and len(s[0]) >= 1 and s[1] not in ("", "∅"):
                read += len(HAN.findall(s[0]))
        if "same" in d:
            checked += 1
            agree += d["same"]
    return path, n, kanji, read, checked, agree


if __name__ == "__main__":
    print("file lines kanji kanji-with-a-reading same-as-the-dictionary")
    with ProcessPoolExecutor(2) as pool:
        for p, n, k, r, c, a in pool.map(count, sys.argv[1:]):
            print(p, f"{n:,}", f"{k:,}", f"{r / max(k, 1):.1%}", f"{a / c:.1%}" if c else "-")
