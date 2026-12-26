"""Is our own data sound? For each file: broken records, repeated lines, readings withheld ("?"), and lines shared with the other files.

usage: dataset_check.py name=file.jsonl[:from[:to]] ...        A name that starts with "test/" is test data; the rest teaches.
Prints characters and line numbers, never the text: the result is in Git, and much of the text is not ours to publish.
"""

import json
import re
import sys
from collections import Counter, defaultdict

HAN = re.compile("[一-鿿㐀-䶿々]")
KANA = re.compile("[ぁ-ゖァ-ヺー゛゜・]+")
where, stats, odd = defaultdict(set), {}, defaultdict(list)
for arg in sys.argv[1:]:
    name, rest = arg.split("=")
    path, a, b = (rest.split(":") + ["", ""])[:3]
    c, seen = Counter(), Counter()
    for i, line in enumerate(open(path, encoding="utf-8")):
        if i < int(a or 0) or (b and i >= int(b)):
            continue
        d = json.loads(line)
        t = d["t"]
        c["lines"] += 1
        seen[t] += 1
        if "".join(s[0] for s in d["s"]) != t:
            c["broken"] += 1
            odd[name, "broken"].append(f"line {i + 1}")
        for k, r, _ in d["s"]:
            n = len(HAN.findall(k))
            if n:
                c["kanji"] += n
                what = "none" if r in ("", "∅") else "?" if "?" in r else "~" if r == "~" else "ok" if KANA.fullmatch(r.split("/")[0]) else "strange"
                c[what] += n
                if what in ("none", "strange"):
                    odd[name, what].append(f"{k}={r} (line {i + 1})")
    c["repeats"] = c["lines"] - len(seen)
    for t in seen:
        where[t].add(name)
    stats[name] = c
print(f"{'':22}" + "".join(f"{x:>11}" for x in ("lines", "kanji", "?", "none", "strange", "broken", "repeats")))
for n, c in stats.items():
    print(f"{n:22}" + "".join(f"{c[x]:>11,}" for x in ("lines", "kanji", "?", "none", "strange", "broken", "repeats")))
pairs = Counter()
for names in where.values():
    if len(names) > 1:
        names = sorted(names)
        pairs.update((x, y) for i, x in enumerate(names) for y in names[i + 1 :])
print("\nlines in two files")
for (x, y), n in pairs.most_common():
    leak = x.startswith("test/") != y.startswith("test/")
    print(f"{n:>9,}  {x} | {y}{'   <- taught and tested' if leak else ''}")
for (n, what), v in odd.items():
    print(f"\n{n}: {what} {len(v):,}", *v[:6], sep=" / ")
