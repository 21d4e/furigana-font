"""Words written alone: right / wrong / bare for each table.  usage: words_now.py adding-folder picked.jsonl names-test.json common.jsonl readings.pkl ...
Shown apart: words that were taught and words that were held back (pick.py)."""

import json
import sys
from collections import Counter

folder, picked, names, common, *tables = sys.argv[1:]
sys.path[:0] = ["design", folder, folder + "/../../common", folder + "/../../rule-ml"]
from other_text import canon, is_han, spoken
from whole_names import Scores

R = [json.loads(x) for x in open(picked, encoding="utf-8")]
R = [r for r in R if not r.get("drop") and {"words", "sudachi"} & set(r["src"])]
both = lambda r: {"words", "sudachi"} <= set(r["src"])  # noqa: E731
sets = {"added words, taught": [(r["t"], [r["gold"]]) for r in R if not r["held"]], "added words, held": [(r["t"], [r["gold"]]) for r in R if r["held"]],
        "held, in both dictionaries": [(r["t"], [r["gold"]]) for r in R if r["held"] and both(r)]}  # fmt: skip
sets["other common words"] = [(x["t"], x["gold"]) for x in map(json.loads, open(common, encoding="utf-8")) if x["same"] and x["common"] and all(map(is_han, x["t"]))]
test = json.load(open(names))[13000:]
sets["places not taught"] = [(n, g) for n, g, k in test if "place" in k]
sets["other names not taught"] = [(n, g) for n, g, k in test if "place" not in k]
for p in tables:
    s = Scores(p)
    print(p)
    for k, rows in sets.items():
        c = Counter()
        for (t, gold), x in zip(rows, s.read([t for t, _ in rows])):
            v = spoken(t, x, 0, len(t))
            c["bare" if v is None else "right" if canon(v) in {canon(g) for g in gold} else "wrong"] += 1
        print(f"   {k:28} {len(rows):7,}  " + " / ".join(f"{c[z] / c.total():.1%}" for z in ("right", "wrong", "bare")))
