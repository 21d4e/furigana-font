"""The doubtful readings with our proposals, as data for the page a person looks through.  usage: review_page.py doubtful.json review_advice.txt out.json"""

import hashlib
import json
import re
import sys

D = {c: i for i, c in enumerate("零一二三四五六七八九")}
SAY = dict(zip("一二三四五六七八九", "いち に さん し ご ろく しち はち く".split()))
SMALL = {"ゆ": "ゅ", "よ": "ょ", "や": "ゃ"}


def approx(w):
    """二三 = two or three, 十二三 = twelve or thirteen"""
    m = re.fullmatch("([二三四五六七八九]?十)?([一二三四五六七八])([二三四五六七八九])", w)
    if m and D[m[3]] == D[m[2]] + 1:
        head = m[1] or ""
        return ("".join(SAY.get(c, "じゅう") for c in head)).replace("し", "よん").replace("く", "きゅう") + SAY[m[2]] + SAY[m[3]]


def main(src, advice, out):
    d = json.load(open(src, encoding="utf-8"))
    told = {}
    for line in open(advice, encoding="utf-8"):
        if line[0] != "#" and line.strip():
            w, r, a = line.rstrip("\n").split("|")
            told[w, r] = a
    rows, seen, bare = [], {}, []
    for x in d["rows"]:
        w, r = x["word"], x["reading"]
        if x["kind"] == "unknown":
            bare.append([w, x["n"]])
            continue
        share = x["differ"] / (x["agree"] + x["differ"]) if "agree" in x else 1
        if x["kind"] == "people" and share < 0.3 or x["n"] < 5:
            continue
        if (w, r) in seen:  # found in two ways
            if "people" in x:
                seen[w, r]["p"] = x["people"][:2]
            continue
        a = told.get((w, r))
        if not a:
            small = [y for y in x["dict"] if y != r and y.translate(str.maketrans("ゅょゃ", "ゆよや")) == r]
            if small:
                a = ">" + small[0]
            elif approx(w):
                a = ">" + approx(w)
            elif re.fullmatch("[一二三四五六七八九十百千万]+", w) or r[-1] == "の" and r[:-1] in x["dict"]:
                a = "="
            else:
                print("no proposal:", w, r, x["n"])
                a = "?="
        ask, a = a[0] == "?", a.lstrip("?")
        g = "ask" if ask else {"=": "keep", ">": "fix", "~": "vary"}[a[0]]
        row = {"i": hashlib.sha1(f"{w}|{r}".encode()).hexdigest()[:10], "w": w, "r": r, "n": x["n"], "g": g, "v": {"=": "keep", ">": "fix", "~": "vary"}[a[0]], "t": a[1:], "d": x["dict"][:4], "s": [[p[-10:], q[:10]] for p, _, q, _ in x["show"][:3]]}
        if "people" in x:
            row["p"] = x["people"][:2]
        seen[w, r] = row
        rows.append(row)
    json.dump({"total": sum(d["total"].values()), "rows": rows, "bare": bare}, open(out, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    for g in ("ask", "fix", "vary", "keep"):
        xs = [x for x in rows if x["g"] == g]
        print(g, len(xs), sum(x["n"] for x in xs), " ".join(f"{x['w']}({x['r']}{'→' + x['t'] if x['t'] else ''})" for x in xs[:12]))
    print("bare", len(bare), sum(n for _, n in bare))


if __name__ == "__main__":
    main(*sys.argv[1:])
