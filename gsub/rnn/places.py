"""Every kanji of the texts: the characters beside it, the reading it should have, and the reading a font shows there.

usage: places.py font.ttf numbering.npz out.npz name=texts.jsonl[:first[:last]] ...
For each name four columns:
  win   the numbers of 4 characters before, the kanji, 4 after (numbering.py)
  y     the slot of the right reading, -1 = the kanji has no slot for it
  rule  the slot of the reading the font shows; TOP = no ruby, TOP + 1 = a reading without a slot
  view  0 = the font was given the whole line, 1 = Chromium's runs
ALONE=1: for the font without rules (../rnn-only). font.ttf is then the typeface; the font shows no ruby anywhere.
"""

import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "../common"), os.path.join(HERE, "../check")]
from forked import forked
from rules import BARE, is_han, load
from views import chromium_runs

W = 4  # characters on each side
PART = 3000  # texts


def read_places(spec):
    """"places.npz:name" -> win, y, rule, view, of the places whose right reading has a slot"""
    path, name = spec.rsplit(":", 1)
    f = np.load(path)
    y = f[name + ".y"]
    at = np.flatnonzero(y >= 0)
    return f[name + ".win"][at], y[at].astype(int), f[name + ".rule"][at].astype(int), f[name + ".view"][at]


def main(font, numbering, out, *parts):
    # not at the top: the Python that has PyTorch reads places too, and may not have these
    from fontTools.ttLib import TTFont
    from reader import reader

    z = np.load(numbering)
    cand, kana, chars = z["cand"], z["kana"], {str(c): i + 2 for i, c in enumerate(z["chars"])}
    top = cand.shape[1]
    slot = {(c, str(kana[p])[1:]): j for c, i in chars.items() for j, p in enumerate(cand[i]) if p >= 0}
    if os.environ.get("ALONE"):
        have = TTFont(font).getBestCmap()
        shape = lambda t: [BARE if is_han(c) and ord(c) in have else None for c in t]  # noqa: E731
    else:
        shape = reader(font)[0]
    todo = []
    for p in parts:
        name, spec = p.split("=")
        path, *cut = spec.split(":")
        texts = load(path)[slice(*[int(x) if x else None for x in [*cut, ""][:2]])]
        todo += [(name, texts[i : i + PART]) for i in range(0, len(texts), PART)]

    def job(n):
        rows = []
        for text, labels in todo[n][1]:
            for view, cuts in enumerate(([(0, len(text))], chromium_runs(text))):
                for a, b in cuts:
                    t = text[a:b]
                    if not any(map(is_han, t)):
                        continue
                    got = shape(t)
                    for i, c in enumerate(t):
                        right = labels[a + i]
                        if right in (None, BARE) or c not in chars or cand[chars[c], 0] < 0 or got[i] is None:
                            continue
                        win = [chars.get(t[j], 1) if 0 <= j < len(t) else 0 for j in range(i - W, i + W + 1)]
                        rows.append((*win, slot.get((c, right), -1), top if got[i] == BARE else slot.get((c, got[i]), top + 1), view))
        return np.array(rows, np.int16).reshape(-1, 2 * W + 4)

    got = {}
    for (name, _), rows in zip(todo, forked(job, len(todo))):
        got.setdefault(name, []).append(rows)
    save = {}
    for name, rows in got.items():
        rows = np.concatenate(rows)
        y, rule, view = (rows[:, 2 * W + 1 + k].astype(np.int8) for k in range(3))
        save |= {name + ".win": rows[:, : 2 * W + 1], name + ".y": y, name + ".rule": rule, name + ".view": view}
        for v, title in enumerate(("whole line", "Chromium")):
            a, b = y[view == v], rule[view == v]
            print(f"{name}, {title}: {len(a)} kanji; right {np.mean(a == b):.2%}, wrong {np.mean((a != b) & (b != top)):.2%}, bare {np.mean(b == top):.2%}", flush=True)
    np.savez(out, **save)


if __name__ == "__main__":
    main(*sys.argv[1:])
