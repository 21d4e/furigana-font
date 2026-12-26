"""Put the fifth round of answers into the teaching text (page: review5/index.html).

usage: review5_apply.py jamdict.db kinds.json review5.json answers.json places.json neighbours.json in.jsonl=out.jsonl ...      (from prototype/)
kinds.json: taught_patterns.py run over the same in.jsonl files. review5.json: the page's data (review5_make.py).
answers.json: {"a": {id: {"v": "fix", "t": reading} | {"v": "varies"|"unsure"|"no"}}}. A kind without "fix" stays as taught;
a planned correction is made unless the answer is "no".
places.json: {id of a single place: [[offset from the place, characters, [label per character]], ...]}; the reader's answers
often name the neighbouring words too, so these are written out by hand. "?" shows no ruby. An empty list changes nothing.
neighbours.json: the same for planned corrections, for the characters beside them that have to change along."""

import json
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
import taught_patterns as T

# places that fell into a kind by its pattern but mean something else; they stay as taught
OTHER = {
    ("秦", "はた"): lambda a, b: re.match("と千|は辞し", b) or re.search("[ァ-ー]・$", a),
    ("下", "した"): lambda a, b: a.endswith("橋の"),
    ("側", "そば"): lambda a, b: a.endswith("木の"),
    ("造", "づくり"): lambda a, b: a.endswith("蔵六"),
}


def main(db, kinds, page, answers, places, beside, *pairs):
    import dictionary as D
    from distill import load

    said = json.load(open(answers, encoding="utf-8"))["a"]
    page, places = json.load(open(page, encoding="utf-8")), json.load(open(places, encoding="utf-8"))
    todo = defaultdict(lambda: defaultdict(list))  # file -> line -> [(start, characters, reading now, reading to give or labels, kind)]
    for i, xs in json.load(open(kinds, encoding="utf-8"))["places"].items():
        w, now = next(k[:2] for n, k in enumerate(T.kinds) if T.ident(n) == i)
        x = said.get(i, {})
        for f, n, at in xs if x.get("v") == "fix" and x["t"] != now else ():
            todo[f][n].append((at, w, now, x["t"], "kind"))
    for r in page["fix"]:
        if said.get(r["i"], {}).get("v") != "no":
            f, n, at = r["at"]
            todo[f + ".jsonl"][n].append((at, r["w"], r["now"], r["new"], "planned"))
    assert set(places) == {r["i"] for r in page["ask"]}
    for r in page["ask"]:
        f, n, at = r["at"]
        for off, chars, labels in places[r["i"]]:
            todo[f + ".jsonl"][n].append((at + off, chars, None, labels, "single"))
    beside = json.load(open(beside, encoding="utf-8"))
    for r in page["fix"]:
        f, n, at = r["at"]
        for off, chars, labels in beside.get(r["i"], ()) if said.get(r["i"], {}).get("v") != "no" else ():
            todo[f + ".jsonl"][n].append((at + off, chars, None, labels, "beside a planned one"))
    for t, lab in load("build/labelled.jsonl", 130000):
        for ch, x in zip(t, lab):
            if x is not None:
                D.freq.setdefault(ch, Counter())[x] += 1
    split = D.splitter(D.freq, D.kanjidic(sqlite3.connect(f"file:{db}?mode=ro", uri=True)))
    left, done = Counter(), Counter()
    for pair in pairs:
        src, out = pair.split("=")
        here, stat = todo[os.path.basename(src)], Counter()
        with open(src, encoding="utf-8") as lines, open(out + ".part", "w", encoding="utf-8") as f:
            for n, (line, (text, labels)) in enumerate(zip(lines, load(src), strict=True)):
                if n in here:
                    d, before = json.loads(line), list(labels)
                    now = {at: (w, r) for at, w, r in T.words(d["s"])}
                    for at, w, was, to, kind in here[n]:
                        b = at + len(w)
                        assert text[at:b] == w, (src, n, at, w)
                        if was is not None:
                            assert now[at] == (w, was), (src, n, at, w, was, now.get(at))
                            if kind == "kind" and (w, was) in OTHER and OTHER[w, was](text[:at], text[b:]):
                                stat["another sense"] += 1
                                continue
                            new = split(w, to) or ([to] if len(w) == 1 else None)
                            if not new:
                                left[w, was, to] += 1
                                continue
                            to = new
                        assert len(to) == len(w)
                        labels[at:b] = to
                        stat[kind] += 1
                    if labels != before:
                        starts, i = set(), 0
                        for base, _, s in d["s"]:
                            starts |= {i} if s else set()
                            i += len(base)
                        d["s"] = D.pieces(text, labels, starts)
                        assert "".join(p[0] for p in d["s"]) == d["t"]
                        stat["sentences"] += 1
                        line = json.dumps(d, ensure_ascii=False) + "\n"
                f.write(line)
        os.replace(out + ".part", out)
        done += stat
        print(out, dict(stat), flush=True)
    print("in all", dict(done), "cannot be split, left:", " ".join(f"{w}({r}→{t}){n}" for (w, r, t), n in left.items()))


if __name__ == "__main__":
    main(*sys.argv[1:])
