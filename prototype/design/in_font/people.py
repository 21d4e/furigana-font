"""Readers against readings corrected by people, word by word on whole lines, and what a second opinion could do for the teacher (Mecari).
usage: people.py tiny-cli small.bin prefix [prefix ...]      FONTS=name=font.ttf,...: fonts beside them.  prefix as in ../other_text.py"""

import os
import subprocess
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from other_text import KANA, hira, is_han, reader, spoken, teacher, verdict, words


def main(cli, model, *prefixes):
    fonts = {k: reader(v)[0] for k, v in (x.split("=") for x in filter(None, os.environ.get("FONTS", "").split(",")))}
    for prefix in prefixes:
        data = [(g, s) for g, s in teacher(prefix) if s]
        out = subprocess.run([cli, model], input="\n".join(g["t"] for g, _ in data), capture_output=True, text=True, check=True).stdout.split("\n")
        count, pair, n = {}, Counter(), 0
        for (g, toks), line in zip(data, out):
            t = g["t"]
            net = [x or None for x in line.split("\t")]
            shown = {"small": net, **{k: f(t) for k, f in fonts.items()}}
            for a, b, gold, said in words(g["g"], toks):
                s = t[a:b]
                if not any(map(is_han, s)) or not all(is_han(c) or KANA.fullmatch(hira(c)) for c in s) or not gold or not all(map(KANA.fullmatch, map(hira, gold))):
                    continue
                n += 1
                v = {"Mecari": verdict(said if KANA.fullmatch(hira(said)) else None, gold)}
                v.update((k, verdict(spoken(t, r, a, b), gold)) for k, r in shown.items())
                for k, x in v.items():
                    count.setdefault(k, Counter())[x] += 1
                pair[v["Mecari"], v["small"]] += 1
        print(f"== {prefix.rsplit('/', 1)[-1]}: {n} words with kanji, whole line; right / sound only / wrong / bare")
        for k, c in count.items():
            print(f"  {k:12}" + " / ".join(f"{c[x] / n:.2%}" for x in ("right", "sound only", "wrong", "bare")))
        m = sum(c for (a, _), c in pair.items() if a == "wrong")
        print(f"  where Mecari is wrong ({m}): " + ", ".join(f"small {b} {pair['wrong', b] / m:.0%}" for b in ("right", "sound only", "wrong", "bare")))
        m = sum(c for (a, _), c in pair.items() if a == "right")
        print(f"  where Mecari is right ({m}): " + ", ".join(f"small {b} {pair['right', b] / m:.2%}" for b in ("right", "sound only", "wrong", "bare")))


if __name__ == "__main__":
    main(*sys.argv[1:])
