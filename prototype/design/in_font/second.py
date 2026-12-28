"""A second opinion for the teacher: where the small Transformer reads a word otherwise and is surer than a threshold, its reading is taken,
or the ruby is left out. Against readings corrected by people, whole lines.  usage: second.py tiny-cli small.bin prefix [prefix ...]"""

import os
import subprocess
import sys
from collections import Counter

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from other_text import KANA, canon, hira, is_han, teacher, verdict, words

SEE = 4


def rows(cli, model, prefix):
    """(word, Mecari's reading, the network's, how sure, verdict of each, position in the corpus)"""
    data = [(g, s) for g, s in teacher(prefix) if s]
    ask = []
    for g, _ in data:
        c = [ord(x) for x in g["t"]]
        at = lambda i: c[i] if 0 <= i < len(c) else 0  # noqa: E731, B023
        ask += [" ".join(map(str, [c[i]] + [at(i - k) for k in range(1, SEE + 1)] + [at(i + k) for k in range(1, SEE + 1)])) for i, x in enumerate(g["t"]) if is_han(x)]
    out = iter(subprocess.run([cli, model, "one"], input="\n".join(ask), capture_output=True, text=True, check=True).stdout.split("\n"))
    for g, toks in data:
        t = g["t"]
        r = [next(out).split("\t") if is_han(x) else None for x in t]
        for a, b, gold, said in words(g["g"], toks):
            s = t[a:b]
            if not any(map(is_han, s)) or not all(is_han(c) or KANA.fullmatch(hira(c)) for c in s) or not gold or not all(map(KANA.fullmatch, map(hira, gold))):
                continue
            mine = "".join(("か" if c in "ヶヵ" else hira(c)) if r[i] is None else "" if r[i][1] == "0" else r[i][0] for i, c in enumerate(s, a))
            sure = min(float(r[i][2]) for i in range(a, b) if r[i])
            said = said if KANA.fullmatch(hira(said)) else None
            yield s, said, mine, sure, verdict(said, gold), verdict(mine or None, gold), "/".join(sorted(gold))


def main(cli, model, *prefixes):
    for p in prefixes:
        R = list(rows(cli, model, p))
        n, sure = len(R), np.array([r[3] for r in R])
        other = np.array([r[1] is None or canon(r[1]) != canon(r[2]) for r in R])
        a, b = np.array([r[4] for r in R]), np.array([r[5] for r in R])
        print(f"== {p.rsplit('/', 1)[-1]}: {n} words; Mecari wrong {np.mean(a == 'wrong'):.2%}, right {np.mean(a == 'right'):.2%}; they differ at {other.mean():.2%}")
        for c in (0.5, 0.67, 0.75, 0.82, 0.88, 0.92, 0.95, 0.97, 0.99):
            m = other & (sure > c)
            v = np.where(m, b, a)
            fixed, broken = (m & (a != "right") & (b == "right")).sum(), (m & (a == "right") & (b != "right")).sum()
            print(f"  surer than {c}: {m.sum():5} changed, {fixed} fixed, {broken} broken; right {np.mean(v == 'right'):.2%}, wrong {np.mean(v == 'wrong'):.2%}"
                  f"   | left out instead: wrong {np.mean((a == 'wrong') & ~m):.2%}, bare {np.mean(m):.2%}")
        for take, hide in ((0.92, 0.75), (0.92, 0.67), (0.95, 0.75), (0.88, 0.75)):
            m, h = other & (sure > take), other & (sure > hide) & (sure <= take)
            v = np.where(m, b, a)
            print(f"  taken above {take}, left out from {hide}: right {np.mean((v == 'right') & ~h):.2%}, wrong {np.mean((v == 'wrong') & ~h):.2%}, bare {np.mean(h | (v == 'bare')):.2%}")
        best = np.where(other & (sure > 0.92), b, a)  # how sure is the gain? sentences would be fairer than words; words are close enough here
        gain = (a == "wrong").astype(int) - (best == "wrong").astype(int)
        r = np.random.default_rng(0)
        g = [gain[r.integers(0, n, n)].mean() for _ in range(1000)]
        print(f"  fewer wrong at 0.92: {gain.mean():.2%} [{np.quantile(g, 0.025):.2%}, {np.quantile(g, 0.975):.2%}]")
        for name, w in (("fixed", (a == "wrong") & (b == "right")), ("broken", (a == "right") & (b == "wrong"))):
            k = Counter((r[0], r[1], r[2]) for r, x in zip(R, w & other & (sure > 0.88)) if x)
            print(f"  most often {name} (0.88): " + "  ".join(f"{s} {x}→{y} {c}" for (s, x, y), c in k.most_common(22)))


if __name__ == "__main__":
    main(*sys.argv[1:])
