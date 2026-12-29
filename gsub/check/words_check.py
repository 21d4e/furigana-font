"""Whole dictionary words shaped alone with the font itself, scored by the dictionary's readings.  usage: words_check.py words.jsonl font.ttf [font.ttf ...]

learned: the teacher agrees (or would have: only if the font was built with that dictionary) with the dictionary, so the word was in the training text. not learned: the teacher disagrees (a hard set).
"""

import json
import sys
from collections import Counter, defaultdict

import uharfbuzz as hb

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/common")
from kana import canon
from rules import is_han

words = [d for d in map(json.loads, open(sys.argv[1], encoding="utf-8")) if all(map(is_han, d["t"]))]
for path in sys.argv[2:]:
    names = json.load(open(path + ".names.json"))["names"]
    f = hb.Font(hb.Face(hb.Blob.from_file_path(path)))
    order = [f.glyph_to_string(i) for i in range(f.face.glyph_count)]
    have = set(f.face.unicodes)
    res = defaultdict(Counter)
    for d in words:
        if not all(ord(c) in have for c in d["t"]):
            continue
        b = hb.Buffer()
        b.add_str(d["t"])
        b.guess_segment_properties()
        hb.shape(f, b, {})
        got = [None] * len(d["t"])  # by character: beside a kanji stand its ruby and glyphs that only carry numbers, which have no reading
        for g in b.glyph_infos:
            if (r := names.get(order[g.codepoint])) is not None:
                got[g.cluster] = r
        bare = [r in (None, "?") for r in got]
        kana = "".join("" if r in (None, "~", "?") else r.split("/")[0] for r in got)
        k = "all bare" if all(bare) else "partly bare" if any(bare) else "right" if canon(kana) in {canon(g) for g in d["gold"]} else "wrong"
        kind = f", {d['kind']}" if "kind" in d else ""  # SudachiDict's words
        for s in (("learned" if d["same"] else "not learned") + kind, *(["learned, common words"] if d["same"] and d["common"] else [])):
            res[s][k] += 1
    print(path)
    for s, c in sorted(res.items()):
        n = c.total()
        print(f"  {s} ({n}): " + ", ".join(f"{k} {c[k] / n:.1%}" for k in ("right", "wrong", "partly bare", "all bare")))
