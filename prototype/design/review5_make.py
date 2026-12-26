"""The data of the fifth review page: kinds of context (taught_patterns.py), single places nobody could decide, and the
corrections that will be made unless the reader objects. Holds pieces of the texts, so the output stays out of git.

usage: review5_make.py kinds.json out.json places.json=verdicts.txt ...      (from prototype/)
places.json: [[text, line, character, word, reading now, reading proposed, ...], ...]; the texts are build/clean6/*.jsonl.
verdicts.txt: "keep 3 5", "hide 7" (ask) and "set 4=reading"; every other place gets the proposed reading."""

import collections
import hashlib
import json
import sys


def main(kinds, out, *pairs):
    d = json.load(open(kinds, encoding="utf-8"))
    ask, fix, count = [], [], collections.Counter()
    used = {tuple(p) for v in d["places"].values() for p in v}
    for pair in pairs:
        src, verdicts = pair.split("=")
        rows, say = json.load(open(src, encoding="utf-8")), {}
        for line in open(verdicts, encoding="utf-8"):
            v, *rest = line.split()
            for x in rest:
                n, _, r = x.partition("=")
                assert int(n) not in say and int(n) < len(rows), x
                say[int(n)] = (v, r)
        for n, (f, line, at, w, now, new, *_) in enumerate(rows):
            v, r = say.get(n, ("fix", ""))
            count[v] += 1
            if v == "keep" or (f + ".jsonl", line, at) in used:
                continue
            (ask if v == "hide" else fix).append([f, line, at, w, now, r or new])
    want = collections.defaultdict(dict)
    for x in ask + fix:
        want[x[0]][x[1]] = None
    for f, lines in want.items():
        for n, line in enumerate(open(f"build/clean6/{f}.jsonl", encoding="utf-8")):
            if n in lines:
                lines[n] = json.loads(line)["t"]
    rows = []
    for kind, xs in (("ask", ask), ("fix", fix)):
        for f, n, at, w, now, new in xs:
            t = want[f][n]
            assert t[at : at + len(w)] == w
            i = "p" + hashlib.sha1(f"{f}|{n}|{at}|{w}".encode()).hexdigest()[:9]
            a, b = t[max(0, at - (28 if kind == "ask" else 12)) : at], t[at + len(w) :][: 28 if kind == "ask" else 12]
            rows.append(dict(i=i, k=kind, w=w, now=now, new=new, a=a, b=b, at=[f, n, at]))
    rows.sort(key=lambda r: (r["w"], r["now"], r["new"]))
    assert len({r["i"] for r in rows}) == len(rows)
    json.dump(dict(kinds=d["rows"], ask=[r for r in rows if r["k"] == "ask"], fix=[r for r in rows if r["k"] == "fix"]), open(out, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(dict(count), "kinds", len(d["rows"]), sum(r["many"] for r in d["rows"]), "ask", len(ask), "fix", len(fix))


if __name__ == "__main__":
    main(*sys.argv[1:])
