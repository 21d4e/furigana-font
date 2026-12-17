"""Throwaway: distil proper nouns by letting the teacher read dictionary names put into sentences.
usage: ne_distill.py stations.json tatoeba.jsonl ne_station.jsonl ne_place.jsonl
The station list (gold readings) is only used for scoring and is not in this repository."""
import json
import re
import sys
import time
from collections import defaultdict

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/feasibility/distill")
from distill import evaluate, index, is_han, learn, load, predict

stations, tatoeba, ne_station, ne_place = sys.argv[1:5]
A, I, U, E, O = "あかがさざただなはばぱまやらわぁゃ", "いきぎしじちぢにひびぴみりぃ", "うくぐすずつづぬふぶぷむゆるぅゅ", "えけげせぜてでねへべぺめれぇ", "おこごそぞとどのほぼぽもよろをぉょ"


def canon(s):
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
    if any(is_han(c) for c in name):
        gold[name].add(canon(reading))
train, held = load(tatoeba, 130000), load(tatoeba, 20000, 130000)
st, pl = load(ne_station), load(ne_place)


def stations_right(idx, tier, frame):
    ok = 0
    for name, readings in gold.items():
        text = frame.format(name)
        r = "".join((predict(idx, text, i, tier) or "?").split("/")[0].replace("~", "") if is_han(c) else c for i, c in enumerate(name))
        ok += canon(r) in readings
    return ok / len(gold)


print(f"{len(gold)} station names; sentences: tatoeba {len(train)}, station names {len(st)}, place names {len(pl)}")
print("data | min gain | context | rules | kanji | stations 'X駅に着いた。' | stations 'Xまで歩く。' | Tatoeba held-out (agreement with Mecari)")
for label, data, gain in (("tatoeba", train, 2), ("+ stations", train + st, 2), ("+ stations", train + st, 1), ("+ stations + places", train + st + pl, 2), ("+ stations + places", train + st + pl, 1)):
    for tier in ("any", "han"):
        t = time.time()
        rules = learn(data, tier, gain)
        idx = index(rules)
        print(f"{label} | {gain} | {'kana visible' if tier == 'any' else 'kanji only'} | {sum(len(v) - 1 for v in rules.values())} | {len(rules)} | {stations_right(idx, tier, '{}駅に着いた。'):.1%} | "
              f"{stations_right(idx, tier, '{}まで歩く。'):.1%} | {evaluate(idx, held, tier)[0]:.1%} | {time.time() - t:.0f}s", flush=True)
