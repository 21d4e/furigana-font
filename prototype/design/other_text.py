"""How does the font read text that is not Tatoeba? Two corpora with readings corrected by people (Kyoto University): KWDLC (web pages,
their first three sentences) and the Wikipedia Annotated Corpus (CC BY-SA 4.0). Their text is not kept in this repository.

usage: other_text.py list <corpus folder> out-prefix                 writes prefix.gold.jsonl and prefix.txt (one sentence per line)
       mecari-cli build/mecari-rs.bin prefix.txt > prefix.rs.jsonl   what the teacher reads
       other_text.py label labelled.jsonl jamdict.db prefix          writes prefix.jsonl, the teacher's reading per kanji, as labelled.jsonl
       other_text.py score font.ttf labelled.jsonl prefix [prefix ...]
A word is a morpheme of the corpus; morphemes the teacher reads as one are taken together, for every reader alike. Words with digits or
Latin letters in them are left out. "sound only": the reading differs from the corpus in voicing or a doubled consonant alone.
"""

import glob
import itertools
import json
import re
import sys
from collections import Counter

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from distill import is_han, load
from kana import canon

hira = lambda s: "".join(chr(ord(c) - 96) if "ァ" <= c <= "ヶ" else c for c in s)  # noqa: E731
half = lambda s: "".join(chr(ord(c) - 0xFEE0) if re.match("[０-９Ａ-Ｚａ-ｚ]", c) else c for c in s)  # noqa: E731
KANA = re.compile("[ぁ-ゖー]+")


def corpus(folder):
    skip = {x.strip() for f in glob.glob(folder + "/id/inappropriate.id") for x in open(f)}
    seen = set()
    for f in sorted(glob.glob(folder + "/knp/**/*.knp", recursive=True)):
        if f.rsplit("/", 1)[1][:-4] in skip:
            continue
        toks = []
        for line in open(f, encoding="utf-8"):
            if line.startswith(("# ", "* ", "+ ")):
                continue
            if not line.startswith("EOS"):
                p = line.rstrip("\n").split(" ")
                toks.append((half(p[0]), p[1]))
                continue
            t = "".join(w for w, _ in toks)
            if any(map(is_han, t)) and len(t) <= 200 and not re.search(r"\s", t) and t not in seen:
                seen.add(t)
                yield {"t": t, "g": toks}
            toks = []


def teacher(prefix):
    for a, b in zip(open(prefix + ".gold.jsonl", encoding="utf-8"), open(prefix + ".rs.jsonl", encoding="utf-8"), strict=True):
        g, r = json.loads(a), json.loads(b)
        ok = sum(len(x[0]) for x in r["s"]) == len(g["t"])
        yield g, [(x[0], x[1]) for x in r["s"]] if ok else None


def words(gold, toks):
    """[(start, end, [corpus readings], teacher's reading)] over the shortest stretches where both have a boundary"""
    out, i, j, a, pa, pb, R, T = [], 0, 0, 0, 0, 0, [], []
    while i < len(gold) or j < len(toks):
        if pa <= pb and i < len(gold):
            pa += len(gold[i][0])
            R.append(gold[i][1])
            i += 1
        else:
            pb += len(toks[j][0])
            T.append(toks[j][1])
            j += 1
        if pa == pb:
            opts = [r.split("/") for r in R]
            rs = {"".join(x) for x in itertools.product(*opts)} if sum(len(o) > 1 for o in opts) < 6 else set()
            out.append((a, pa, rs, "".join(T).replace(" ", "")))
            a, R, T = pa, [], []
    return out


VOICE = str.maketrans("がぎぐげござじずぜぞだぢづでどばびぶべぼぱぴぷぺぽ", "かきくけこさしすせそたちつてとはひふへほはひふへほ")
sound = lambda s: re.sub("[っつちくき]", "っ", canon(s).translate(VOICE))  # noqa: E731


def verdict(got, gold):
    if got is None:
        return "bare"
    if canon(got) in {canon(g) for g in gold}:
        return "right"
    return "sound only" if sound(got) in {sound(g) for g in gold} else "wrong"


def chromium_runs(text):
    """as in build_combined.py"""
    script = lambda c: "han" if is_han(c) else "kana" if "ぁ" <= c <= "ヿ" else "latin" if c.isalpha() else None  # noqa: E731
    s = [script(c) for c in text]
    for i in range(1, len(s)):
        s[i] = s[i] or s[i - 1]
    nxt = next((x for x in s if x), "han")
    s = [x or nxt for x in s]
    cuts = [0] + [i for i in range(1, len(s)) if s[i] != s[i - 1]] + [len(s)]
    return list(zip(cuts, cuts[1:]))


def reader(path):
    import uharfbuzz as hb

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

    whole = shape
    runs = lambda t: [r for a, b in chromium_runs(t) for r in shape(t[a:b])]  # noqa: E731
    return whole, runs, set(font.face.unicodes)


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
    mode, *args = sys.argv[1:]
    if mode == "list":
        with open(args[1] + ".gold.jsonl", "w", encoding="utf-8") as f, open(args[1] + ".txt", "w", encoding="utf-8") as g:
            for d in corpus(args[0]):
                f.write(json.dumps(d, ensure_ascii=False) + "\n")
                g.write(d["t"] + "\n")
    elif mode == "label":
        import sqlite3

        import dictionary as D

        for t, lab in load(args[0], 130000):
            for ch, x in zip(t, lab):
                if x is not None:
                    D.freq.setdefault(ch, Counter())[x] += 1
        split = D.splitter(D.freq, D.kanjidic(sqlite3.connect(f"file:{args[1]}?mode=ro", uri=True)))
        n = lost = 0
        with open(args[2] + ".jsonl", "w", encoding="utf-8") as f:
            for g, toks in teacher(args[2]):
                n += 1
                s, pos = [], 0
                for w, r in toks or []:
                    w = g["t"][pos : pos + len(w)]
                    pos += len(w)
                    if not any(map(is_han, w)):
                        s.append([w, "", 1])
                        continue
                    lab = split(w, r)
                    if not lab:
                        s = None
                        break
                    s += D.pieces(w, lab, {0})
                if not s:
                    lost += 1
                    continue
                f.write(json.dumps({"t": g["t"], "s": s}, ensure_ascii=False) + "\n")
        print(f"{args[2]}: {n} sentences, {lost} could not be split into kanji")
    else:
        path, data, *prefixes = args
        train = load(data, 130000)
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
        score_kanji(path, "Tatoeba", load(data, 20000, 130000))
        for p in prefixes:
            score_kanji(path, p.rsplit("/", 1)[1], load(p + ".jsonl"))
