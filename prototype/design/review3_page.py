"""The third list of doubtful readings, only those that could not be decided, as data for design/review3/index.html.
usage: review3_page.py review3.json out.json text.jsonl ...     (the texts give the whole sentence)"""

import json
import sys

from review3_apply import ident

# a reading that seems likeliest, and other readings worth offering
GUESS = {"中条": "なかじょう", "佑季": "ゆうき", "出宮": "でみや", "大寺": "だいじ たいじ おおでら", "女山": "めやま", "徳一": " とくいち", "明蔵": " めいぐら みょうぐら", "本橋": "もとはし", "松栄": "しょうえい", "河内": "こうち",
         "秀三": " ひでみ", "美子": "よしこ", "豊島": "とよしま", "赤須": "あかす", "鳥谷": " とや", "麻子": "あさこ", "一": " はじめ", "告": " つぐ", "渉": "わたる", "角": " すみ", "化人": " けにん", "本木": " もとき", "元一": " もとかず",
         "冨山": " とみやま", "安福": " やすふく あぶく", "城山": "しろやま", "諸村": " もろむら", "佳津": " かつ", "卓史": " たくじ"}
WHOLE = {"一": (2, 0, "村田一"), "佳津": (1, 1, "澤佳津伎"), "明蔵": (1, 0, "東明蔵"), "仏": (0, 1, "仏山"), "原": (2, 0, "観音原"), "告": (2, 0, "椢原幸告"), "愛": (2, 1, "山崎愛香"), "渉": (2, 0, "鳴門渉"), "神": (0, 1, "神山"), "義": (2, 1, "結城義聞"),
         "角": (0, 1, "角谷"), "護": (1, 0, "芽護"), "賢": (2, 0, "天野賢")}
review, out, *texts = sys.argv[1:]
rows = [x for x in json.load(open(review, encoding="utf-8")) if x["k"] == "ask"]
found = {}
for p in texts:
    for line in open(p, encoding="utf-8"):
        t = json.loads(line)["t"]
        for x in rows:
            k = x["a"] + x["w"] + x["b"]
            if ident(x) not in found and k in t:
                i = t.index(k) + len(x["a"])
                found[ident(x)] = t[:i], t[i + len(x["w"]) :]
data = []
for x in rows:
    a, b = found[ident(x)]
    g = GUESS.get(x["w"], "")
    likely = "" if g[:1] in ("", " ") else g.split()[0]
    names = list(dict.fromkeys([*([likely] if likely else []), x["r"], x["o"], *g.split()]))
    data.append({"i": ident(x), "w": x["w"], "r": x["r"], "p": likely, "c": names[:5], "a": a, "b": b, "n": WHOLE.get(x["w"], (0, 0, ""))[2]})
json.dump({"rows": data}, open(out, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print(len(data), [(d["w"], d["c"], d["p"]) for d in data])
