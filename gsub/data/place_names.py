"""Place names of Japan with their readings, split into kanji: what the machine-learning font keeps as whole names, and names to test it with.

usage: place_names.py latest.csv jamdict.db labelled.jsonl build-folder places.jsonl places-test.json [corrections.tsv]
latest.csv: https://github.com/geolonia/japanese-addresses (CC BY 4.0; from the location data of the Ministry of Land and the postal codes of Japan Post)
corrections.tsv: name, reading as "うず まさ" or "うずまさ", for names the source misreads; an empty reading leaves the name out

places.jsonl: lines as teacher sentences ("t", "s"), with "kind": city (prefectures, counties, cities, wards, towns, villages; also without 市 and so on)
or town (what stands below them in an address, and beginnings many of these share: 太秦). A name with several readings has several lines.
Kind address: city and town in a row, for font makers that need more than the name of the town: 福島市本町 is もとまち.
places-test.json: [[name, [readings], kind]], kind as there, or new: names kept out of places.jsonl. That is a fifth of the names of three characters
or more that are in no word or name the font is taught; names that hold one of those are left out too.
"""

import csv
import json
import os
import random
import re
import sqlite3
import sys
import zlib
from collections import Counter, defaultdict
from functools import lru_cache

import dictionary as d
from rules import SENTENCES, is_han, load

HAN = "[一-鿿㐀-䶿々]"
END = {"市": ("し",), "区": ("く",), "町": ("ちょう", "まち"), "村": ("むら", "そん"), "郡": ("ぐん",), "県": ("けん",), "府": ("ふ",)}
NUMBER = "[〇一二三四五六七八九十]+丁目?$"


def reading(s):
    s = d.hira(re.sub("[ 　]*[0-9０-９]+(チョウメ?)?$", "", s)).replace(" ", "").replace("　", "")
    return re.sub("([きしちにひみりぎじび])よ(?=う)|([しじち])よ$", lambda m: (m[1] or m[2]) + "ょ", s)  # べっしよ, ちよう: small letters written large


def county(b, br):
    """without the county: people often leave it out"""
    m = re.fullmatch("(.+?郡)(.+)", b), re.fullmatch("(.+ぐん)(.+)", br)
    return (m[0][2], m[1][2]) if m[0] and m[1] else (b, br)


def names(path):
    """-> name -> readings, those of cities, addresses [(prefecture, its reading, city, its reading, town, its reading)]"""
    gold, main, rows = defaultdict(set), defaultdict(set), []
    with open(path, encoding="utf-8") as f:
        for r in list(csv.reader(f))[1:]:
            parts = [(r[1], r[2]), (r[8], r[9])]
            m = re.fullmatch("(.+?郡)?(.+)", r[5]), re.fullmatch("(.+グン)?(.+)", r[6])
            parts += list(zip(m[0].groups(), m[1].groups())) if m[1] and bool(m[0][1]) == bool(m[1][1]) else [(r[5], r[6])]
            for i, (a, b) in enumerate(parts):
                a, b = re.sub(NUMBER, "", a or ""), reading(b or "")
                if re.search(HAN, a) and re.fullmatch("[ぁ-ゖー]+", b) and re.fullmatch(f"(?:{HAN}|[ぁ-ゖァ-ヶー])+", a):
                    gold[a].add(b)
                    if i != 1:
                        main[a].add(b)
            rows.append((r[1], reading(r[2]), r[5], reading(r[6]), re.sub(NUMBER, "", r[8]), reading(r[9])))
    wards = defaultdict(set)  # 京都市西京区 is one name in the source: 京都市 and 西京区 on their own too
    for _, _, c, r, *_ in rows:
        if m := re.fullmatch("(.+?市)(.+区)", c):
            wards[m[1]].add((m[2], r))
    for c, x in wards.items():
        n = os.path.commonprefix([r for _, r in x]).rindex("し") + 1
        for w, r in x:
            for t, y in ((c, r[:n]), (w, r[n:])):
                gold[t].add(y)
                main[t].add(y)
    for t in list(main):
        for r in sorted(main[t]):
            e = next((e for e in END.get(t[-1], ()) if r.endswith(e)), None)
            if e and len(t) > 2:
                main[t[:-1]].add(r[: -len(e)])
    return gold, main, rows


def with_okurigana(c, listed):
    """大通 is written without its り: the readings of KANJIDIC2 once more, with okurigana"""
    for k, r in c.execute("select ch.literal, r.value from reading r join rm_group g on r.gid = g.ID join character ch on g.cid = ch.ID where r.r_type = 'ja_kun'"):
        listed[k] |= d.forms(d.hira(r.replace("-", "").replace(".", "")))
    return listed


def splitter(split, gold, known):
    """dictionary.splitter for place names: 町 and the like at the end of a part are taken off first, ヶ is read が, か or け"""

    def plain(t, r):
        if not re.search("[ヶケ]", t):
            return split(t, r) if t else (() if not r else None)
        for k in "がかけ":
            if got := split(re.sub("[ヶケ]", k, t), r):
                return got
        return None

    @lru_cache(None)
    def go(t, r):
        for i in range(len(t) - 2, 0, -1):  # 三国町米納津: 三国町 is a name too
            if t[i] in END and t[: i + 1] in gold:
                for a in sorted(gold[t[: i + 1]], key=len, reverse=True):
                    if r.startswith(a) and (x := go(t[: i + 1], a)) and (y := go(t[i + 1 :], r[len(a) :])):
                        return (*x, *y)
        if len(t) > 1 and is_han(t[-2]):
            for e in END.get(t[-1], ()):
                if r.endswith(e) and (x := plain(t[:-1], r[: -len(e)])):
                    return (*x, e)
        return plain(t, r)

    def fits(x):
        """two kanji read together as six kana or more: the source has added the name of a part"""
        kana, _, k = x.partition("/")
        return len(kana) <= {"": 5, "2": 5}.get(k, 6)

    def whole(t, r):
        got = list(go(t, r) or ())
        for i in range(1, len(got)):  # a reading no dictionary has for the kanji: one ruby for it and the kanji before
            a, b = got[i - 1], got[i]
            if a and b and t[i - 1] not in END and "/" not in a + b and "~" not in a + b and b not in known(t[i]):
                got[i - 1 : i + 1] = a + b + "/2", "~"
        return tuple(got) if got and all(x is None or fits(x) for x in got) else None

    return whole


def areas(lines, gold):
    """太秦 stands before 70 names and is none itself: beginnings of names, always read alike, that five or more different characters follow"""
    after, said = defaultdict(set), defaultdict(set)
    for t, lab in lines:
        for i in range(2, len(t)):
            if lab[i] != "~" and is_han(t[0]) and is_han(t[i - 1]):
                after[t[:i]].add(t[i])
                said[t[:i]].add(lab[:i])
    return {t: next(iter(said[t])) for t, x in after.items() if len(x) >= 5 and len(said[t]) == 1 and t not in gold}


def main(path, db, data, build, out, test, corrections=None):
    gold, city, rows = names(path)
    for t, lab in load(data, SENTENCES):
        for c, x in zip(t, lab):
            if x is not None:
                d.freq.setdefault(c, Counter())[x] += 1
    taught, often = set(), Counter()
    for p in ("words-all", "names-all", "jmnedict"):
        for line in open(f"{build}/{p}.jsonl", encoding="utf-8"):
            x = json.loads(line)
            taught.add(x["t"])
            often.update((k, r) for k, r, _ in x["s"] if len(k) == 1)
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    listed = with_okurigana(c, d.kanjidic(c))
    named = defaultdict(set)
    for (k, r), m in often.items():
        if m >= 3:
            named[k].add(r)
    split = splitter(d.splitter(d.freq, listed), gold, lambda k: listed.get(k, set()) | set(d.freq.get(k, ())) | named[k])
    fixed = {}
    if corrections:
        for line in open(corrections, encoding="utf-8"):
            if line.strip() and line[0] != "#":
                t, r = (line.rstrip("\n").split("\t") + [""])[:2]
                fixed.setdefault(t, set()).add(r)
    runs = {t[a:b] for t in taught for a in range(len(t)) for b in range(a + 2, len(t) + 1)} & set(gold)
    held = {t for t in gold if len(t) > 2 and t not in runs and t not in city and zlib.crc32(t.encode()) % 5 == 0}
    holds = lambda t: any(t[a:b] in held for a in range(len(t)) for b in range(a + 3, len(t) + 1))  # noqa: E731
    n, bad, lines = Counter(), [], []
    with open(out, "w", encoding="utf-8") as f:
        for kind, what in (("city", city), ("town", gold)):
            for t in sorted(what):
                if t in fixed or kind == "town" and t in city:
                    continue
                if holds(t):
                    n["kept for testing"] += 1
                    continue
                for r in sorted(what[t]):
                    if lab := split(t, r):
                        f.write(json.dumps({"t": t, "s": d.pieces(t, lab, {0}), "kind": kind}, ensure_ascii=False) + "\n")
                        lines.append((t, lab))
                    else:
                        bad.append((t, r))
                    n[kind if lab else "not split"] += 1
        for t, lab in sorted(areas(lines, gold).items()):
            if t not in fixed:
                f.write(json.dumps({"t": t, "s": d.pieces(t, lab, {0}), "kind": "town"}, ensure_ascii=False) + "\n")
                n["beginnings of names"] += 1
        both = defaultdict(set)
        for _, _, b, br, c, cr in rows:
            b, br = county(b, br)
            if c in gold and not holds(c) and c not in fixed and re.fullmatch("[ぁ-ゖー]+", cr):
                both[b, c].add((br, cr))
        for (b, c), x in sorted(both.items()):
            if len(x) == 1:
                (br, cr) = next(iter(x))
                if (lab := split(b, br)) and (more := split(c, cr)):
                    f.write(json.dumps({"t": b + c, "s": d.pieces(b + c, (*lab, *more), {0, len(b)}), "kind": "address"}, ensure_ascii=False) + "\n")
                    n["address"] += 1
        for t in sorted(fixed):
            for r in sorted(fixed[t] - {""}):
                r = r.split(" ")
                assert len(r) in (1, sum(map(is_han, t))), (t, r)
                say = iter(r)
                s = [[t, r[0], 1]] if len(r) == 1 < len(t) else [[c, next(say) if is_han(c) else "", int(not i)] for i, c in enumerate(t)]
                f.write(json.dumps({"t": t, "s": s, "kind": "city" if t in city else "town"}, ensure_ascii=False) + "\n")
                n["corrected"] += 1
    known = {t: sorted({"".join(r.split(" ")) for r in fixed[t]} - {""}) for t in fixed}
    tests = [[t, known.get(t) or sorted(what[t]), k] for k, what in (("city", city), ("town", gold)) for t in sorted(what) if t not in held and (k == "city" or t not in city)]
    tests += [[t, sorted(gold[t]), "new"] for t in sorted(held)]
    full = defaultdict(set)  # whole addresses, as people write them
    for a, ar, b, br, c, cr in rows:
        if c in gold and cr in gold[c]:
            full[a + b + c, "address, new" if holds(c) else "address"] |= {ar + br + x for x in known.get(c) or [cr]}
    random.seed(7)
    for k, m in (("address", 6000), ("address, new", 3000)):
        all_of = sorted((t, sorted(g)) for (t, x), g in full.items() if x == k)
        tests += [[t, g, k] for t, g in random.sample(all_of, min(m, len(all_of)))]
    json.dump(tests, open(test, "w", encoding="utf-8"), ensure_ascii=False)
    print(len(gold), "names of towns,", len(city), "of cities;", dict(n), Counter(k for *_, k in tests))
    if os.environ.get("SHOW"):
        print(*(f"{t} {r}" for t, r in bad), sep="\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
