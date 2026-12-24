"""Runs of kanji that web pages use and nobody taught the font yet, from ABEJA CC JA (Common Crawl; https://registry.opendata.aws/abeja-cc-ja/).

usage: web_words.py slices least-pages out-prefix known.jsonl[,known.jsonl...] [slices to leave out: file:from-to,...]
Streams `slices` pieces of 24 MB spread over the 19 files, keeps no text but one sentence per run. Writes prefix.txt (the runs, one per line,
with how many pages had it) and
prefix.sent.txt (the sentence each was seen in, line by line). mecari-cli reads the sentences: a run often ends before its okurigana
(今使 in 今使っている), so alone it would be misread. Then
       web_words.py --label labelled.jsonl jamdict.db prefix least-pages     prefix.sent.txt, prefix.rs.jsonl -> prefix.jsonl
writes the run and up to three kana after it, with the readings it has in the sentence.
"""

import json
import multiprocessing as mp
import re
import subprocess
import sys
from collections import Counter

RUN = re.compile("[一-鿿㐀-䶿々]{2,}")
SENT = re.compile("[^。\n]+")
SIZE, PIECE = 57_600_000_000, 24_000_000
URL = "https://abeja-cc-ja.s3.ap-northeast-1.amazonaws.com/common_crawl_%d.jsonl"


def piece(job):
    k, at = job
    raw = subprocess.run(["curl", "-sS", "--retry", "3", "-m", "200", "-r", f"{at}-{at + PIECE - 1}", URL % k], capture_output=True, check=True).stdout
    pages, seen, where = 0, Counter(), {}
    for line in raw.decode("utf-8", "ignore").split("\n"):
        try:
            text = json.loads(line)["content"]
        except (ValueError, KeyError, TypeError):
            continue
        pages += 1
        new = {r for r in RUN.findall(text) if r not in known and len(r) <= 8}
        seen.update(new)
        for s in SENT.findall(text):
            if len(s) <= 60 and re.search("[ぁ-ん]", s):
                for r in RUN.findall(s):
                    if r in new:
                        where.setdefault(r, s)
    return pages, seen, where


if __name__ != "__main__":
    pass
elif sys.argv[1] != "--label":
    slices, least, out, taught = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4].split(",")
    known = {r for p in taught for line in open(p, encoding="utf-8") for r in RUN.findall(json.loads(line)["t"])}
    skip = [(int(f), *map(int, r.split("-"))) for f, r in (x.split(":") for x in sys.argv[5].split(","))] if len(sys.argv) > 5 else []
    jobs = [(i % 18, 100_000_000 + (i // 18) * (SIZE // (slices // 18 + 1)) + (i % 18) * 40_000_000) for i in range(slices)]
    jobs = [(k, a) for k, a in jobs if not any(k == f and a < e and b < a + PIECE for f, b, e in skip)]
    total, where, pages = Counter(), {}, 0
    with mp.get_context("fork").Pool(2) as pool:
        for n, (p, c, w) in enumerate(pool.imap_unordered(piece, jobs), 1):
            pages += p
            total.update(c)
            for r, s in w.items():
                where.setdefault(r, s)
            if n % 20 == 0:
                print(f"{n} slices, {pages} pages, {len(total)} new runs, {sum(x >= least for x in total.values())} on {least}+ pages", flush=True)
    keep = [r for r, x in total.most_common() if x >= least and r in where]
    open(out + ".txt", "w", encoding="utf-8").write("".join(f"{r}\t{total[r]}\n" for r in keep))
    open(out + ".sent.txt", "w", encoding="utf-8").write("".join(re.sub(r"\s", "", where[r]) + "\n" for r in keep))
    print(len(keep), "runs kept")
else:
    import sqlite3

    sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
    import dictionary as D
    from distill import is_han, load

    labelled, db, prefix, least = sys.argv[2:]
    for t, lab in load(labelled, 130000):
        for ch, x in zip(t, lab):
            if x is not None:
                D.freq.setdefault(ch, Counter())[x] += 1
    split = D.splitter(D.freq, D.kanjidic(sqlite3.connect(f"file:{db}?mode=ro", uri=True)))
    n = kept = 0
    with open(prefix + ".jsonl", "w", encoding="utf-8") as f:
        for run, sent, read in zip(open(prefix + ".txt", encoding="utf-8"), open(prefix + ".sent.txt", encoding="utf-8"), open(prefix + ".rs.jsonl", encoding="utf-8"), strict=True):
            run, pages = run.split()
            if int(pages) < int(least):
                continue
            n += 1
            sent, toks, pos = sent.rstrip("\n"), json.loads(read)["s"], 0
            if sum(len(x[0]) for x in toks) != len(sent):
                continue
            a = next((m.start() for m in RUN.finditer(sent) if m[0] == run), None)
            if a is None:  # with the spaces gone it grew together with its neighbour
                continue
            b = a + len(run) + len(re.match("[ぁ-ん]{0,3}", sent[a + len(run) :])[0])
            out, cut = [], False
            for w, r, *_ in toks:
                w = sent[pos : pos + len(w)]
                if pos < b and pos + len(w) > a:
                    parts = [(w, "", 1)] if not any(map(is_han, w)) else (lab := split(w, r)) and D.pieces(w, lab, {0})
                    if not parts:
                        break
                    at = pos
                    for base, reading, first in parts:
                        if not reading:  # kana, or a kanji under the reading of the one before it
                            out += [[c, reading, int(first and not k)] for k, c in enumerate(base) if a <= at + k < b]
                        elif at < b and at + len(base) > a:
                            cut |= at < a or at + len(base) > b
                            out.append([base, reading, first])
                        at += len(base)
                pos += len(w)
            else:
                if cut:  # the run starts or ends inside a reading of several kanji
                    continue
                f.write(json.dumps({"t": sent[a:b], "s": out}, ensure_ascii=False) + "\n")
                kept += 1
    print(f"{kept} of {n} runs could be split into kanji")
