"""Text that is not Tatoeba, with readings by the teacher and, for two corpora, by people (Kyoto University): KWDLC (web pages, their first
three sentences) and the Wikipedia Annotated Corpus (CC BY-SA 4.0). Their text is not kept in this repository.

usage: other_text.py list <corpus folder> out-prefix                       writes prefix.gold.jsonl and prefix.txt (one sentence per line)
       mecari-cli build/analyzer-model.bin prefix.txt > prefix.rs.jsonl    what the teacher reads
       other_text.py label labelled.jsonl jamdict.db prefix                writes prefix.jsonl, the teacher's reading per kanji, as labelled.jsonl
gsub/check/score_text.py compares a font with both.
"""

import glob
import itertools
import json
import re
import sys
from collections import Counter

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/common")
from rules import SENTENCES, is_han, load

half = lambda s: "".join(chr(ord(c) - 0xFEE0) if re.match("[０-９Ａ-Ｚａ-ｚ]", c) else c for c in s)  # noqa: E731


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

        for t, lab in load(args[0], SENTENCES):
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
