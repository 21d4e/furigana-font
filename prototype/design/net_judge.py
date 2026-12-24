"""What if a network in the font checked the rules, not only filled the gaps?  Its three possible jobs, on text neither was taught.

usage: net_judge.py font.ttf data.npz name=texts.jsonl:start:end ... -- net.pt ...
veto     where the font shows a reading and the network is surer than t of another: no ruby there
correct  the same places: the network's reading in place of the font's
fill     where the font shows nothing and the network is surer than t: its reading
Counted per kanji against the teacher, on whole lines and on the runs Chromium hands over."""

import os
import sys

import numpy as np
import torch

sys.path[:0] = [__file__.rsplit("/", 1)[0], __file__.rsplit("/", 2)[0] + "/feasibility/distill"]
from chromium_view import chromium_runs
from distill import is_han, load
from other_text import reader

cutat = sys.argv.index("--")
font, data, *sets = sys.argv[1:cutat]
paths, sys.argv = sys.argv[cutat + 1 :], sys.argv[:1]
from lutnet import Float, Lut, W, answers  # noqa: E402
from zoo_nets import Net  # noqa: E402

torch.set_num_threads(2)
z = np.load(data)
cand, says = torch.from_numpy(z["cand"]).long(), [str(x)[1:] for x in z["kana"]]
chars = {str(c): i + 2 for i, c in enumerate(z["chars"])}
shape = reader(font)[0]


def network(p):
    d = torch.load(p)
    if "net" in d:
        net = {"float": Float, "lut": Lut}[d["kind"]](len(cand), len(says), d.get("classes"), d.get("states"))
        net.load_state_dict(d["net"])
    else:
        net = Net(p.rsplit("-", 1)[1][:-3], len(cand), len(says))
        net.load_state_dict(d)
    return net


nets = [(p.rsplit("/", 1)[-1][:-3], network(p)) for p in paths]
for s in sets:
    title, spec = s.split("=")
    path, *cut = spec.split(":")
    texts = load(path)[slice(*[int(x) if x else None for x in cut])]
    for view, parts in (("whole line", texts), ("Chromium", [(t[a:b], g[a:b]) for t, g in texts for a, b in chromium_runs(t)])):
        at = [(t, i, g[i]) for t, g in parts for i, c in enumerate(t) if g[i] not in (None, "?") and c in chars and is_han(c) and cand[chars[c], 0] >= 0]
        memo = {t: shape(t) for t, _ in parts}
        has = np.array([memo[t][i] or "?" for t, i, _ in at])
        gold = np.array([g for *_, g in at])
        win = np.array([[chars.get(t[j], 1) if 0 <= j < len(t) else 0 for j in range(i - W, i + W + 1)] for t, i, _ in at])
        shown, ok = has != "?", has == gold
        print(f"{title}, {view}: {len(at)} kanji; the font {ok.mean():.2%} right, {(shown & ~ok).mean():.2%} wrong ({(shown & ~ok).sum()}), {(~shown).mean():.2%} bare")
        for name, net in nets:
            got, sure = answers(net, win, cand)
            said = np.array([says[g] for g in got])
            good = said == gold
            print(f"  {name}: alone, always speaking, {good.mean():.2%} right; of the font's wrong ones it reads {(good & shown & ~ok).sum()} right")
            for t in map(float, os.environ.get("SURE", "0.5,0.8,0.95").split(",")):
                v = shown & (said != has) & (sure > t)
                f = ~shown & (sure > t)
                print(f"    > {t:<4}  veto: {(v & ~ok).sum():4} wrong and {(v & ok).sum():4} right ones hidden | correct: {(v & good).sum():4} mended, {(v & ok).sum():4} spoilt"
                      f" | fill: {(f & good).sum():4} right, {(f & ~good).sum():4} wrong", flush=True)
