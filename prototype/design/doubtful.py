"""Readings in our own teaching data (text read by Mecari) that may be wrong, word by word, for a person to look through.

usage: doubtful.py jamdict.db out.json name=file.jsonl ...  [-- people-prefix ...]      (from prototype/; sudachi.jsonl and mozc.jsonl in build/)
kinds:  unknown   Mecari gave no reading, or a sign that is no kana
        nowhere   no dictionary lists the reading for this word, and it cannot be put together from the readings of its kanji
        other     the word is in a dictionary, but with other readings only
        people    dictionaries list the reading, yet in the corpora read by people (people-prefix: .gold.jsonl, .rs.jsonl) it is often another
Words after a digit are left out (number_machine.py reads them)."""

import json
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from dictionary import forms
from genre_text import hira, usual
from kana import canon

HAN = re.compile("[一-鿿㐀-䶿々]")
KANA = re.compile("[ぁ-ゖー]+")
DIGIT = re.compile("[0-9０-９〇一二三四五六七八九十百千万億兆数何幾]$")


def tokens(pieces):
    """[[text, reading, starts a word]] -> [(at, word, reading)]"""
    out, at, i = [], 0, 0
    for base, reading, start in pieces:
        r = reading if HAN.match(base) else hira(base)
        if start or not out:
            out.append([at, base, r])
        else:
            out[-1][1] += base
            out[-1][2] += r
        at += len(base)
    return out


def kanji_words(d):
    """(at, word, reading, part of a longer compound?) for each word with kanji; words after a digit are left out"""
    t, toks = d["t"], tokens(d["s"])
    for k, (at, w, r) in enumerate(toks):
        if not HAN.search(w) or re.search("[0-9０-９]", w) or k and DIGIT.search(toks[k - 1][1]):
            continue
        end = at + len(w)
        yield at, w, r, bool(at > 0 and HAN.match(t[at - 1]) or HAN.match(w[-1]) and end < len(t) and HAN.match(t[end]))


def gather(job):
    name, path = job
    n, count, show = 0, Counter(), defaultdict(list)
    for line in open(path, encoding="utf-8"):
        d = json.loads(line)
        t = d["t"]
        for at, w, r, joined in kanji_words(d):
            n += 1
            end = at + len(w)
            key = w, r, joined
            count[key] += 1
            if len(show[key]) < 3:
                show[key].append((d["t"][max(0, at - 12) : at], w, d["t"][at + len(w) : at + len(w) + 12], name))
    return name, n, count, dict(show)


def judging(db):
    """judge(word, reading, joined to other kanji) -> kind of doubt or None, and the readings the dictionaries list"""
    level = usual(db)
    listed = defaultdict(Counter)
    import sqlite3

    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    for w, k in c.execute("select k.text, n.text from Kanji k join Kana n on n.idseq = k.idseq"):
        listed[w][hira(k)] += 1
    for p in ("build/sudachi.jsonl", "build/mozc.jsonl"):
        for line in open(p, encoding="utf-8"):
            d = json.loads(line)
            for g in d["gold"]:
                listed[d["t"]][hira(g)] += 1
    sound = {w: {canon(r) for r in rs} for w, rs in listed.items()}

    single = defaultdict(set)  # what a kanji can be inside a compound or a name
    for k, r in c.execute("select ch.literal, r.value from reading r join rm_group g on r.gid = g.ID join character ch on g.cid = ch.ID where r.r_type in ('ja_on', 'ja_kun')"):
        r = hira(r.replace("-", ""))
        single[k] |= {canon(y) for x in {r.split(".")[0], r.replace(".", "")} if x for y in forms(x)}
    for k, r in c.execute("select ch.literal, n.value from nanori n join character ch on n.cid = ch.ID"):
        single[k] |= {canon(y) for y in forms(hira(r))}
    plain = str.maketrans("がぎぐげござじずぜぞだぢづでどばびぶべぼぱぴぷぺぽ", "かきくけこさしすせそたちつてとはひふへほはひふへほ")
    soft = lambda r: r[:1].translate(plain) + r[1:]  # noqa: E731

    def judge(w, r, joined):
        if not KANA.fullmatch(r):
            return "unknown"
        if w == "々" or canon(r) in sound.get(w, ()):
            return None
        if joined and (len(w) == 1 and canon(r) in single[w] or soft(canon(r)) in {soft(x) for x in sound.get(w, ())}):
            return None
        body = re.sub("[ぁ-ゖ]+$", "", w)
        tail = w[len(body) :]
        stem = r[: len(r) - len(tail)] if tail and r.endswith(tail) else r
        long = [x for x in (r, r.replace("ー", "う"), r.replace("ー", "い")) if x]
        lv = max(*(level(w, x) for x in long), level(body, stem) if stem else 0, level(body, soft(stem)) if stem and joined else 0)
        if lv == 2:
            return None
        if w in listed or body in listed:
            return "other"
        if lv == 0 and joined and (w[0] in single or len(w) > 1):
            return "nowhere"
        return "nowhere" if lv == 0 else None

    return judge, listed


def main(db, out_path, *args):
    people = args[args.index("--") + 1 :] if "--" in args else []
    files = args[: args.index("--")] if "--" in args else args
    judge, listed = judging(db)
    count, where, show, total, kinds = Counter(), defaultdict(Counter), defaultdict(list), Counter(), {}
    of_word, everywhere, sample = defaultdict(Counter), defaultdict(Counter), defaultdict(list)
    with ProcessPoolExecutor(3) as pool:
        for name, n, c, few in pool.map(gather, [a.split("=") for a in files]):
            total[name] = n
            for (w, r, joined), m in c.items():
                of_word[w][r] += m
                kind = judge(w, r, joined)
                everywhere[w, r][name] += m
                sample[w, r] += few[w, r, joined][: 4 - len(sample[w, r])]
                if kind:
                    kinds[w, r] = kind
                    count[w, r] += m
                    where[w, r][name] += m
                    show[w, r] += few[w, r, joined][: 4 - len(show[w, r])]
    rows = []
    for (w, r), n in count.items():
        rows.append({"kind": kinds[w, r], "word": w, "reading": r, "n": n, "dict": [x for x, _ in listed.get(w, Counter()).most_common(5)], "where": dict(where[w, r]), "show": show[w, r]})
    if people:
        from other_text import teacher, words

        right, wrong = Counter(), defaultdict(Counter)
        for p in people:
            for g, toks in teacher(p):
                if not toks:
                    continue
                for a, b, gold, said in words(g["g"], toks):
                    w = g["t"][a:b]
                    if HAN.search(w) and gold and all(map(KANA.fullmatch, map(hira, gold))) and not (a and DIGIT.search(g["t"][:a])):
                        said = hira(said)
                        if canon(said) in {canon(x) for x in gold}:
                            right[w, said] += 1
                        else:
                            wrong[w, said][min(gold)] += 1
        for (w, r), o in wrong.items():
            bad, ok = o.total(), right[w, r]
            if bad >= 3 and bad >= 0.1 * (bad + ok) and of_word[w][r]:
                rows.append({"kind": "people", "word": w, "reading": r, "n": of_word[w][r], "dict": [x for x, _ in listed.get(w, Counter()).most_common(5)], "people": o.most_common(3), "agree": ok, "differ": bad, "where": dict(everywhere[w, r]), "show": sample[w, r]})
    rows.sort(key=lambda x: -x["n"])
    json.dump({"total": dict(total), "rows": rows}, open(out_path, "w"), ensure_ascii=False)
    print("words with kanji:", dict(total), total.total())
    for k in ("unknown", "nowhere", "other", "people"):
        xs = [x for x in rows if x["kind"] == k]
        print(f"== {k}: {len(xs)} word+reading, {sum(x['n'] for x in xs)} places ({sum(x['n'] for x in xs) / total.total():.2%}); 5 or more times: {sum(x['n'] >= 5 for x in xs)}")
        print("  " + "  ".join(f"{x['word']}({x['reading']}; {'/'.join(x['dict'][:2]) or '-'}{'; 人:' + x['people'][0][0] if 'people' in x else ''}){x['n']}" for x in xs[:70]))


if __name__ == "__main__":
    main(*sys.argv[1:])
