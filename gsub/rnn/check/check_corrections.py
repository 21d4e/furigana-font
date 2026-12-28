"""Does a corrected font do what the table of corrections says?  usage: check_corrections.py rules.ttf corrected.ttf corrections.json texts.jsonl[:first n lines]

rules.ttf: the same font without the table; it gives the readings the table corrects. Every kanji is read whole line and in Chromium's runs.
Texts with characters the typeface lacks are left out.
"""

import json
import sys
from collections import Counter

GSUB = __file__.rsplit("/", 3)[0]
sys.path[:0] = [GSUB + "/common", GSUB + "/check"]
from reader import reader
from rules import BARE, is_han, load, runs
from views import chromium_runs

before, after, corrections, spec = sys.argv[1:]
d = json.load(open(corrections, encoding="utf-8"))
(one, _, have), two = reader(before), reader(after)[0]
answers = {c: {(r, a, b): to for r, a, b, to in t["answers"]} for c, t in d["table"].items()}

alone = all(r == BARE for rs in answers.values() for r, _, _ in rs)  # the font of ../net-only, without rules


def state(c, k, near):
    """near: the text on this side, nearest first"""
    side, groups, unknown = d["table"][c][("left", "right")[k]], d["groups"][k], d["unknown"][k]
    if not near:
        return side["own"][0]
    g = [groups.get(x, unknown) for x in near[:2]]
    for part, key in (("x2", near[:2]), ("g2", ",".join(map(str, g)))):
        if len(near) > 1 and key in side[part]:
            return side[part][key]
    for part, key in (("x1", near[0]), ("g1", str(g[0]))):
        if key in side[part]:
            return side[part][key][len(near) > 1]
    return side["own"][1]


def model(text, rules):
    out = []
    for i, (c, r) in enumerate(zip(text, rules)):
        if r and c in answers:
            a, b = state(c, 0, text[:i][::-1]), state(c, 1, text[i + 1 :])
            r = answers[c].get((r, a, b), answers[c].get((r, a, -1), r))  # -1: the default of the left state
        out.append(r)
    i = 0
    while alone and i < len(out):  # SPREAD: the ruby of a whole word lies over all its kanji, or it goes
        n = int(out[i].split("/")[1]) if out[i] and "/" in out[i] else 1
        if n > 1 and len(text) >= i + n and all(map(is_han, text[i : i + n])):
            out[i + 1 : i + n] = ["~" if r else r for r in out[i + 1 : i + n]]
            i += n
        else:
            out[i] = BARE if n > 1 else out[i]
            i += 1
    for a, b in runs(text):  # PAIR
        if b - a == 2 and any(r in (None, BARE) for r in out[a:b]):
            out[a:b] = [BARE if r and r != "~" else r for r in out[a:b]]
    return out


path, _, many = spec.partition(":")
count, differ = Counter(), []
for line, _ in load(path, int(many) if many else None):
    if not all(ord(c) in have for c in line):
        continue
    for a, b in [(0, len(line)), *chromium_runs(line)]:
        t = line[a:b]
        if any(map(is_han, t)):
            rules, got = one(t), two(t)
            for i, (r, want, g) in enumerate(zip(rules, model(t, rules), got)):
                if r is not None:
                    count["corrected" if want != r else "left as the rules read it"] += 1
                    if g != want:
                        differ.append(f"{t[max(0, i - 4) : i]}[{t[i]}]{t[i + 1 : i + 5]} rules {r}, table {want}, font {g}")
print(f"font == table: {count.total() - len(differ)}/{count.total()} kanji; " + ", ".join(f"{k}: {n}" for k, n in count.items()), *differ[:10], sep="\n  ")
sys.exit(bool(differ))
