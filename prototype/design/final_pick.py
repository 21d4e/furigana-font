"""Sentences for the final test: 300 each of talk, web pages, Wikipedia, news and novels that no font, network or earlier test has seen.

usage: final_pick.py raw-folder AOZORA jamdict.db out.json     (from prototype/; PYTHONPATH=design:feasibility/distill)
  raw-folder: slices of ABEJA CC JA (cc*) and the head of a file of wiki40b (*.tfrecord), other places than were read before; news is fetched here
  Also read: build/jpn_sentences.tsv.bz2 and every text under build/ that was taught or used as a test.
At most one sentence from a page, an article or a novel, so that one odd page does not weigh much. Left out: a sentence that shares 60% of its
three-letter pieces with one of the training text, and novels of which any sentence was used before. The texts are not kept in this repository.
"""

import bz2
import glob
import json
import multiprocessing as mp
import random
import re
import subprocess
import sys
from collections import Counter, defaultdict

import genre_text as G
from web_words import URL

COUNT, EXTRA = 300, 90
raw, aozora, db, out = sys.argv[1:]
rnd = random.Random(20261227)
B = "build/"
TAUGHT = [B + "clean7/" + x + ".jsonl" for x in ("labelled", "wikipedia", "cc", "novel-taught", "newcc", "newwiki")]
known = G.taught(",".join([*TAUGHT, B + "labelled.jsonl", B + "wikipedia.jsonl", B + "novel-train.txt", B + "cc-test.txt", B + "web.txt", B + "wiki.txt", *glob.glob(B + "genre/*.txt")]))
print(len(known), "sentences used before")


def sentences(text):
    return [s for s in dict.fromkeys(x.lstrip("　 ") for x in re.findall(r"[^。\n]+。[」』]?", text)) if G.fine(s) and G.key(s) not in known]


def one(groups):  # one sentence from each group
    return [rnd.choice(g) for g in groups if g]


def news(at):
    k, start = at
    data = subprocess.run(["curl", "-sS", "--retry", "3", "-m", "100", "-r", f"{start}-{start + 19_999_999}", URL % k], capture_output=True, check=True).stdout
    got = []
    for line in data.split(b"\n"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if isinstance(d, dict) and G.NEWS.search(d.get("url", "")):
            got.append((re.search("//([^/]*)", d["url"])[1], d["content"]))
    return got


def novel(p):
    return p, G.read_work(p, G.KNOWN)


pool = {}
talk = [x.rstrip("\n").split("\t")[2] for x in bz2.open(B + "jpn_sentences.tsv.bz2", "rt", encoding="utf-8")]
pool["talk"] = [s for s in dict.fromkeys(talk) if 6 <= len(s) <= 100 and re.search(f"[{G.HAN}]", s) and G.GOOD.fullmatch(s) and G.key(s) not in known]
pages = []
for p in sorted(glob.glob(raw + "/cc*")):
    for line in open(p, encoding="utf-8", errors="ignore"):
        try:
            d = json.loads(line)
            if not G.NEWS.search(d["url"]) and not G.NOVEL.search(d["url"]):
                pages.append(sentences(d["content"]))
        except (ValueError, KeyError, TypeError):
            pass
pool["web"] = one(pages)
import struct

arts = []
with open(glob.glob(raw + "/*.tfrecord")[0], "rb") as f:
    while len(head := f.read(12)) == 12:
        data = f.read(struct.unpack("<Q", head[:8])[0])
        f.read(4)
        arts.append(sentences("\n".join(x.split("_START_")[0].replace("_NEWLINE_", "\n") for x in data.decode("utf-8", "ignore").split("_START_PARAGRAPH_")[1:])))
pool["wiki"] = one(arts[:-1])
hosts, rows = Counter(), []
with mp.get_context("fork").Pool(4) as p:
    for got in p.imap(news, [(i % 18, 5_700_000_000 + (i // 18) * 2_300_000_000 + (i % 18) * 41_000_000) for i in range(36)]):
        for host, text in got:
            if hosts[host] < 25 and (s := sentences(text)):
                hosts[host] += 1
                rows.append(rnd.choice(s))
pool["news"] = rows
print("news:", hosts.most_common(8))
G.KNOWN = G.usual(db)
files = sorted(glob.glob(aozora + "/cards/*/files/*/*.txt"))
rnd.shuffle(files)
writers, rows, rubies = Counter(), [], {}
with mp.get_context("fork").Pool(3) as p:
    for path, got in p.imap(novel, files, chunksize=8):
        who = path.split("/cards/")[1].split("/")[0]
        if not got or writers[who] >= 12 or any(G.key(t) in known for t, _ in got):
            continue
        writers[who] += 1
        t, toks = rnd.choice(got)
        rows.append(t)
        rubies[t] = [x for x in toks if re.search(f"[{G.HAN}]", x[0]) and x[1] != "?"]
        if len(rows) >= COUNT + EXTRA:
            break
pool["novels"] = rows
print("novels by", len(writers), "writers")
print({k: len(v) for k, v in pool.items()})

# not nearly the same as anything taught
grams = lambda t: {t[i : i + 3] for i in range(len(t) - 2)}  # noqa: E731
tests = [(k, t, grams(t)) for k, v in pool.items() for t in rnd.sample(v, min(len(v), COUNT + EXTRA))]
where = defaultdict(list)
for i, (_, _, g) in enumerate(tests):
    for x in g:
        where[x].append(i)
near = set()
for p in TAUGHT:
    for line in open(p, encoding="utf-8"):
        g = grams(json.loads(line)["t"])
        for i, n in Counter(i for x in g if x in where for i in where[x]).items():
            if n >= 0.6 * len(g | tests[i][2]):
                near.add(i)
final, seen = [], Counter()
for i, (k, t, _) in enumerate(tests):
    if i not in near and seen[k] < COUNT:
        seen[k] += 1
        final.append({"k": k, "t": t, **({"ruby": rubies[t]} if rubies.get(t) else {})})
print(len(near), "nearly the same as a taught one, left out;", dict(seen))
json.dump(final, open(out, "w"), ensure_ascii=False)
