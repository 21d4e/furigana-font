"""Does ruby look the same in both fonts, and does the Wasm font use the free space of a line properly?

usage: check.py gsub.ttf wasm.ttf build/check SET ...

build/check/{rs-shaped,rs-spans}/SET.jsonl is what wasm/check/check_model.sh wrote for the Wasm font.
The fonts find readings in different ways. Compared is the ruby that both show, the same kana over the same characters, where the
characters beside it leave it the same room in both. It has to have the same size and height; the GSUB font chooses among finished
shapes and the Wasm font works out the place, so the widths differ; but the Wasm font's kana may be narrower only down to SQUEEZE.
Exits with 1 if that is not so, if the Wasm font changes the width of a line, if two rubies meet in it, if one reaches too far, or
if one reaches over its neighbours without having become narrower first.
(gsub/check/ruby_check.py looks at the GSUB font.)
"""

import json
import sys
from collections import Counter

import uharfbuzz as hb
from fontTools.ttLib import TTFont
from ruby_style import REACH, SIZE, SQUEEZE

NEAR = 0.02  # em: the Wasm font has its kana in steps of 0.01


class Font:
    def __init__(self, path):
        f = TTFont(path)
        self.order, self.glyf, self.em = f.getGlyphOrder(), f["glyf"], f["head"].unitsPerEm
        self.char = {g: chr(c) for c, g in f.getBestCmap().items()}
        self.hb = hb.Font(hb.Face(hb.Blob.from_file_path(path)))
        self.drawn = {}

    def shape(self, text, shapers=None):
        """[(glyph id, advance, character it belongs to)]"""
        b = hb.Buffer()
        b.add_str(text)
        b.guess_segment_properties()
        hb.shape(self.hb, b, shapers=shapers)
        return [(i.codepoint, p.x_advance, i.cluster) for i, p in zip(b.glyph_infos, b.glyph_positions, strict=True)]

    def kana(self, gid):
        """the ruby a glyph draws: [(kana, x, width, y, height)] in em"""
        if gid not in self.drawn:
            g = self.glyf[self.order[gid]]
            parts = [c for c in g.components if hasattr(c, "transform")] if g.isComposite() else []
            self.drawn[gid] = [(self.char[c.glyphName], c.x / self.em, c.transform[0][0], c.y / self.em, c.transform[1][1]) for c in parts if c.y > self.em / 2]
        return self.drawn[gid]


def rows(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line, strict=False) for line in f]


def in_gsub(font, names, text):
    """{(first character, last + 1): kana as in Font.kana, from the first character}: the ruby stands in front of its kanji"""
    out, glyphs = {}, font.shape(text)
    for (gid, adv, at), (after, *_) in zip(glyphs, glyphs[1:], strict=False):
        if adv == 0 and font.kana(gid):
            _, _, n = names[font.order[after]].partition("/")
            out[at, at + int(n or 1)] = font.kana(gid)
    return out


def in_wasm(font, glyphs, reads):
    """the same of a line of shape_json, with meter's [[first, last + 1, kana]]; and all kana as (left, right) in the line.
    meter leaves ー out: such a line gives nothing to compare"""
    pen, kana = 0, []
    for gid, adv, dx, _ in glyphs:
        kana += [(c, x + (pen + dx) / font.em, w, y, h) for c, x, w, y, h in font.kana(gid)] if adv == 0 else []
        pen += adv
    out, i = {}, 0
    for b, e, r in reads if "".join(k[0] for k in kana) == "".join(r for *_, r in reads) else []:
        out[b, e] = [(c, x - b, w, y, h) for c, x, w, y, h in kana[i : i + len(r)]]
        i += len(r)
    return out, sorted((x, x + w) for _, x, w, _, _ in kana)


def closed(ruby):
    """characters that no other ruby may reach over"""
    return {i for (b, e), kana in ruby.items() if e - b > 1 or len(kana) > 1 for i in range(b, e)}


def main(gsub, wasm, work, *sets):
    a, b, c, wrong = Font(gsub), Font(wasm), Counter(), []
    with open(gsub + ".names.json") as f:
        names = json.load(f)["names"]
    for name in sets:
        for shaped, spans in zip(rows(f"{work}/rs-shaped/{name}.jsonl"), rows(f"{work}/rs-spans/{name}.jsonl"), strict=True):
            text = shaped["t"]
            plain = b.shape(text, ["ot"])
            rb, kana = in_wasm(b, shaped["g"], spans["r"])
            c["lines left out: ruby with ー"] += bool(spans["r"] and not rb)
            c["lines"] += 1
            c["lines whose width changed"] += sum(g[1] for g in shaped["g"]) != sum(g[1] for g in plain)
            c["kana that meet"] += sum(y[0] < x[1] - 0.002 for x, y in zip(kana, kana[1:], strict=False))
            if any(g[1] != b.em for g in plain) or len(plain) != len(text):
                continue  # in_wasm takes every character to be 1 em wide
            ra = in_gsub(a, names, text)
            ca, cb = closed(ra), closed(rb)
            for (i, j), kb in rb.items():
                far = max(-kb[0][1], kb[-1][1] + kb[-1][2] - (j - i))
                c["rubies that reach over a neighbour"] += far > 0.002
                c["em they reach, together"] += max(-kb[0][1], 0) + max(kb[-1][1] + kb[-1][2] - (j - i), 0)
                c["rubies that reach too far"] += far > REACH + 0.002
                c["rubies that reach before they are narrower"] += far > 0.002 and kb[0][2] > SQUEEZE * SIZE + 0.002
            for (i, j), kb in rb.items():
                ka = ra.get((i, j))
                if not ka or [k[0] for k in ka] != [k[0] for k in kb] or (i - 1 in ca) != (i - 1 in cb) or (j in ca) != (j in cb):
                    continue
                c["rubies compared"] += 1
                c["of 3 or more kana"] += len(kb) > 2
                w = kb[0][2]
                if any(abs(p[k] - q[k]) > 0.001 for p, q in zip(ka, kb, strict=True) for k in (3, 4)) or w < min(ka[0][2], SQUEEZE * SIZE) - NEAR:
                    wrong.append((text, i, [tuple(round(v, 3) for v in k[1:]) for k in ka], [tuple(round(v, 3) for v in k[1:]) for k in kb]))
                elif w > ka[0][2] + NEAR:
                    c["wider in the Wasm font"] += 1
                elif w < ka[0][2] - NEAR:
                    c["narrower in the Wasm font"] += 1
                else:
                    c["as wide"] += 1
                    c["in the same place, too"] += all(abs(p[1] - q[1]) < NEAR for p, q in zip(ka, kb, strict=True))
                c["narrow in the GSUB font"] += ka[0][2] < SIZE - 0.001
                c["narrow in the Wasm font"] += w < SIZE - 0.001
    c["different"] = len(wrong)  # the first five are printed
    print(*(f"{k}: {v:.6g}" for k, v in c.items()), sep="\n")
    print(*wrong[:5], sep="\n")
    return bool(wrong or c["lines whose width changed"] or c["kana that meet"] or c["rubies that reach too far"] or c["rubies that reach before they are narrower"] or not c["rubies compared"])


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
