"""Does the font say what the tables say, and nothing else?  usage: net_check.py before.ttf after.ttf tables.npz names.json texts.jsonl ...

before/after: a font without and with net_layer.py (after ruby_layout.py or not). Kanji with ruby must not change; kanji without must show the answer
of the tables where there is one (a run of two, or a reading over several kanji, may be tidied away by SPREAD and PAIR and is counted apart).
names.json as in runnet_eval.py: whole names against another dictionary. At the end the time for each character.
"""

import json
import sys
import time

import uharfbuzz as hb

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from chromium_view import chromium_runs
from distill import is_han, load
from kana import canon
from runnet import Tables

before, after, tables, names_path, *texts = sys.argv[1:]
net = Tables(tables)


class Font:
    def __init__(self, path):
        self.f = hb.Font(hb.Face(hb.Blob.from_file_path(path)))
        self.names = json.load(open(path + ".names.json"))["names"]

    def shape(self, t):
        b = hb.Buffer()
        b.add_str(t)
        b.guess_segment_properties()
        hb.shape(self.f, b)
        return b

    def read(self, t):
        out, adv = [None] * len(t), 0
        for i, p in zip(self.shape(t).glyph_infos, self.shape(t).glyph_positions):
            g = self.f.glyph_to_string(i.codepoint)
            adv += p.x_advance
            if is_han(t[i.cluster]) and g in self.names and not g.startswith("ruby"):
                out[i.cluster] = self.names[g]
        return out, adv


a, b = Font(before), Font(after)
has = {}  # kanji -> the readings the font can draw
for g, r in a.names.items():
    if g[0] == "u" and "." in g:
        has.setdefault(chr(int(g[1:].split(".")[0], 16)), set()).add(r)
kana = lambda r: "" if r in (None, "~", "?") else r.split("/")[0]  # noqa: E731
for path in texts:
    lines = [(t, l) for t, l in load(path)[-20000:]][:4000]
    for view in ("whole line", "Chromium"):
        c = dict(ruby_changed=0, as_tables=0, no_glyph=0, not_as_tables=0, tidied=0, width=0)
        score = {"before": [0, 0, 0], "after": [0, 0, 0]}
        for t, lab in lines:
            for lo, hi in [(0, len(t))] if view == "whole line" else chromium_runs(t):
                s = t[lo:hi]
                (x, wx), (y, wy) = a.read(s), b.read(s)
                c["width"] += wx != wy
                p = 0
                for i in range(len(s) + 1):
                    if i == len(s) or not is_han(s[i]):
                        run = s[p:i]
                        for j in range(p, i):
                            if x[j] not in ("?", None):
                                c["ruby_changed"] += x[j] != y[j]
                            elif x[j] == "?" and len(run) > 1:
                                want = net.read(run, j - p)[0]
                                if y[j] == (want or "?"):
                                    c["as_tables"] += 1
                                elif want not in has.get(run[j - p], ()):
                                    c["no_glyph"] += 1
                                elif len(run) == 2 or "/" in (want or "") or y[j] == "~" or "~" in y[p:i]:
                                    c["tidied"] += 1
                                else:
                                    c["not_as_tables"] += 1
                        p = i + 1
                for r, got in (("before", x), ("after", y)):
                    for g, want in zip(got, lab[lo:hi]):
                        if want and g is not None:
                            score[r][2 if g == "?" else int(g != want)] += 1
        print(path.rsplit("/", 1)[-1], view, c, "  right/wrong/bare", score, flush=True)
names = json.load(open(names_path))
for label, f in (("before", a), ("after", b)):
    n = [0, 0, 0]
    for name, readings, *_ in names:
        got = f.read(name)[0]
        n[2 if "?" in got or None in got else int(canon("".join(map(kana, got))) not in {canon(r) for r in readings})] += 1
    print(f"names of another dictionary, {label}: {n[0] / sum(n):.2%} right {n[1] / sum(n):.2%} wrong {n[2] / sum(n):.2%} without some ruby, of {sum(n)}")
lines = [t for t, _ in load(texts[0])[:1500]]
times = {"before": [], "after": []}
for _ in range(5):
    for label, f in (("before", a), ("after", b)):
        t0 = time.perf_counter()
        for t in lines:
            f.shape(t)
        times[label].append(1e6 * (time.perf_counter() - t0) / sum(map(len, lines)))
print("HarfBuzz us/char, median of 5:", {k: round(sorted(v)[2], 2) for k, v in times.items()})
