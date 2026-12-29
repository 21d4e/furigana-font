"""Carries the corrections of the data set over to sentences only Mecari has read (more_sentences.sh).

usage: carry_over.py test before-folder after-folder
       carry_over.py apply before-folder after-folder in.jsonl[.xz]=out.jsonl[.xz] ...
before: the teaching texts as they were when the same steps had been done to them as to the added sentences (build/round1); after: the corrected
ones (build/taught).
A word is looked up with the words beside it, then with one of them, then alone; the first that was met MET times decides. If at least SURE
of those places were changed to one reading, so is this one. If fewer, but more than MAYBE, the place gets "?": nobody learns from it.
test: learns from three quarters of the sentences and prints how well the rest is corrected."""

import json
import lzma
import os
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

MET, SURE, MAYBE = (float(os.environ.get(k, v)) for k, v in (("MET", 2), ("SURE", 0.7), ("MAYBE", 0.3)))
TEXTS = ("labelled", "wikipedia", "cc", "novel-taught")
han = lambda c: "㐀" <= c <= "鿿" or c in "々〆ヶ" or "豈" <= c <= "﫿" or c >= "𠀀"  # noqa: E731


def words(s):
    """pieces -> [(word, [reading per piece as (characters, reading)])]"""
    out = []
    for base, reading, start in s:
        if start or not out:
            out.append([])
        out[-1].append((base, reading))
    return [("".join(b for b, _ in w), tuple(w)) for w in out]


def pairs(before, after, name):
    """-> for every sentence, [(word, its pieces before, its pieces after)]"""
    for n, (x, y) in enumerate(zip(open(f"{before}/{name}.jsonl", encoding="utf-8"), open(f"{after}/{name}.jsonl", encoding="utf-8"))):
        if name == "labelled" and n >= 130000:
            return
        x, y = json.loads(x), json.loads(y)
        if not y["t"] or x["t"] != y["t"]:
            continue
        a, b, pos, k = words(x["s"]), [], 0, 0
        new = [(p[0], p[1]) for p in y["s"]]
        for w, _ in a:  # the pieces of the new version that make up the same characters
            end, got = pos + len(w), []
            while k < len(new) and pos < end:
                got.append(new[k])
                pos += len(new[k][0])
                k += 1
            b.append(tuple(got))
            if pos != end:
                break
        else:
            yield [(w, p, q) for (w, p), q in zip(a, b)]


def keys(ws, i):
    w, p = ws[i][:2]
    left, right = ws[i - 1][0] if i else "^", ws[i + 1][0] if i + 1 < len(ws) else "$"
    return (left, w, p, right), (w, p, right), (left, w, p), (w, p)


def whole(job):  # -> the words a text had changed
    return {(w, p) for ws in pairs(*job[:3]) for w, p, q in ws if p != q and any(map(han, w))}


def count(job):  # -> how the changed words of a text are read, by what stands beside them; test: without every fourth sentence
    before, after, name, changed, test = job
    met = defaultdict(Counter)
    for n, ws in enumerate(pairs(before, after, name)):
        if test and n % 4 == 0:
            continue
        for i, (w, p, q) in enumerate(ws):
            if (w, p) in changed:
                for k in keys(ws, i):
                    met[k][q] += 1
    return dict(met)


def learn(before, after, ex, test=False):
    changed = set().union(*ex.map(whole, [(before, after, name) for name in TEXTS]))
    met = {}
    for part in ex.map(count, [(before, after, name, changed, test) for name in TEXTS]):
        for k, c in part.items():
            if k in met:
                met[k].update(c)
            else:
                met[k] = c
    return met, changed


def check(job):  # -> how the hidden sentences of a text come out, for each of the settings
    global MET, SURE, MAYBE
    before, after, name, settings = job
    n = {x: Counter() for x in settings}
    for m, ws in enumerate(pairs(before, after, name)):
        if m % 4:
            continue
        for i, (w, p, q) in enumerate(ws):
            if not any(map(han, w)):
                continue
            for x in settings:
                MET, SURE, MAYBE = x
                says = decide(*TABLE, ws, i)
                n[x]["changed" if p != q else "same", "left out" if says == "?" else "right" if (says or p) == q else "wrong"] += 1
    return n


def decide(met, changed, ws, i):
    """-> new pieces, None: as it is, "?": leave it out"""
    if tuple(ws[i][:2]) not in changed:
        return None
    for k in keys(ws, i):
        c = met.get(k)
        if c and c.total() >= MET:
            q, n = c.most_common(1)[0]
            if n >= SURE * c.total():
                return None if q == ws[i][1] else q
            return "?" if c.total() - c[ws[i][1]] > MAYBE * c.total() else None
    return None


def one(job):
    met, changed, src, out = *TABLE, *job.split("=")
    op = lambda p, m: lzma.open(p, m, encoding="utf-8", preset=1 if "w" in m else None) if p.endswith(".xz") else open(p, m[0], encoding="utf-8")  # noqa: E731
    n = Counter()
    with op(src, "rt") as f, op(out, "wt") as g:
        for line in f:
            d = json.loads(line)
            ws, s = words(d["s"]), []
            for i, (w, p) in enumerate(ws):
                q = decide(met, changed, ws, i) if any(map(han, w)) else None
                n["words"] += 1
                if q == "?":
                    n["left out"] += 1
                    q = tuple((b, "?" if any(map(han, b)) else r) for b, r in p)
                elif q is not None:
                    n["changed"] += 1
                s += [[b, r, int(k == 0)] for k, (b, r) in enumerate(q or p)]
            assert "".join(x[0] for x in s) == d["t"]
            g.write(json.dumps({"t": d["t"], "s": s}, ensure_ascii=False) + "\n")
    return f"{src}: {dict(n)}"


if __name__ == "__main__":
    mode, before, after, *jobs = sys.argv[1:]
    with ProcessPoolExecutor(2) as ex:
        TABLE = learn(before, after, ex, mode == "test")
    print(f"{len(TABLE[1])} words with a reading were changed somewhere, {len(TABLE[0])} contexts", flush=True)
    if mode == "test":
        settings = [(3, 0.7, 0.3), (2, 0.7, 0.3), (2, 0.6, 0.4), (3, 0.85, 0.15), (5, 0.7, 0.3)]
        total = {x: Counter() for x in settings}
        with ProcessPoolExecutor(2) as ex:
            for n in ex.map(check, [(before, after, name, settings) for name in TEXTS]):
                for x in settings:
                    total[x].update(n[x])
        for x, n in total.items():
            wrong = n["changed", "wrong"] + n["same", "wrong"]
            print(x, f"wrong words {sum(v for k, v in n.items() if k[0] == 'changed')} -> {wrong}, left out {n['changed', 'left out'] + n['same', 'left out']};", dict(n), flush=True)
    else:
        with ProcessPoolExecutor(int(os.environ.get("PROCS", 4))) as ex:
            for line in ex.map(one, jobs):
                print(line, flush=True)
