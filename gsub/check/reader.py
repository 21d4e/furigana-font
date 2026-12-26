"""What a finished font shows, asked of the font itself with HarfBuzz."""

import json
import sys

import uharfbuzz as hb

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/common")
from views import chromium_runs


def reader(path):
    """-> (reading of every character when the font sees the whole line, the same with Chromium's runs, the characters it has).
    None: no kanji of the font, "?": no ruby, "~": under the ruby of the kanji before"""
    names = json.load(open(path + ".names.json"))["names"]
    font = hb.Font(hb.Face(hb.Blob.from_file_path(path)))
    order = [font.glyph_to_string(i) for i in range(font.face.glyph_count)]
    read = [names.get(g) for g in order]

    def shape(text):
        b = hb.Buffer()
        b.add_str(text)
        b.guess_segment_properties()
        hb.shape(font, b, {})
        out = [None] * len(text)
        for g in b.glyph_infos:
            if read[g.codepoint] is not None:
                out[g.cluster] = read[g.codepoint]
        return out

    runs = lambda t: [r for a, b in chromium_runs(t) for r in shape(t[a:b])]  # noqa: E731
    return shape, runs, set(font.face.unicodes)
