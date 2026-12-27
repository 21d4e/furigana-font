"""What the helper program needs of the font: the rules, without any drawing.  usage: reader_font.py num.ttf outdir    (num.ttf from number_font.py)

outdir/reader.ttf.gz   the advance of a kanji is the number of its reading (0: it has none), all else is 0 wide
outdir/probe.woff2     for tests: every reading of a kanji has its own advance, 1000 + its number (999: no number, ruby of its own)
outdir/font.woff2      the font itself
"""

import gzip
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

from fontTools.ttLib import TTFont
from fontTools.ttLib.sfnt import SFNTWriter


def job(kind, src, out):
    number = json.load(open(src + ".numbers.json"))
    f = TTFont(src)
    hm = f["hmtx"]
    if kind == "font":
        name = "font.woff2"
    elif kind == "probe":
        name = "probe.woff2"
        for g, n in number.items():
            hm[g] = (1000 + n if n else 999, hm[g][1])
    else:
        name = "reader.ttf.gz"
        for g in f.getGlyphOrder():
            hm[g] = (0, 0)
        for g, n in number.items():
            hm[g] = (n, 0)
    path = f"{out}/{name}"
    if kind == "reader":
        raw = out + "/reader.ttf"
        f.recalcBBoxes = False
        f.save(raw)
        g, small = TTFont(raw), out + "/reader-small.ttf"
        keep = ("head", "hhea", "maxp", "hmtx", "cmap", "GSUB", "GDEF")
        with open(small, "wb") as file:
            w = SFNTWriter(file, len(keep))
            for t in keep:
                w[t] = g.reader[t]
            w.close()
        os.remove(raw)
        os.rename(small, raw)
        with open(raw, "rb") as a, gzip.GzipFile(path, "wb", 9, mtime=0) as b:
            b.write(a.read())
    else:
        f.flavor = "woff2"
        f.save(path)
    return path, os.path.getsize(path)


if __name__ == "__main__":
    src, out = sys.argv[1:]
    os.makedirs(out, exist_ok=True)
    with ProcessPoolExecutor(3) as pool:
        for r in [pool.submit(job, k, src, out) for k in ("reader", "probe", "font")]:
            print(*r.result(), flush=True)
