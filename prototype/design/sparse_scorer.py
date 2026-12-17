"""Experiment: the linear scorer of scorer.py, trained so that it stays small.

Every (kanji, context) holds a score per reading of that kanji; the reading with the largest sum wins. Trained by
gradient descent on the log loss, and after every step every score is pulled towards zero by a fixed amount (an L1
penalty, as a soft threshold), so that contexts which do not earn their place end at exactly zero. Then the scores are
rounded to -7..7 per kanji. One run per strength of the pull: a curve of size against errors, next to the rule table.

usage: sparse_scorer.py test.jsonl train_with_words.jsonl dictionary_words.jsonl pull [pull ...]
"""

import sys
import time
from collections import Counter, defaultdict

import torch

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/feasibility/distill")
import segmenter as sg
import word_track as wt
from distill import load

test_path, sent_path, dict_path, *pulls = sys.argv[1:]
torch.manual_seed(0)
wdata = wt.load(sent_path, 130000) + wt.load(dict_path)
words = Counter(t[a:b] for t, _, st in wdata if st for a, b in zip(sorted(st), sorted(st)[1:] + [len(t)]))
cost, unknown = sg.costs(words)
ORDER = [("raw", *t) for t in wt.TEMPLATES[:3]] + [("cut", *t) for t in wt.SEG] + [("raw", *t) for t in wt.TEMPLATES[3:]]
train = [(t, lab) for t, lab, _ in wdata]
test = load(test_path, 20000, 130000)


def items(data):
    for text, labels in data:
        cut = sg.segment(text, cost, unknown)
        for i, lab in enumerate(labels):
            if lab is not None:
                yield text[i], lab, list(wt.keys(text, i, cut, ORDER))


tr = list(items(train))
count = Counter(lab for c, lab, _ in tr for lab in [(c, lab)])
readings = defaultdict(list)  # kanji -> readings, the commonest first: all scores zero means the commonest
for (c, lab), _ in count.most_common():
    if len(readings[c]) < 16:  # the rarer readings of a kanji are given up: they count as wrong
        readings[c].append(lab)
seen = Counter((c, k) for c, _, ks in tr for k in ks)
fid = {f: n + 1 for n, f in enumerate(f for f, n in seen.items() if n >= 2)}  # 0 = no feature
R = max(map(len, readings.values()))
kid = {c: n for n, c in enumerate(readings)}
room = torch.full((len(kid), R), -1e9)
for c, rs in readings.items():
    room[kid[c], : len(rs)] = 0


def tensors(data):
    data = [(c, lab, ks) for c, lab, ks in data if c in kid]
    x = torch.zeros(len(data), len(ORDER), dtype=torch.long)
    y = torch.full((len(data),), -1)
    k = torch.zeros(len(data), dtype=torch.long)
    for n, (c, lab, ks) in enumerate(data):
        ids = [fid[c, key] for key in ks if (c, key) in fid]
        x[n, : len(ids)] = torch.tensor(ids, dtype=torch.long)
        k[n] = kid[c]
        if lab in readings[c]:
            y[n] = readings[c].index(lab)
    return x, y, k


xtr, ytr, ktr = tensors(tr)
te = list(items(test))
xte, yte, kte = tensors(te)
lost = len(te) - len(xte)  # kanji the training never showed
owner = torch.zeros(len(fid) + 1, dtype=torch.long)
for (c, _), n in fid.items():
    owner[n] = kid[c]
print(f"{len(tr)} kanji to learn from, {len(te)} to test on; {len(fid)} contexts seen twice or more, up to {R} readings a kanji", flush=True)


def wrong(w):
    with torch.no_grad():
        return int(((w[xte].sum(1) + room[kte]).argmax(1) != yte).sum()) + lost


def rounded(w, q=7):
    top = torch.zeros(len(kid)).scatter_reduce(0, owner, w.abs().amax(1), "amax").clamp(min=1e-9)
    return torch.round(q * w / top[owner, None])


for pull in map(float, pulls):
    t0 = time.time()
    w = torch.zeros(len(fid) + 1, R, requires_grad=True)
    opt = torch.optim.Adam([w], 0.05)
    for epoch in range(8):
        for at in torch.randperm(len(xtr)).split(4096):
            opt.zero_grad()
            torch.nn.functional.cross_entropy(w[xtr[at]].sum(1) + room[ktr[at]], ytr[at], ignore_index=-1).backward()
            opt.step()
            with torch.no_grad():
                w.copy_(torch.sign(w) * (w.abs() - 0.05 * pull).clamp(min=0))
                w[0] = 0
    w = w.detach()
    r = rounded(w)
    print(f"pull {pull:g} ({time.time() - t0:.0f}s): {int((w != 0).any(1).sum())} contexts, {wrong(w)} wrong; rounded to -7..7: {int((r != 0).any(1).sum())} contexts "
          f"({int((r != 0).sum())} scores), {wrong(r)} wrong ({wrong(r) / len(te):.2%})", flush=True)  # fmt: skip
