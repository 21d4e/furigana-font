"""Does a reading change when a line of text wraps inside a word? Measured in Chromium, and simulated with HarfBuzz.

usage: wrap_check.py font.ttf labelled.jsonl     (font.ttf and font.ttf.names.json from make_font.py)

Every reading glyph gets its own advance, so a page can tell readings from widths (as --probe does). Paragraphs of five test
sentences are laid out on one line and wrapped at several widths, and the reading of every kanji is compared.
"""
import json
import os
import subprocess
import sys

import uharfbuzz as hb
from fontTools.ttLib import TTFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/common")
from rules import SENTENCES, is_han, load

path, data = sys.argv[1:3]
names = json.load(open(path + ".names.json"))["names"]
probe = os.path.abspath(path)[:-4] + "-probe.ttf"
f = TTFont(path)
cmap, hm = f.getBestCmap(), f["hmtx"]
by = {}  # (character, advance) -> reading
for g, r in names.items():
    if "." not in g:  # a kanji under the ruby of the one before it: the base font's own glyph
        continue
    ch, kind = chr(int(g[1:].split(".")[0], 16)), g.split(".")[1]
    adv = 1000 if kind == "def" else 990 if kind == "keep" else 1000 + int(kind[1:])
    hm[g] = (adv, hm[g][1])
    assert (ch, adv) not in by
    by[ch, adv] = r
    plain = f["glyf"][g].components[0].glyphName
    if plain in names:
        assert (ch, 980) not in by or by[ch, 980] == "~"
        hm[plain] = (980, hm[plain][1])
        by[ch, 980] = "~"
f.save(probe)

test = [(t, lab) for t, lab in load(data, 20000, SENTENCES) if all(ord(c) in cmap for c in t) and not any(c.isdigit() for c in t)][:3000]
paras = [("".join(t for t, _ in test[i : i + 5]), [x for _, lab in test[i : i + 5] for x in lab]) for i in range(0, len(test), 5)]
json.dump([t for t, _ in paras], open(probe + ".json", "w"), ensure_ascii=False)
res = json.loads(subprocess.run(["node", HERE + "/wrap_check.js", probe, probe + ".json"], check=True, capture_output=True, text=True).stdout)

font = hb.Font(hb.Face(hb.Blob.from_file_path(probe)))


def shape(t):
    b = hb.Buffer()
    b.add_str(t)
    b.guess_segment_properties()
    hb.shape(font, b, {})
    out = [0] * len(t)
    for i, p in zip(b.glyph_infos, b.glyph_positions):
        out[i.cluster] += p.x_advance
    return out


def pieces(t, starts):
    return [w for a, b in zip(starts, starts[1:] + [len(t)]) for w in shape(t[a:b])]


def report(label, base, got, starts):
    kan = changed = near = split = split_changed = was = now = bare0 = bare1 = lines = 0
    ex = []
    for (t, lab), b, g, st in zip(paras, base, got, starts):
        lines += len(st)
        cuts = {s for s in st if s and is_han(t[s - 1]) and is_han(t[s])}
        split += len(cuts)
        hit = set()
        for i, c in enumerate(t):
            if (c, b[i]) not in by:
                continue
            assert (c, g[i]) in by, (c, b[i], g[i])
            kan += 1
            r0, r1 = by[c, b[i]], by[c, g[i]]
            if lab[i] is not None:
                was += r0 not in (lab[i], "?")  # "?": shown without a reading (HIDE)
                now += r1 not in (lab[i], "?")
                bare0 += r0 == "?"
                bare1 += r1 == "?"
            if r0 != r1:
                changed += 1
                n = min(st, key=lambda s: min(abs(i - s), abs(i - s + 1)))
                near += min(abs(i - n), abs(i - n + 1)) <= 2
                hit |= {s for s in cuts if abs(i - s) <= 3}
                if len(ex) < 6:
                    ex.append(f"{t[max(0, n - 3):n]}|{t[n:n + 3]} {c}: {r0}→{r1}")
        split_changed += len(hit)
    print(f"{label}: {lines} lines, {split} breaks between two kanji ({split_changed} change a reading); {changed} of {kan} kanji change "
          f"({near} within 2 of a break); wrong reading shown {was} -> {now}, no reading shown {bare0} -> {bare1}")  # fmt: skip
    if ex:
        print("    " + "  ".join(ex))


print("Chromium", res["version"], f"- {len(paras)} paragraphs, {sum(len(t) for t, _ in paras)} characters")
base = res["one line"]["w"]
hb_base = [shape(t) for t, _ in paras]
for k, v in res.items():
    if k in ("version", "one line"):
        continue
    report(f"Chromium, {k}", base, v["w"], v["starts"])
    if "auto-phrase" not in k:
        report(f"  if whole lines were shaped one by one (HarfBuzz), {k}", hb_base, [pieces(t, s) for (t, _), s in zip(paras, v["starts"])], v["starts"])
