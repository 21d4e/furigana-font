"""Novels as training text: works out of copyright from Aozora Bunko that the test (genre_text.py aozora) does not use.

usage: novel_train.py pick AOZORA jamdict.db test-prefix count out-prefix taught.jsonl[,...]
         every fifth writer of the test (by checksum) is left out altogether, so that the test can also ask about writers never read
       (mecari-cli and other_text.py label, as for any text)
       novel_train.py blend jamdict.db labelled.jsonl out-prefix out.jsonl
         puts the ruby of the books into Mecari's readings: where Mecari reads a word in a way no dictionary lists and the book does, the book is
         right; where both ways are listed (理由 りゆう / わけ) the author marked an exception, and the sentence is left out, for a reader without
         ruby would take the usual one; the author's own readings (扉 どあ) are ignored
"""

import glob
import json
import multiprocessing as mp
import random
import sys
import zlib
from collections import Counter

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
import genre_text as G

held_out = lambda writer: zlib.crc32(writer.encode()) % 5 == 0  # noqa: E731


def title(p):
    head = open(p, "rb").read(400).decode("cp932", "ignore").replace("\r", "").split("\n")
    return p.split("/cards/")[1].split("/")[0], head[0]


def _read(p):
    return p, title(p), G.read_work(p, G.KNOWN)


def pick(folder, db, test, count, out, taught):
    G.KNOWN = G.usual(db)
    used = [w for w, _ in json.load(open(test + ".works.json"))]
    writers = {w.split("/")[0] for w in used}
    away = {w for w in writers if held_out(w)}
    titles = {title(f"{folder}/cards/{w}") for w in used}
    files = [p for p in sorted(glob.glob(folder + "/cards/*/files/*/*.txt")) if p.split("/cards/")[1] not in set(used) and p.split("/cards/")[1].split("/")[0] not in away]
    random.Random(2).shuffle(files)
    known = G.taught(taught) | G.taught(test + ".txt")
    rnd, rows, of, works = random.Random(3), [], Counter(), 0
    with mp.get_context("fork").Pool(3) as pool:
        for p, who, got in pool.imap(_read, files, chunksize=20):
            if not got or who in titles:
                continue
            titles.add(who)  # one edition of a work
            got = [x for x in got if G.key(x[0]) not in known]
            known.update(G.key(t) for t, _ in got)
            got = rnd.sample(got, min(len(got), 60, max(0, int(count) // 40 - of[who[0]])))  # no more than this from one work, one writer
            of[who[0]] += len(got)
            works += bool(got)
            rows += got
    print(f"{works} works by {len(of)} writers could give {len(rows)} sentences; left out: {len(used)} works of the test, all of {len(away)} of its {len(writers)} writers")
    rnd.shuffle(rows)
    G.write(out, rows[: int(count)])


def blend(db, labelled, prefix, out):
    import sqlite3

    import dictionary as D
    from distill import is_han, load
    from kana import canon

    known = G.usual(db)
    for t, lab in load(labelled, 130000):
        for ch, x in zip(t, lab):
            if x is not None:
                D.freq.setdefault(ch, Counter())[x] += 1
    split = D.splitter(D.freq, D.kanjidic(sqlite3.connect(f"file:{db}?mode=ro", uri=True)))
    gold = {g["t"]: g["g"] for g in map(json.loads, open(prefix + ".gold.jsonl", encoding="utf-8"))}
    stat, mended, dropped, n = Counter(), Counter(), Counter(), 0
    with open(out, "w", encoding="utf-8") as f:
        for line, (text, labels) in zip(open(prefix + ".jsonl", encoding="utf-8"), load(prefix + ".jsonl")):
            d, at, keep = json.loads(line), 0, True
            starts, i = set(), 0
            for base, _, w in d["s"]:
                starts |= {i} if w else set()
                i += len(base)
            for word, ruby in gold[text]:
                a, at = at, at + len(word)
                if not any(map(is_han, word)) or ruby == "?":
                    continue
                if ruby[0] == "?":
                    stat["the author's own, ignored"] += 1
                    continue
                here = labels[a:at]
                if here[0] == "~" or at < len(text) and labels[at] == "~":
                    keep = False
                    stat["cut across a group, sentence left out"] += 1
                    continue
                said = "".join(G.hira(c) if x is None else "" if x == "~" else x.split("/")[0] for c, x in zip(word, here))
                if canon(said) == canon(ruby):
                    stat["agree"] += 1
                    continue
                new = split(word, ruby)
                if known(word, ruby) > known(word, said) and new:
                    labels[a:at] = new
                    stat["the book mends Mecari"] += 1
                    mended[word, said, ruby] += 1
                else:
                    keep = False
                    stat["both possible, sentence left out"] += 1
                    dropped[word, said, ruby] += 1
            if keep:
                n += 1
                f.write(json.dumps({"t": text, "s": D.pieces(text, labels, starts)}, ensure_ascii=False) + "\n")
    print(f"{out}: {n} sentences; words with ruby: {dict(stat)}")
    for name, c in (("mended", mended), ("left out", dropped)):
        print(f"{name}: " + " ".join(f"{w}({x}→{y}){k}" for (w, x, y), k in c.most_common(45)))


if __name__ == "__main__":
    {"pick": pick, "blend": blend}[sys.argv[1]](*sys.argv[2:])
