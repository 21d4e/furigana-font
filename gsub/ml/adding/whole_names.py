"""Place names the font keeps whole, because its scores misread them.  usage: whole_names.py readings.pkl names.jsonl words.jsonl texts.jsonl[:first n],... out.json

names.jsonl: gsub/data/place_names.py; words.jsonl: ordinary words with "common" and readings; texts: sentences with checked readings
A name is kept if
  - the scores do not read it as names.jsonl does, alone or in a sentence (AROUND). Cities, wards and so on always: beside another kanji 市 may become いち
  - it has one reading; a city goes before a part of a town of that name
  - no common word is written alike and read otherwise
  - in the texts it is right in at least FAIR of the places where it changes a reading
Two kinds are added to protect others: names the scores read right but that hold a kept one (十和田市 holds 十和田, elsewhere じゅうわだ), and towns and villages
before 長, 民 and so on (三春町 is みはるまち, 三春町長 is みはるちょうちょう), whose last character is left to the scores.
Last, city and town in a row (福島市本町) are kept if scores and names together misread them.
out.json: name -> readings of its characters, null = leave it to the scores
"""

import json
import os
import pickle
import sys
from collections import Counter, defaultdict

import numpy as np

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)) + p for p in ("/../../rule-ml", "/../../common")]
import answers as A
from rules import is_han, load

FAIR = 0.8
AROUND = ("", ""), ("", "の"), ("、", "に")
# A name of two characters counts only where no other kanji touches it, but these may: 福生 in 福生駅, not in 至福生活. Behind it no kana that make it a verb: 押切る
BEFORE, AFTER = "都道府県市区郡町村字", "都道府県市区郡町村〇一二三四五六七八九十大字内駅"
OKURIGANA = "るりすしせくけきっられろめむみつぐげぎぶべびうえい"
OFFICE = "長民立議政営史"


def free(text, a, b, last):
    before = a in (0, last) or not is_han(text[a - 1]) or text[a - 1] in BEFORE
    return before and (b == len(text) or text[b] not in OKURIGANA and (not is_han(text[b]) or text[b] in AFTER))


def find(names, longest, text):
    """-> (place, name): from left to right the longest name, as the font does it"""
    i, last = 0, -1
    while i < len(text):
        for n in range(min(longest, len(text) - i), 1, -1):
            if text[i : i + n] in names and (n > 2 or free(text, i, i + n, last)):
                last = i + n
                yield i, text[i : i + n]
                i += n
                break
        else:
            i += 1


class Scores:
    """what the scores say of every kanji, many at once"""

    def __init__(self, path):
        self.f = f = pickle.load(open(path, "rb"))
        d = f["contexts"]
        self.table, self.groups, self.cand, self.kana, self.top = d["table"], d["groups"], d["cand"], d["kana"], d["cand"].shape[1]
        self.char = {c: i + 2 for i, c in enumerate(d["chars"])}

    def vectors(self, s, k, a, b):
        u, of = np.unique(k << 26 | a << 13 | b, return_inverse=True)
        states = [A.state(self.table[x >> 26][s], self.groups[s], x >> 13 & 8191, x & 8191) for x in u.tolist()]
        return self.f[f"of{s}"][self.f[f"first{s}"][u >> 26] + np.array(states)][of].astype(np.int64)

    def read(self, texts, names=None):
        """-> readings of every text; "?" = no ruby, None = no kanji"""
        out, at, win = [["?" if is_han(c) else None for c in t] for t in texts], [], []
        for n, t in enumerate(texts):
            x = [0, 0, *(self.char.get(c, 1) for c in t), 0, 0]
            for i in range(len(t)):
                if x[i + 2] in self.table:
                    at.append((n, i))
                    win.append(x[i : i + 5])
        if win:
            f, w = self.f, np.array(win, np.int64)
            k = w[:, 2]
            a, b = self.vectors(0, k, w[:, 1], w[:, 0]), self.vectors(1, k, w[:, 3], w[:, 4])
            s = f["code0"][a].astype(np.int16) + f["code1"][b]
            o = np.sort(s, 1)
            show = np.where((o[:, -1] - o[:, -2] >= f["lead"]) | np.isin(k, f.get("always", [])), f["slots"][k, s.argmax(1)], self.top)
            pair = (k << 18 | a) << 18 | b
            p = np.searchsorted(f["but"], pair).clip(max=len(f["but"]) - 1)
            show = np.where(f["but"][p] == pair, f["say"][p], show)
            for (n, i), c, j in zip(at, k.tolist(), show.tolist()):
                if j != self.top:
                    out[n][i] = self.kana[self.cand[c, j]]
        if names:
            longest = max(map(len, names))
            for t, x in zip(texts, out):
                for i, name in find(names, longest, t):
                    for j, v in enumerate(names[name]):
                        if v is not None:
                            x[i + j] = v
        return out


def misread(scores, want, names=None):
    """the names of want whose readings do not all come out"""
    order, bad = list(want), set()
    for a, b in AROUND:
        for t, x in zip(order, scores.read([a + t + b for t in order], names)):
            if differ(want[t], x[len(a) :]):
                bad.add(t)
    return {t: want[t] for t in order if t in bad}


def differ(want, got):
    return [j for j, v in enumerate(want) if v is not None and got[j] != v]


def one_reading(path):
    said = {"city": defaultdict(set), "town": defaultdict(set), "address": defaultdict(set)}
    rows = load(path)
    with open(path, encoding="utf-8") as f:
        kinds = [json.loads(line)["kind"] for line in f]
    assert len(rows) == len(kinds)
    for (t, lab), kind in zip(rows, kinds):
        if is_han(t[0]) and len(t) > 1:
            said[kind][t].add(tuple(x if is_han(c) else None for c, x in zip(t, lab)))
    names = {t: next(iter(v)) for t, v in (said["town"] | said["city"]).items() if len(v) == 1}
    print(len(names), "names with one reading,", len(said["town"] | said["city"]) - len(names), "with several")
    return names, set(said["city"]), {t: next(iter(v)) for t, v in said["address"].items() if len(v) == 1 and len(t) > 3}


def spoken(t, lab):
    return "".join("" if x == "~" else c if x is None else x.split("/")[0] for c, x in zip(t, lab))


def main(table, source, words, texts, out):
    scores = Scores(table)
    names, cities, addresses = one_reading(source)
    wrong = misread(scores, names) | {t: v for t, v in names.items() if t in cities and len(t) > 2 and t[-1] in "都道府県市区町村郡"}
    print(len(wrong), "of them are cities or not read right by the scores")
    ordinary = defaultdict(set)
    with open(words, encoding="utf-8") as f:
        for line in f:
            if '"common": true' in line and (w := json.loads(line))["t"] in wrong:
                ordinary[w["t"]].add("".join(r or k for k, r, _ in w["s"]))
    alike = {t for t, v in ordinary.items() if spoken(t, wrong[t]) not in v}
    wrong = {t: v for t, v in wrong.items() if t not in alike}
    good, bad, longest = Counter(), Counter(), max(map(len, wrong))
    for spec in texts.split(","):
        path, _, n = spec.partition(":")
        hits = [(t, lab, h) for t, lab in load(path, int(n) if n else None) if (h := list(find(wrong, longest, t)))]
        for (_, lab, h), x in zip(hits, scores.read([t for t, *_ in hits])):
            for i, name in h:
                j = [j for j in differ(wrong[name], x[i : i + len(name)]) if lab[i + j] not in (None, "?")]
                if j:
                    (good if all(lab[i + a] == wrong[name][a] for a in j) else bad)[name] += 1
    unfair = {t for t in bad if good[t] < FAIR * (good[t] + bad[t])}
    print(f"left out: {len(alike)} written like a common word, {len(unfair)} that are mostly something else in the texts, such as", *[t for t, _ in bad.most_common(12)])
    keep = {t: v for t, v in wrong.items() if t not in unfair}
    count = [len(keep)]
    holds = lambda t: any(t[a:b] in wrong and t[a:b] not in unfair for a in range(len(t)) for b in range(a + 2, len(t) + 1) if b - a < len(t))  # noqa: E731
    keep |= {t: v for t, v in names.items() if t not in keep and t not in alike | unfair and holds(t)}
    count.append(len(keep) - sum(count))
    keep |= {t + c: (*v[:-1], None, None) for t, v in keep.items() if t in cities and t[-1] in "町村" for c in OFFICE}
    count.append(len(keep) - sum(count))
    keep |= misread(scores, {t: v for t, v in addresses.items() if t not in keep}, keep)
    count.append(len(keep) - sum(count))
    json.dump(keep, open(out, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"{len(keep)} names: {count[0]} misread, {count[1]} that hold one of these, {count[2]} towns and villages before {OFFICE}, {count[3]} of city and town")


if __name__ == "__main__":
    main(*sys.argv[1:])
