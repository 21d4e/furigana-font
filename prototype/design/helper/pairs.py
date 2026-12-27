"""A small table for the helper program instead of the whole font: a run of kanji and the kana behind it -> the numbers of its readings.

usage: pairs.py num.ttf CODE out.json text.jsonl[:limit] ...        (or one out.json.counts.pkl of an earlier run: only the last step)
Made from the font's own answers: every text is read whole and in the runs a browser makes. A run is kept with the shortest kana behind
it (0 to 4) that settles what it is read as when the font sees all: at least TIMES times, SURE of them the same. Where that is not enough
(に行った, を行った), the character before the run is looked at too.
out.json: {run: {kana or "character|kana": [number of each kanji, 0 = leave it]}}; the longest kana that fits counts, with the character
before the run first. The kanji behind the last number read
well when they stand by themselves.
"""

import json
import os
import pickle
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import uharfbuzz as hb

TIMES, SURE, KANA = int(os.environ.get("TIMES", 3)), float(os.environ.get("SURE", 0.9)), 4
path, code, out, *sets = sys.argv[1:]
sys.path.insert(0, code + "/gsub/common")
from rules import is_han, load
from views import chromium_runs


def reader():
    number = json.load(open(path + ".numbers.json"))
    font = hb.Font(hb.Face(hb.Blob.from_file_path(path)))
    say = [number.get(font.glyph_to_string(i)) for i in range(font.face.glyph_count)]

    def shape(t):
        b = hb.Buffer()
        b.add_str(t)
        b.guess_segment_properties()
        hb.shape(font, b, {})
        o = [None] * len(t)
        for g in b.glyph_infos:
            if say[g.codepoint] is not None:
                o[g.cluster] = say[g.codepoint]
        return o

    return shape


def count(job):
    p, k, n = job
    p, _, limit = p.partition(":")
    shape, seen = reader(), Counter()
    for t, _ in load(p, int(limit) if limit else None)[k::n]:
        whole = shape(t)
        for a, b in chromium_runs(t):
            if is_han(t[a]):
                e = a + 1
                while e < b and is_han(t[e]):
                    e += 1
                kana = ""
                while e == b and len(kana) < KANA and b + len(kana) < len(t) and "ぁ" <= t[b + len(kana)] <= "ゖ":
                    kana += t[b + len(kana)]
                if None not in whole[a:e]:
                    seen[t[a:e], t[a - 1] if a else "", kana, tuple(whole[a:e])] += 1
    return seen


def main():
    if sets[0].endswith(".pkl"):
        seen = pickle.load(open(sets[0], "rb"))
    else:
        seen = Counter()
        with ProcessPoolExecutor(3) as pool:
            for c in pool.map(count, [(p, k, 3) for p in sets for k in range(3)]):
                seen.update(c)
        pickle.dump(seen, open(out + ".counts.pkl", "wb"))
    shape, by = reader(), defaultdict(lambda: defaultdict(Counter))
    for (run, left, kana, says), n in seen.items():
        for k in range(len(kana) + 1):
            by[run]["", kana[:k]][says] += n
            if left and left != "|":
                by[run][left + "|", kana[:k]][says] += n
    table, size = {}, 0
    for run, seen_as in by.items():
        alone, keep = tuple(shape(run)), {}
        for left, kana in sorted(seen_as, key=lambda x: (len(x[1]), len(x[0]), x)):
            says, n = seen_as[left, kana].most_common(1)[0]
            now = next((keep[x + kana[:k]] for k in range(len(kana), -1, -1) for x in (left, "") if x + kana[:k] in keep), alone)
            if says != now and n >= TIMES and n >= SURE * seen_as[left, kana].total() and 0 not in says:
                keep[left + kana] = says
        if keep:
            rest = {i: tuple(shape(run[i:])) for i in range(1, len(run))}
            table[run] = {}
            for k, v in keep.items():
                n = next((i for i in range(len(run)) if v[i:] == (rest[i] if i else alone)), len(run))
                table[run][k] = [*v[:n], *[0] * (len(run) - n)]
            size += len(keep)
    json.dump(table, open(out, "w"), ensure_ascii=False, separators=(",", ":"))
    print(len(table), "runs,", size, "entries,", os.path.getsize(out), "bytes")


if __name__ == "__main__":
    main()
