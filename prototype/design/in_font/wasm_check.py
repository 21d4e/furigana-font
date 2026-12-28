"""Does the Wasm font show in HarfBuzz what the engine says?  usage: wasm_check.py tiny-cli model.bin shaped.jsonl        (what wasm/check/meter.c prints) [font.ttf shape.jsonl]"""

import json
import subprocess
import sys

cli, model, shaped = sys.argv[1:4]
rows = [json.loads(x) for x in open(shaped, encoding="utf-8")]
out = subprocess.run([cli, model], input="\n".join(r["t"] for r in rows) + "\n", capture_output=True, text=True, check=True).stdout.split("\n")
alike, rubies, bad = 0, 0, []
for r, line in zip(rows, out):
    want = []
    for i, x in enumerate(line.split("\t")):
        if x not in ("", "?", "~"):
            kana, _, n = x.partition("/")
            want.append([i, i + int(n or 1), kana])
    got = [[a, b, k] for a, b, k in r["r"]]
    rubies += len(want)
    same = got == want
    alike += same
    if not same:
        bad.append((r["t"][:20], [x for x in want if x not in got][:3], [x for x in got if x not in want][:3]))
print(f"{alike} of {len(rows)} lines alike, {rubies} rubies; {bad[:4]}")
if len(sys.argv) > 4:  # font.ttf, and what wasm/check/shape_json.c printed: is the text itself untouched?
    import uharfbuzz as hb

    font, alike, n = hb.Font(hb.Face(hb.Blob.from_file_path(sys.argv[4]))), 0, 0
    for x in open(sys.argv[5], encoding="utf-8"):
        r = json.loads(x)
        b = hb.Buffer()
        b.add_str(r["t"])
        b.guess_segment_properties()
        hb.shape(font, b, {})  # this HarfBuzz has no Wasm: the plain text
        plain = [(g.codepoint, p.x_advance) for g, p in zip(b.glyph_infos, b.glyph_positions)]
        alike += plain == [(g, a) for g, a, _, _ in r["g"] if a]
        n += 1
    print(f"text as without ruby, letters and widths: {alike} of {n} lines")
