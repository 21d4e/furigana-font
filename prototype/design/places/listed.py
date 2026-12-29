"""A list of whole place names beside the table of the model adding: a stretch of text that is on the list is read as the list says.

usage: listed.py gsub-folder readings.pkl names.jsonl[,names.jsonl][,cities.jsonl] texts.jsonl[:n],... out.json      (from prototype/)
Taken: names the table does not read as the dictionary does, if the readings of all their kanji have slots, if the name has one reading only,
if no common word of the dictionary (WORDS) is written alike and read otherwise, and if in the taught texts the list would be right there in at least FAIR of the places where it changes something.
Two kinds of names are added to protect others: names the table reads right but that hold a name on the list, and towns and villages with 長, 民 and so
on behind them (三春町 is みはるまち, 三春町長 is みはるちょうちょう): there the last character is left to the table. CITY: test.json of addresses.py.
The longest name that begins at a kanji counts, from left to right, as a font does it."""

import json
import os
import sys
from collections import Counter, defaultdict

sys.path[:0] = ["design", "design/second_look", "feasibility/distill"]
from first import First
from other_text import is_han

EDGE = int(os.environ.get("EDGE", 0))  # 1: a name of two characters only where no other kanji touches it; 2: every name; BEFORE and AFTER may touch it
BEFORE, AFTER = set("都道府県市区郡町村字"), set("都道府県市区郡町村〇一二三四五六七八九十大字内駅")
OKURI = set("るりすしせくけきっられろめむみつぐげぎぶべびうえい")  # behind a name of two characters: more likely a verb, 押切る
FAIR, LEAST = float(os.environ.get("FAIR", 0.8)), int(os.environ.get("LEAST", 2))


def free(text, a, b, last):
    return (a == 0 or a == last or not is_han(text[a - 1]) or text[a - 1] in BEFORE) and (b == len(text) or text[b] not in OKURI and (not is_han(text[b]) or text[b] in AFTER))


def find(names, longest, text):
    """-> (place, name) of the names in the text"""
    i, last = 0, -1
    while i < len(text):
        for n in range(min(longest, len(text) - i), 1, -1):
            if text[i : i + n] in names and (EDGE == 0 or EDGE == 1 and n > 2 or free(text, i, i + n, last)):
                last = i + n
                yield i, text[i : i + n]
                i += n
                break
        else:
            i += 1


def inside(names, text):
    return [(a, text[a:b]) for a in range(len(text)) for b in range(a + 2, len(text) + 1) if text[a:b] in names]


def read(F, texts, names=None):
    """readings the font shows; "?" = none"""
    at, win = F.windows(texts)
    r = [["?" if is_han(c) else None for c in t] for t in texts]
    for (n, i), k, j in zip(at, win[:, 4].tolist(), F.ask(win)[2].tolist()):
        if j != F.top:
            r[n][i] = F.kana[F.cand[k, j]]
    if names:
        longest = max(map(len, names))
        for t, x in zip(texts, r):
            for i, name in find(names, longest, t):
                for j, v in enumerate(names[name]):
                    if v is not None:
                        x[i + j] = v
    return r


def main(gsub, table, sources, texts, out):
    F, said = First(table, gsub), defaultdict(set)
    from rules import load

    for p in sources.split(","):
        here = defaultdict(set)
        for t, lab in load(p):
            here[t].add(tuple(x if is_han(c) else None for c, x in zip(t, lab)))
        for t, v in here.items():  # a city goes before a part of a town with the same name
            said[t] = v if "cities" in p else said[t] | v
    n, slots = Counter(), {}
    names = {}
    for t, v in said.items():
        if len(t) < LEAST or len(v) > 1 or not is_han(t[0]):
            n["short, or several readings"] += 1
            continue
        lab = next(iter(v))
        ok = True
        for c, x in zip(t, lab):
            if x is not None:
                k = F.char.get(c)
                if k is None or not F.has[k]:
                    ok = False
                    break
                s = slots.setdefault(k, {F.kana[q] for q in F.cand[k] if q >= 0})
                ok &= x in s
        if ok:
            names[t] = lab
        else:
            n["a reading without a slot"] += 1
    ts = list(names)
    wrong = {t: names[t] for t, x in zip(ts, read(F, ts)) if any(a is not None and a != b for a, b in zip(names[t], x))}
    print(len(said), "names;", dict(n), len(wrong), "of", len(names), "are not read right by the table", flush=True)
    other = defaultdict(set)
    for line in open(os.environ.get("WORDS", "build/words-all.jsonl"), encoding="utf-8"):
        if '"common": true' in line and (w := json.loads(line))["t"] in wrong:
            other[w["t"]].add("".join(x[1] or x[0] for x in w["s"]).replace("~", ""))
    alike = {t for t, v in other.items() if "".join(x.split("/")[0] if x not in (None, "~") else "" if x else c for c, x in zip(t, wrong[t])) not in {y.split("/")[0] for y in v}}
    wrong = {t: v for t, v in wrong.items() if t not in alike}
    print(len(alike), "are written like a common word that is read otherwise:", *sorted(alike)[:12], flush=True)
    good, bad, longest = Counter(), Counter(), max(map(len, wrong))
    for spec in texts.split(","):
        path, _, m = spec.partition(":")
        data = load(path)[: int(m) if m else None]
        hits = [(t, lab, h) for t, lab in data if (h := list(find(wrong, longest, t)))]
        shown = read(F, [t for t, _, _ in hits])
        for (_, lab, h), x in zip(hits, shown):
            for i, name in h:
                want = names[name]
                diff = [j for j, v in enumerate(want) if v is not None and x[i + j] != v and lab[i + j] not in (None, "?")]
                if diff:
                    (good if all(lab[i + j] == want[j] for j in diff) else bad)[name] += 1
    drop = {t for t in bad if good[t] < FAIR * (good[t] + bad[t])}
    print(f"in the texts: {sum(good.values())} places set right, {sum(bad.values())} set wrong; {len(drop)} names dropped:", *[t for t, _ in bad.most_common(20) if t in drop], flush=True)
    keep = {t: v for t, v in wrong.items() if t not in drop}
    n = len(keep)
    for t, v in names.items():
        if t not in wrong and any(x != t for _, x in inside(keep, t)):
            keep[t] = v
    held = len(keep) - n
    for t, _, kind in json.load(open(os.environ["CITY"], encoding="utf-8")):
        if kind == "city" and t[-1] in "町村" and t in keep:
            for c in "長民立議政営史":
                keep[t + c] = (*keep[t][:-1], None, None)
    print(f"{n} names; to protect others {held} names the table reads right, {len(keep) - n - held} of towns and villages")
    json.dump(keep, open(out, "w", encoding="utf-8"), ensure_ascii=False)
    print(len(keep), "names listed,", sum(map(len, keep)), "characters")


if __name__ == "__main__":
    main(*sys.argv[1:])
