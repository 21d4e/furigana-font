"""Put a person's answers into the final test's gold.json.  usage: final_answers.py dir      (from prototype/)

dir holds gold.json (final_gold.py), page/final.json, answers.json (the page's review/answers) and longer.json ("n:a-b" -> readings, for answers
that name more than the word asked about); also.json ("n:a" -> readings just as good, found on going through every font's mistakes). "how" becomes "person" where a person chose the reading or looked at it. Unsure: left out.
"""
import json
import sys
from collections import Counter

F = sys.argv[1]
load = lambda n: json.load(open(f"{F}/{n}"))  # noqa: E731
gold, page, A, longer = load("gold.json"), load("page/final.json"), load("answers.json")["a"], load("longer.json")
D = load("read.json")
seen = {i for k, a in A.items() if k.startswith("seen:") for i in a["ids"]}
seen |= {i for r in page["mine"] if r["i"] in seen for i in r["all"][:1]}
new, count = [], Counter()
spans = {}
for k, g in longer.items():
    n, ab = k.split(":")
    a, b = map(int, ab.split("-"))
    spans[int(n), a, b] = g
for r in gold:
    at = f"{r['n']}:{r['a']}"
    if any(n == r["n"] and r["a"] < b and a < r["b"] for n, a, b in spans):
        continue
    a = A.get(at)
    if a and a["v"] in ("fix", "any"):
        r.update(g=a["t"].split("/"), how="person")
    elif a and a["v"] in ("unsure", "no") and not a["t"]:
        r.update(g=None, how="unsure")
    elif a and a["v"] == "no":
        r.update(g=[a["t"]], how="person")
    elif at in seen and r["g"]:
        r["how"] = "person"
    new.append(r)
for r in new:
    r["g"] = r["g"] and r["g"] + load("also.json").get(f"{r['n']}:{r['a']}", [])
for (n, a, b), g in spans.items():
    new.append(dict(n=n, a=a, b=b, w=D[n]["t"][a:b], g=g, how="person"))
new.sort(key=lambda r: (r["n"], r["a"]))
json.dump(new, open(F + "/gold-checked.json", "w"), ensure_ascii=False)
print(Counter(r["how"] for r in new), sum(1 for r in new if r["g"]), "words scored")
