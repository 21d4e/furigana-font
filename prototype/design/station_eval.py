"""Throwaway: how well are station names read? Mecari, the distilled rule table, and JMnedict against a station list.
The station list is not in this repository (no licence to redistribute); pass its parsed form.
usage: station_eval.py stations.json names.jsonl frames.jsonl train.jsonl
  stations.json: [[name, reading, ...], ...]; names/frames.jsonl: Mecari output for "name" and "name駅に着いた。" in sorted-name order"""
import json
import re
import sqlite3
import sys
from collections import defaultdict

import jamdict_data

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/feasibility/distill")
from distill import index, is_han, learn, load, predict

stations, names_path, frames_path, train_path = sys.argv[1:5]
A, I, U, E, O = "あかがさざただなはばぱまやらわぁゃ", "いきぎしじちぢにひびぴみりぃ", "うくぐすずつづぬふぶぷむゆるぅゅ", "えけげせぜてでねへべぺめれぇ", "おこごそぞとどのほぼぽもよろをぉょ"


def canon(s):
    """One spelling for long vowels (とうきょう = とーきょー), hiragana only."""
    s = "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s if not c.isspace())
    out = ""
    for c in s:
        p = out[-1] if out else ""
        row = next((r for r in (A, I, U, E, O) if p and p in r), "")
        long = (c == "あ" and row == A) or (c == "い" and row in (I, E)) or (c == "う" and row in (U, O)) or (c == "え" and row == E) or (c == "お" and row == O)
        out += "ー" if long else c
    return re.sub("ー+", "ー", out)


gold = defaultdict(set)
for name, reading, *_ in json.load(open(stations)):
    gold[name].add(canon(reading))
names = sorted(gold)


def mecari(path, tail):
    out = {}
    for name, line in zip(names, open(path, encoding="utf-8")):
        s, text, got = json.loads(line)["s"], "", ""
        for base, reading in s:
            if len(text) >= len(name):
                break
            text += base
            got += reading or base
        assert text == name, (name, text)
        out[name] = canon(got)
    return out


bare, framed = mecari(names_path, ""), mecari(frames_path, "駅に着いた。")
idx = index(learn(load(train_path, 130000), "any", 2))
rules = {}
for name in names:
    text = name + "駅に着いた。"
    r = "".join((predict(idx, text, i, "any") or "?").split("/")[0].replace("~", "") if is_han(c) else c for i, c in enumerate(name))
    rules[name] = canon(r)
db = sqlite3.connect(jamdict_data.JAMDICT_DB_PATH)
ne = defaultdict(list)
for text, kana in db.execute("select k.text, r.text from NEKanji k join NEKana r on k.idseq = r.idseq"):
    ne[text].append(canon(kana))
has = lambda n: any(g in ne.get(n, []) or g + "えき" in ne.get(n + "駅", []) for g in gold[n])  # noqa: E731
first = lambda n: bool(ne.get(n)) and ne[n][0] in gold[n]  # noqa: E731
kanji = [n for n in names if any(is_han(c) for c in n)]
rate = lambda f: f"{sum(map(f, kanji)) / len(kanji):.1%}"  # noqa: E731
print(f"{len(names)} station names, {len(kanji)} with kanji")
print("Mecari, name alone:", rate(lambda n: bare[n] in gold[n]))
print("Mecari, in 'X駅に着いた。':", rate(lambda n: framed[n] in gold[n]))
print("rule table distilled from 130k sentences:", rate(lambda n: rules[n] in gold[n]))
print("JMnedict has the name:", rate(lambda n: n in ne or n + "駅" in ne), "| has the right reading:", rate(has), "| right reading listed first:", rate(first))
print("Mecari (in sentence) or JMnedict has it:", rate(lambda n: framed[n] in gold[n] or has(n)))
wrong = [n for n in kanji if framed[n] not in gold[n]]
print(f"Mecari wrong on {len(wrong)}; JMnedict has the right reading for {sum(map(has, wrong))} of them")
amb = [n for n in kanji if len(set(ne.get(n, []))) > 1]
print(f"names with several readings in JMnedict: {len(amb)} ({len(amb) / len(kanji):.1%}); median candidates {sorted(len(set(ne[n])) for n in amb)[len(amb) // 2] if amb else 0}")
print("examples Mecari wrong:", [(n, framed[n], sorted(gold[n])[0]) for n in wrong[:300:25]])
