"""Fonts side by side: time to shape a line, and size.  usage: compare.py texts.jsonl[:n] font.ttf ...    (interleaved, best of ROUNDS)"""

import os
import sys
import time

import uharfbuzz as hb
from attention import ML

sys.path[:0] = [ML + "/../common"]
from rules import load

spec, *paths = sys.argv[1:]
path, _, n = spec.partition(":")
lines = [t for t, _ in load(path)[: int(n or 1500)]]
fonts = [hb.Font(hb.Face(hb.Blob.from_file_path(p))) for p in paths]


def run(font):
    t = time.perf_counter()
    for s in lines:
        b = hb.Buffer()
        b.add_str(s)
        b.guess_segment_properties()
        hb.shape(font, b, {})
    return time.perf_counter() - t


best = [min(x) for x in zip(*[[run(f) for f in fonts] for _ in range(int(os.environ.get("ROUNDS", 5)))])]
chars = sum(map(len, lines))
for p, t in zip(paths, best):
    print(f"{p.rsplit('/', 1)[-1]:28} {1000 * t / len(lines):.3f} ms a line, {1e6 * t / chars:.1f} us a character; {os.path.getsize(p):,} bytes")
