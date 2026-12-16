"""Throwaway: shape text with HarfBuzz and print the reading each kanji got."""
import json, sys
import uharfbuzz as hb
path = sys.argv[1]
names = json.load(open(path + ".names.json"))
font = hb.Font(hb.Face(hb.Blob.from_file_path(path)))
for line in open(sys.argv[2], encoding="utf-8").read().split("\n"):
    if not line.strip(): continue
    buf = hb.Buffer(); buf.add_str(line); buf.guess_segment_properties(); hb.shape(font, buf)
    out = []
    for info in buf.glyph_infos:
        n = font.glyph_to_string(info.codepoint)
        out.append(names.get(n) or line[info.cluster])
    print("".join(out))
