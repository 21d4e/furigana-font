"""When should a model's choice (decide.py) replace Mecari's reading?  A small logistic model learns it on one corpus and is tried on the other, both ways.

usage: decide_mix.py a.jsonl b.jsonl [more columns of scores for the same places: a2.jsonl b2.jsonl ...]
One example = Mecari's reading against another candidate: does the other one win?  Compared with the same thing without the language model's score, so that the model's own share shows."""

import json
import sys

import numpy as np

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from genre_text import hira
from other_text import sound

pairs = [sys.argv[i : i + 2] for i in range(1, len(sys.argv), 2)]
key = lambda r: (r["t"], r["a"], r["b"])  # noqa: E731
sets = []
for side in (0, 1):
    cols = [{key(r): r for r in map(json.loads, open(p[side], encoding="utf-8")) if r["m"] in r["c"]} for p in pairs]
    rows = [[c[k] for c in cols] for k in cols[0] if all(k in c for c in cols)]
    for ok in (True, False):
        xs = [r for r in rows if r[0]["ok"] == ok]
        for r in xs:
            r[0]["weight"] = r[0]["of"] / len(xs)
    sets.append(rows)


def features(r, use):
    a = r[0]
    m = a["c"].index(a["m"])
    n = np.log(np.array(a["n"], float) + 0.5)
    out = []
    for j in range(len(a["c"])):
        if j == m:
            continue
        same = sound(a["c"][j]) == sound(a["m"])
        one = a["b"] - a["a"] == 1
        base = [1, same, one, n[j] - n[m], (n[j] - n[m]) * same, len(a["c"]) > 2, a["n"][j] < 3]
        if use:
            for x in r:
                d = np.clip(x["s"][j] - x["s"][m], -15, 15) / 5
                base += [d, d * same, d * one, max(0, d - 1.5), d * (n[j] - n[m]) / 5]
        out.append((j, base))
    return out


def fit(rows, use):
    X, y, w = [], [], []
    for r in rows:
        for j, f in features(r, use):
            X.append(f)
            y.append(r[0]["right"][j] and not r[0]["ok"])
            w.append(r[0]["weight"])
    X, y, w = np.array(X, float), np.array(y, float), np.array(w)
    t = np.zeros(X.shape[1])
    for _ in range(60):  # Newton, with a little weight decay
        p = 1 / (1 + np.exp(-np.clip(X @ t, -30, 30)))
        g = X.T @ (w * (p - y)) + 3 * t
        H = (X.T * (w * p * (1 - p) + 1e-6)) @ X + 3 * np.eye(len(t))
        t -= np.linalg.solve(H, g)
    return t


def play(rows, t, use, cut):
    fixed = broken = hid_bad = hid_ok = 0
    for r in rows:
        ps = [(1 / (1 + np.exp(-float(np.dot(f, t)))), j) for j, f in features(r, use)]
        p, j = max(ps)
        w = r[0]["weight"]
        if p > cut:
            fixed += w * (r[0]["right"][j] and not r[0]["ok"])
            broken += w * (r[0]["ok"] and not r[0]["right"][j])
        q = sum(p for p, _ in ps)
        if q > 0.3:
            hid_bad += w * (not r[0]["ok"])
            hid_ok += w * r[0]["ok"]
    return fixed, broken, hid_bad, hid_ok


for a, b, name in ((0, 1, pairs[0][1]), (1, 0, pairs[0][0])):
    bad = sum(r[0]["weight"] for r in sets[b] if not r[0]["ok"])
    print(f"learned on the other, tried on {name.rsplit('/', 1)[-1]} ({len(sets[b])} places; Mecari wrong in {bad:.0f} words)")
    for use in (False, True):
        t = fit(sets[a], use)
        print("  with the model's score" if use else "  readings' frequencies only")
        for cut in (0.4, 0.5, 0.6, 0.7, 0.8):
            f, k, hb, ho = play(sets[b], t, use, cut)
            print(f"    change when surer than {cut}: fixes {f:4.0f} ({f / bad:.0%}), breaks {k:4.0f}, net {f - k:+5.0f}")
        print(f"    or hide where some other reading has over 30%: hides {hb:.0f} wrong and {ho:.0f} right ones")
