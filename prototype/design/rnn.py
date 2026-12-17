"""Experiment: can a small recurrent network read kanji better than the rule table, above all in words it never saw?

The network reads characters in both directions (one GRU each way) and picks, for every kanji, one of the readings that
kanji had in training. It runs here with real-valued states: this is the ceiling for a network of that size, before its
states are rounded to something a font can carry. Same split as unseen.py: every 10th dictionary word held out.

usage: rnn.py test.jsonl sentences_with_words.jsonl dictionary_words.jsonl hidden [epochs]
"""

import random
import sys
import time
import zlib

import torch
from torch import nn

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/feasibility/distill")
import word_track as wt

test_path, sent_path, dict_path, hidden = sys.argv[1:5]
hidden, epochs = int(hidden), int(sys.argv[5]) if len(sys.argv) > 5 else 6
torch.manual_seed(0)
random.seed(0)
sents = wt.load(sent_path, 130000)
seen = {t[a:b] for t, _, st in sents if st for a, b in zip(sorted(st), sorted(st)[1:] + [len(t)])}
entries = wt.load(dict_path)
held = [e for e in entries if zlib.crc32(e[0].encode()) % 10 == 0 and e[0] not in seen]
held_set = {e[0] for e in held}
train = [(t, lab) for t, lab, _ in sents + [e for e in entries if e[0] not in held_set]]
import os  # noqa: E402

train = train[:: int(os.environ.get("EVERY", 1))]  # learn from every n-th text only: for the curve of errors against the amount of text
test = [(t, lab) for t, lab, _ in wt.load(test_path, 20000, 130000)]
unseen = [(t, lab) for t, lab, _ in held]

chars = {c: n + 2 for n, c in enumerate(sorted({c for t, _ in train for c in t}))}  # 0 = padding, 1 = unknown
readings, of = {}, {}  # reading -> id; kanji -> ids of its readings
for t, lab in train:
    for c, r in zip(t, lab):
        if r is not None:
            of.setdefault(c, set()).add(readings.setdefault(r, len(readings)))
mask = torch.full((len(chars) + 2, len(readings)), -1e9)
for c, ids in of.items():
    mask[chars[c], list(ids)] = 0


class Net(nn.Module):
    def __init__(self):
        super().__init__()
        self.emb = nn.Embedding(len(chars) + 2, 64, padding_idx=0)
        self.gru = nn.GRU(64, hidden, batch_first=True, bidirectional=True)
        self.out = nn.Linear(2 * hidden + 64, len(readings))

    def forward(self, x):
        e = self.emb(x)
        h, _ = self.gru(e)
        return self.out(torch.cat([h, e], -1)) + mask[x]


def batches(data, size=256, shuffle=False):
    order = sorted(range(len(data)), key=lambda i: len(data[i][0]))
    groups = [order[i : i + size] for i in range(0, len(order), size)]
    if shuffle:
        random.shuffle(groups)
    for g in groups:
        n = max(len(data[i][0]) for i in g)
        x, y = torch.zeros(len(g), n, dtype=torch.long), torch.full((len(g), n), -100)
        for row, i in enumerate(g):
            t, lab = data[i]
            for k, (c, r) in enumerate(zip(t, lab)):
                x[row, k] = chars.get(c, 1)
                if r is not None:
                    y[row, k] = readings.get(r, -1) if c in of else -1  # -1: nothing the network can say is right
        yield x, y


def score(net, data):
    wrong = n = 0
    with torch.no_grad():
        for x, y in batches(data, 1024):
            got = net(x).argmax(-1)
            at = y != -100
            n += int(at.sum())
            wrong += int((got[at] != y[at]).sum())
    return f"{wrong} of {n} kanji wrong ({wrong / n:.2%})"


net = Net()
print(f"hidden {hidden} each way: {sum(p.numel() for p in net.parameters())} numbers ({sum(p.numel() for p in net.gru.parameters())} in the recurrent part), {len(train)} texts, {len(readings)} readings")
opt = torch.optim.Adam(net.parameters(), 2e-3)
for epoch in range(epochs):
    t0, total = time.time(), 0.0
    net.train()
    for x, y in batches(train, shuffle=True):
        opt.zero_grad()
        loss = nn.functional.cross_entropy(net(x).flatten(0, 1), y.flatten().clamp(min=-100).where(y.flatten() != -1, torch.tensor(-100)), ignore_index=-100)
        loss.backward()
        opt.step()
        total += float(loss)
    net.eval()
    print(f"epoch {epoch + 1} ({time.time() - t0:.0f}s): held-out words {score(net, unseen)}; test sentences {score(net, test)}", flush=True)
