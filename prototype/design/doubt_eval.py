"""Rule tables on names of a dictionary (whole names, against its own readings) and on ordinary text (kanji by kanji, against Mecari).

usage: doubt_eval.py names.json:start:end name=texts.jsonl[:start:end],... rules.pkl ...
"""

import json
import multiprocessing as mp
import pickle
import sys

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from chromium_view import chromium_runs
from distill import is_han, load, predict
from doubt import same
from kana import canon

BARE = "?"
names_path, a, b = sys.argv[1].split(":")
names = json.load(open(names_path))[int(a) : int(b)]
sets = []
for s in sys.argv[2].split(","):
    title, spec = s.split("=")
    path, *cut = spec.split(":")
    texts = load(path)
    sets.append((title, texts[int(cut[0]) : int(cut[1])] if cut else texts))
kana = lambda r: "" if r in (None, "~", BARE) else r.split("/")[0]  # noqa: E731


def read(idx, t):
    got = [(predict(idx, t, i, "any") or BARE) if is_han(c) else None for i, c in enumerate(t)]
    p = 0
    for i in range(len(t) + 1):  # two kanji, one without a reading: none is shown (PAIR in build_combined.py)
        if i == len(t) or got[i] is None:
            if i - p == 2 and BARE in got[p:i]:
                got[p:i] = [BARE, BARE]
            p = i + 1
    return got


def job(path):
    idx = {k: (rs[0][3], {(t, a, b): r for t, a, b, r in rs[1:]}) for k, rs in pickle.load(open(path, "rb")).items()}
    out = [path.rsplit("/", 1)[-1]]
    pct = lambda c: " / ".join(f"{100 * x / sum(c):5.2f}" for x in c)  # noqa: E731
    for kind in (None, "place", "surname", "person", "fem", "masc"):
        c = [0, 0, 0]
        for n, gold, kinds in names:
            if kind is None or kind in kinds:
                got = read(idx, n)
                c[2 if BARE in got else int(canon("".join(map(kana, got))) not in {canon(r) for r in gold})] += 1
        out.append(f"   {'names, ' + (kind or 'all'):28} {pct(c)}   of {sum(c)}")
    for title, texts in sets:
        for view in ("whole line", "Chromium"):
            c = [0, 0, 0]
            for t, lab in texts:
                for lo, hi in [(0, len(t))] if view == "whole line" else chromium_runs(t):
                    for g, want in zip(read(idx, t[lo:hi]), lab[lo:hi]):
                        if want:
                            c[2 if g == BARE else int(not same(g, want))] += 1
            out.append(f"   {title + ', ' + view:28} {pct(c)}   of {sum(c)}")
    return "\n".join(out)


print("right / wrong / without ruby, in %")
with mp.get_context("fork").Pool(4) as pool:
    for text in pool.imap(job, sys.argv[3:]):
        print(text, flush=True)
