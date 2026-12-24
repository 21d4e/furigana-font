"""Would the networks of lutnet.py and zoo_nets.py help the font as it is? They read what the font leaves without ruby, where a kanji stands beside.

usage: lutnet_fill.py font.ttf data.npz names.json:start:end|names.json:: name=texts.jsonl:start:end ... -- net.pt ...
font.ttf: with its .names.json; shaped by HarfBuzz. A network speaks where it is surer than t. The font's own bar for showing a reading is
being right three times in four; ruby a network adds should reach the same. "added": what the network changed, names whole, text by kanji. SURE=0.99,0.999: other values of t.
"alone": the network in place of the font, showing as many readings as the font does.
"""

import json
import os
import sys

import numpy as np
import torch

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from chromium_view import chromium_runs
from distill import is_han, load
from kana import canon
from other_text import reader

cutat = sys.argv.index("--")
font, data, names_spec, *sets = sys.argv[1:cutat]
paths, sys.argv = sys.argv[cutat + 1 :], sys.argv[:1]
from lutnet import Float, Lut, W, answers  # noqa: E402
from zoo_nets import Net  # noqa: E402

torch.set_num_threads(2)
z = np.load(data)
cand, says = torch.from_numpy(z["cand"]).long(), [str(x)[1:] for x in z["kana"]]
chars = {str(c): i + 2 for i, c in enumerate(z["chars"])}
shape = reader(font)[0]
nets = []
for p in paths:
    d = torch.load(p)
    if "net" not in d:  # zoo_nets.py: <data>-<kind>.pt
        net = Net(p.rsplit("-", 1)[1][:-3], len(cand), len(says))
        net.load_state_dict(d)
        nets.append((p.rsplit("/", 1)[-1][:-3], net))
        continue
    net = {"float": Float, "lut": Lut}[d["kind"]](len(cand), len(says), d.get("classes"), d.get("states"))
    net.load_state_dict(d["net"])
    nets.append((p.rsplit("/", 1)[-1][:-3], net))


def fills(net, texts, base):  # -> for each text {place: (reading, how sure)}
    at = [(n, i) for n, (t, b) in enumerate(zip(texts, base)) for i, r in enumerate(b)
          if r == "?" and t[i] in chars and cand[chars[t[i]], 0] >= 0 and any(0 <= j < len(t) and is_han(t[j]) for j in (i - 1, i + 1))]  # fmt: skip
    out = [{} for _ in texts]
    win = np.array([[chars.get(texts[n][j], 1) if 0 <= j < len(texts[n]) else 0 for j in range(i - W, i + W + 1)] for n, i in at])
    for (n, i), g, s in zip(at, *answers(net, win, cand)):
        out[n][i] = (says[g], s)
    return out


def alone(net, texts, base):  # the network reads every kanji; as many are shown as the font shows, the surest first
    at = [(n, i) for n, t in enumerate(texts) for i, c in enumerate(t) if c in chars and is_han(c) and cand[chars[c], 0] >= 0]
    win = np.array([[chars.get(texts[n][j], 1) if 0 <= j < len(texts[n]) else 0 for j in range(i - W, i + W + 1)] for n, i in at])
    got, sure = answers(net, win, cand)
    cut = np.sort(sure)[::-1][min(len(sure) - 1, sum(is_han(c) and r not in ("?", None) for t, b in zip(texts, base) for c, r in zip(t, b)))]
    out = [[None] * len(t) for t in texts]
    for (n, i), g, s in zip(at, got, sure):
        out[n][i] = says[g] if s > cut else "?"
    return out


def by_name(got, gold):
    if "?" in got or None in got:
        return np.array([0, 0, 1])
    ok = canon("".join(r.split("/")[0] for r in got if r != "~")) in {canon(r) for r in gold}
    return np.array([ok, not ok, 0], int)


def by_kanji(got, gold):
    c = np.zeros(3, int)
    for g, r in zip(got, gold):
        if r:
            c[2 if g in ("?", None) else int(g != r)] += 1
    return c


def table(title, texts, gold, judge):
    base = [shape(t) for t in texts]
    now = sum(judge(b, g) for b, g in zip(base, gold))
    line = lambda c: " / ".join(f"{x / c.sum():6.2%}" for x in c)  # noqa: E731
    print(f"{title}, {now.sum()}: right / wrong / bare\n   {'the font':24} {line(now)}")
    for name, net in nets:
        if judge is by_kanji:
            print(f"   {name + ' alone':24} {line(sum(judge(x, g) for x, g in zip(alone(net, texts, base), gold)))}")
        f = fills(net, texts, base)
        for th in map(float, os.environ.get("SURE", "0.5,0.8,0.9,0.95").split(",")):
            c = sum(judge([x[i][0] if i in x and x[i][1] > th else r for i, r in enumerate(b)], g) for b, x, g in zip(base, f, gold))
            r, w = c[0] - now[0], c[1] - now[1]
            print(f"   + {name} > {th:<4}".ljust(28) + f"{line(c)}   added {r:5} right {w:5} wrong  = {r / max(1, r + w):.0%} right", flush=True)


path, *cut = names_spec.split(":")
names = json.load(open(path))[slice(*[int(x) if x else None for x in cut])]
table("names, whole", [n[0] for n in names], [n[1] for n in names], by_name)
for s in sets:
    title, spec = s.split("=")
    path, *cut = spec.split(":")
    texts = load(path)[slice(*[int(x) if x else None for x in cut])]
    table(f"{title}, whole line", [t for t, _ in texts], [g for _, g in texts], by_kanji)
    parts = [(t[a:b], g[a:b]) for t, g in texts for a, b in chromium_runs(t)]
    table(f"{title}, Chromium", [t for t, _ in parts], [g for _, g in parts], by_kanji)
