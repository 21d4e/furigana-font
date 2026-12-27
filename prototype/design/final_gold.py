"""The final test: one accepted reading, or several, for every word with kanji.  usage: final_gold.py dir      (from prototype/)

dir holds rows.json (final_compare.py), todo.json + verdict.txt (the disagreements and what was decided on reading them: m Mecari's, s Sudachi's,
"a/b" these, x leave out, ?.. ask a person) and agreed_fix.json (words all analyzers misread). Writes gold.json and page/final.json.
"""
import json
import random
import re
import sys
from collections import defaultdict

F = sys.argv[1]
load = lambda n: json.load(open(f"{F}/{n}"))  # noqa: E731
hira = lambda s: "".join(chr(ord(c) - 96) if "ァ" <= c <= "ヶ" else c for c in s)  # noqa: E731
KANA = re.compile("[ぁ-ゖー]+(/[ぁ-ゖー]+)*")
D, R, T, fix = load("read.json"), load("rows.json"), load("todo.json"), load("agreed_fix.json")
said = dict(x.split(" ", 1) for x in open(F + "/verdict.txt").read().replace("\n", "").split("|"))
said = {(T[int(i)]["n"], T[int(i)]["a"]): v for i, v in said.items()}
# the same words everywhere: both are right wherever they stand
BOTH = {"私": "わたし/わたくし", "私たち": "わたしたち/わたくしたち", "日本": "にほん/にっぽん", "日本人": "にほんじん/にっぽんじん", "日本語": "にほんご/にっぽんご",
        "昨日": "きのう/さくじつ", "今日": "きょう/こんにち", "行き": "いき/ゆき", "行く": "いく/ゆく", "今日は": "きょうは", "等": "とう/など"}
out = []
for r in R:
    at, x = (r["n"], r["a"]), r["r"]
    if r["dig"]:
        continue
    v, how = said.get(at), "read"
    if f"{at[0]}:{at[1]}" in fix:
        w, v = fix[f"{at[0]}:{at[1]}"]
        assert w == r["w"], (at, r["w"])
    elif v is None and r["w"] in BOTH and (r["w"] != "等" or x["mecari"] == "とう"):
        v = BOTH[r["w"]]
    elif v is None:
        v, how = x["sudachi"], "agree"
        assert r["kind"] == "agree", r
    ask = v.startswith("?")
    v = {"m": x["mecari"], "s": x["sudachi"]}.get(v, v.lstrip("?"))
    v = hira(re.sub(r"\(.*", "", v)).replace(" ", "")
    if v == "x" or not KANA.fullmatch(v):
        out.append(dict(n=r["n"], a=r["a"], b=r["b"], w=r["w"], g=None, how="out"))
        continue
    own = how == "read" and hira(x["mecari"]) != v
    out.append(dict(n=r["n"], a=r["a"], b=r["b"], w=r["w"], g=v.split("/"), how="ask" if ask else "changed" if own else how))
json.dump(out, open(F + "/gold.json", "w"), ensure_ascii=False)


def card(r, near=22):
    t = D[r["n"]]["t"]
    return dict(i=f"{r['n']}:{r['a']}", w=r["w"], a=t[max(0, r["a"] - near): r["a"]], b=t[r["b"]: r["b"] + near], c=r["g"], k=D[r["n"]]["k"])


rnd = random.Random(20261227)
kind = lambda r: D[r["n"]]["k"]  # noqa: E731
sample = []
for k in ("talk", "web", "wiki", "news", "novels"):
    sample += rnd.sample([r for r in out if r["how"] == "agree" and kind(r) == k], 30) + rnd.sample([r for r in out if r["how"] == "read" and r["w"] not in BOTH and kind(r) == k], 6)
types = defaultdict(list)
for r in out:
    if r["how"] == "changed" and r["w"] not in BOTH:
        types[r["w"], tuple(r["g"])].append(r)
page = dict(ask=[card(r, 40) for r in out if r["how"] == "ask"], sample=[card(r) for r in sample], mine=[dict(card(v[0]), all=[f"{r['n']}:{r['a']}" for r in v]) for v in types.values()])
json.dump(page, open(F + "/page/final.json", "w"), ensure_ascii=False)
from collections import Counter
print(Counter(r["how"] for r in out), {k: len(v) for k, v in page.items()}, {k: sum(1 for r in out if r["g"] and kind(r) == k) for k in ("talk", "web", "wiki", "news", "novels")})
print([(r["w"], D[r["n"]]["t"][max(0, r["a"]-5):r["b"]+5]) for r in out if r["how"] == "out"])
