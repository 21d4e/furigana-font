"""Cut the readings of dictionary words between the kanji as the corrected texts do: たんじょ|う -> たん|じょう. The reading of the whole word stays.

usage: align_cuts.py stats cuts.pkl texts.jsonl[:lines] ...      how the texts cut
       align_cuts.py words cuts.pkl in.jsonl out.jsonl           prints how many words changed
A cut is changed if the texts cut the same two kanji with the same reading otherwise (at least 2 times and 80 %), or if they hardly know one of
the two readings and know both of another cut at least 20 times."""

import json
import pickle
import sys
from collections import Counter, defaultdict

HAN = lambda c: "一" <= c <= "鿿" or "㐀" <= c <= "䶿" or c == "々"  # noqa: E731
ONE = lambda p: len(p[0]) == 1 and HAN(p[0]) and p[1] not in ("", "?")  # noqa: E731
FEW, OFTEN = 3, 20


def stats(out, *texts):
    pairs, single = defaultdict(Counter), Counter()
    for spec in texts:
        path, _, many = spec.partition(":")
        for n, line in enumerate(open(path, encoding="utf-8")):
            if many and n >= int(many):
                break
            s = json.loads(line)["s"]
            single.update((p[0], p[1]) for p in s if ONE(p))
            for p, q in zip(s, s[1:]):
                if ONE(p) and ONE(q) and not q[2]:
                    pairs[p[0] + q[0], p[1] + q[1]][p[1], q[1]] += 1
    pickle.dump((dict(pairs), single), open(out, "wb"))


def better(two, a, b, pairs, single):
    """-> the cut the texts would make, or None"""
    whole = a + b
    seen = pairs.get((two, whole))
    if seen:
        cut, n = seen.most_common(1)[0]
        return cut if cut != (a, b) and n >= 2 and n >= 0.8 * seen.total() else None
    known = lambda x, y: min(single[two[0], x], single[two[1], y])  # noqa: E731
    if known(a, b) >= FEW:
        return None
    n, k = max(((known(whole[:k], whole[k:]), k) for k in range(1, len(whole))), default=(0, 0))
    return (whole[:k], whole[k:]) if n >= OFTEN * max(1, known(a, b)) else None


def words(cuts, source, out):
    pairs, single = pickle.load(open(cuts, "rb"))
    changed = total = 0
    with open(out, "w", encoding="utf-8") as f:
        for line in open(source, encoding="utf-8"):
            d = json.loads(line)
            s, before = d["s"], json.dumps(d["s"])
            for _ in range(2):  # a changed pair can change the next one
                for p, q in zip(s, s[1:]):
                    if ONE(p) and ONE(q) and not q[2]:
                        p[1], q[1] = better(p[0] + q[0], p[1], q[1], pairs, single) or (p[1], q[1])
            changed += json.dumps(s) != before
            total += 1
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    print(f"{source}: {changed} of {total} words changed")


if __name__ == "__main__":
    {"stats": stats, "words": words}[sys.argv[1]](*sys.argv[2:])
