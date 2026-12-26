"""How well does a font read text that is not Tatoeba?  usage: score_text.py font.ttf labelled.jsonl prefix [prefix ...]

prefix: made by gsub/data/other_text.py. Where the corpus has readings by people, whole words are scored by them, for the teacher and for the font;
then every text per kanji against the teacher. A word is a morpheme of the corpus; morphemes the teacher reads as one are taken together, for
every reader alike. Words with digits or Latin letters in them are left out. "sound only": the reading differs from the corpus in voicing or
a doubled consonant alone.
"""

import json
import re
import sys
from collections import Counter

HERE = __file__.rsplit("/", 2)[0]  # gsub/
sys.path[:0] = [HERE + "/common", HERE + "/data"]
from kana import canon
from other_text import teacher, words
from reader import reader
from rules import SENTENCES, is_han, load

hira = lambda s: "".join(chr(ord(c) - 96) if "ァ" <= c <= "ヶ" else c for c in s)  # noqa: E731
KANA = re.compile("[ぁ-ゖー]+")
VOICE = str.maketrans("がぎぐげござじずぜぞだぢづでどばびぶべぼぱぴぷぺぽ", "かきくけこさしすせそたちつてとはひふへほはひふへほ")
sound = lambda s: re.sub("[っつちくき]", "っ", canon(s).translate(VOICE))  # noqa: E731


def verdict(got, gold):
    if got is None:
        return "bare"
    if canon(got) in {canon(g) for g in gold}:
        return "right"
    return "sound only" if sound(got) in {sound(g) for g in gold} else "wrong"


def spoken(text, rs, a, b):
    """kana the font shows over text[a:b]; None if a kanji there is bare"""
    out = ""
    for i in range(a, b):
        if is_han(text[i]):
            if rs[i] in (None, "?"):
                return None
            out += "" if rs[i] == "~" else rs[i].split("/")[0]
        else:
            out += hira(text[i])
    return out


def score(path, known, prefix):
    whole, runs, have = reader(path)
    count, diff, missing, kanji = {k: Counter() for k in ("teacher", "whole line", "Chromium")}, {k: Counter() for k in ("teacher", "Chromium")}, Counter(), 0
    fresh, both = {True: Counter(), False: Counter()}, Counter()
    for g, toks in teacher(prefix):
        t = g["t"]
        kanji += sum(map(is_han, t))
        missing.update(c for c in t if is_han(c) and ord(c) not in have)
        if toks is None:
            continue
        w, r = whole(t), runs(t)
        for a, b, gold, said in words(g["g"], toks):
            s = t[a:b]
            if not any(map(is_han, s)) or not all(is_han(c) or KANA.fullmatch(hira(c)) for c in s) or not gold or not all(map(KANA.fullmatch, map(hira, gold))):
                continue
            v = {"teacher": verdict(said if KANA.fullmatch(hira(said)) else None, gold)}
            shown = spoken(t, r, a, b)
            v["whole line"], v["Chromium"] = verdict(spoken(t, w, a, b), gold), verdict(shown, gold)
            for k in v:
                count[k][v[k]] += 1
            fresh[s in known]["%s" % v["Chromium"]] += 1
            both[v["teacher"] == "right", v["Chromium"]] += 1
            for k, x in (("teacher", said), ("Chromium", shown)):
                if v[k] == "wrong":
                    diff[k][s, "/".join(sorted(gold)), x] += 1
    n = count["teacher"].total()
    print(f"== {prefix.rsplit('/', 1)[1]}: {n} words with kanji; {kanji} kanji in the text, {missing.total()} ({missing.total() / kanji:.2%}) not in the font: {''.join(c for c, _ in missing.most_common(30))}")
    line = lambda c: ", ".join(f"{k} {c[k] / c.total():.1%}" for k in ("right", "sound only", "wrong", "bare"))  # noqa: E731
    for k, c in count.items():
        print(f"  {k:10} against the corpus: {line(c)}")
    for k, c in fresh.items():
        print(f"  Chromium, words {'seen in training text' if k else 'never seen'} ({c.total()}): {line(c)}")
    print(f"  Chromium, wrong: {both[True, 'wrong']} where the teacher is right, {both[False, 'wrong']} where it is not")
    for k, c in diff.items():
        print(f"  most often wrong, {k}: " + "  ".join(f"{s} {x}(corpus {g}) {m}" for (s, g, x), m in c.most_common(25)))


def score_kanji(path, name, data):
    """per kanji against the teacher, as the builder's own check"""
    whole, runs, have = reader(path)
    for label, f in (("whole line", whole), ("Chromium", runs)):
        c, part = Counter(), Counter()
        for t, lab in data:
            got = f(t)
            for i, x in enumerate(lab):
                if x is not None and ord(t[i]) in have:
                    c["bare" if got[i] in (None, "?") else "right" if got[i] == x else "wrong"] += 1
            for m in re.finditer(r"[一-鿿㐀-䶿々]{2,}", t):
                h = [got[i] in (None, "?") for i in range(*m.span())]
                part["part" if 0 < sum(h) < len(h) else "other"] += 1
        shown = c["right"] + c["wrong"]
        print(f"  {name:12} {label:10} {c.total()} kanji: ruby on {shown / c.total():.1%}, of it unlike the teacher {c['wrong'] / shown:.2%}; compounds partly bare {part['part'] / part.total():.1%}")


if __name__ == "__main__":
    path, data, *prefixes = sys.argv[1:]
    train = load(data, SENTENCES)
    known = set()
    for t, _ in train:
        for m in re.finditer(r"[一-鿿㐀-䶿々]+", t):
            known.update(m[0][a:b] for a in range(len(m[0])) for b in range(a + 1, min(len(m[0]), a + 6) + 1))
    # a word counts as seen if its stretch of kanji is somewhere in the sentences the font learned from

    class Seen:
        def __contains__(self, s):
            return all(m[0] in known for m in re.finditer(r"[一-鿿㐀-䶿々]+", s))

    for p in prefixes:
        if any(json.loads(x)["g"] for x in open(p + ".gold.jsonl", encoding="utf-8")):  # pages without readings by people: below only
            score(path, Seen(), p)
    print("== per kanji, against the teacher")
    score_kanji(path, "Tatoeba", load(data, 20000, SENTENCES))
    for p in prefixes:
        score_kanji(path, p.rsplit("/", 1)[1], load(p + ".jsonl"))
