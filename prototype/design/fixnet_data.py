"""Places for fixnet.py: the characters beside each kanji, the teacher's reading, and what the font itself shows there.

usage: fixnet_data.py font.ttf lut-data.npz out.npz name=texts.jsonl[:start:end] ...
The font must not have been taught the texts, or its mistakes there would be too few. Characters and readings are numbered as in
lut-data.npz (lutnet_data.py). Columns: win (4 before, itself, 4 after), y (place of the reading among the kanji's readings, -1 = not one),
rule (the same for the font's reading; TOP = no ruby, TOP + 1 = a reading not among them), view (0 whole line, 1 Chromium)."""

import multiprocessing as mp
import sys

import numpy as np

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from chromium_view import chromium_runs
from distill import is_han, load
from other_text import reader

W = 4
font, base, out, *parts = sys.argv[1:]
z = np.load(base)
cand, kana, chars = z["cand"], z["kana"], {str(c): i + 2 for i, c in enumerate(z["chars"])}
TOP = cand.shape[1]
slot = {}
for c, i in chars.items():
    for j, p in enumerate(cand[i]):
        if p >= 0:
            slot[c, str(kana[p])[1:]] = j


def job(n):
    global shape
    if "shape" not in globals():
        shape = reader(font)[0]
    win, y, rule, view = [], [], [], []
    for text, labels in todo[n][1]:
        for v, cuts in enumerate(([(0, len(text))], chromium_runs(text))):
            for a, b in cuts:
                t = text[a:b]
                if not any(map(is_han, t)):
                    continue
                got = shape(t)
                for i, c in enumerate(t):
                    lab = labels[a + i]
                    if lab in (None, "?") or not is_han(c) or c not in chars or cand[chars[c], 0] < 0 or got[i] is None:
                        continue
                    win.append([chars.get(t[j], 1) if 0 <= j < len(t) else 0 for j in range(i - W, i + W + 1)])
                    y.append(slot.get((c, lab), -1))
                    rule.append(TOP if got[i] == "?" else slot.get((c, got[i]), TOP + 1))
                    view.append(v)
    return todo[n][0], [np.array(x, d) for x, d in ((win, np.int16), (y, np.int8), (rule, np.int8), (view, np.int8))]


todo = []
for p in parts:
    name, spec = p.split("=")
    path, *cut = spec.split(":")
    texts = load(path)[slice(*[int(x) if x else None for x in cut or [""]])] if len(cut) != 1 else load(path)[int(cut[0]) :]
    todo += [(name, texts[i : i + 3000]) for i in range(0, len(texts), 3000)]
got = {}
with mp.get_context("fork").Pool(2) as pool:
    for name, cols in pool.imap(job, range(len(todo))):
        got.setdefault(name, []).append(cols)
res = {f"{n}.{k}": np.concatenate(c) for n, xs in got.items() for k, c in zip(("win", "y", "rule", "view"), zip(*xs))}
np.savez(out, **res)
for n in got:
    y, r, v = res[n + ".y"], res[n + ".rule"], res[n + ".view"]
    for k, title in enumerate(("whole line", "Chromium")):
        a, b = y[v == k], r[v == k]
        print(f"{n}, {title}: {len(a)} kanji; right {np.mean(a == b):.2%}, wrong {np.mean((a != b) & (b != TOP)):.2%}, bare {np.mean(b == TOP):.2%}", flush=True)
