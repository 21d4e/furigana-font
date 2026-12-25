"""The second list of doubtful readings, as data for design/review2/index.html.
usage: review2_page.py kinds.json inherited.json review2_advice.txt out.json     (kinds: suspects.py, grouped by word, reading, other reading)"""

import hashlib
import json
import sys
from collections import Counter

kinds, inherited, advice, out = sys.argv[1:]
K = {(w, r, t): v for w, r, t, v in json.load(open(kinds, encoding="utf-8"))}
P = {(x[0], x[1]): x for x in json.load(open(inherited, encoding="utf-8"))}
rows = []
for line in open(advice, encoding="utf-8"):
    if line[0] == "#":
        continue
    how, w, r, *o, a = line.rstrip("\n").split("|")
    ask, a = a[0] == "?", a.lstrip("?")
    v = {"=": "keep", ">": "fix", "~": "vary"}[a[0]]
    row = {"i": hashlib.sha1(line.rsplit("|", 1)[0].encode()).hexdigest()[:10], "k": how, "w": w, "r": r, "g": "ask" if ask else v, "v": v, "t": a[1:]}
    if how == "t":
        xs = sorted(K[w, r, o[0]], key=lambda x: -x["p"])
        row |= {"n": len(xs), "o": o[0], "s": [[x["a"][-10:], x["b"][:10]] for x in xs[:: max(1, len(xs) // 6)][:6]]}
    else:
        x = P[w, r]
        row |= {"n": x[5], "o": x[2][0][0], "s": [[p[-10:], q[:10]] for p, q in x[7]], "p": [x[3], x[4]]}
    rows.append(row)
rows.sort(key=lambda x: (x["k"] == "t", -x["n"]))
json.dump({"rows": rows}, open(out, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
for g in ("ask", "fix", "vary", "keep"):
    xs = [x for x in rows if x["g"] == g]
    print(g, len(xs), "kinds,", sum(x["n"] for x in xs), "places", Counter(x["k"] for x in xs))
