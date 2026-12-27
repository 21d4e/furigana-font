"""Names and words the networks were not taught, whole, given to the networks themselves (no font).
usage: S=scratch unseen.py net.pt ...     net.pt: of shapes.py, or of gsub/rnn/network.py. At each threshold: right / wrong, % of names or words;
the rest has a kanji without ruby. Names: JMnedict's test part. Words: every eighth of SudachiDict's, kanji only; common words apart."""

import json
import os
import sys

os.environ["ALONE"] = "1"
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), "gsub/rnn", "gsub/common"]
import network
import numpy as np
import shapes as M
import torch
from kana import canon
from rules import is_han

torch.set_num_threads(1)


class Old(torch.nn.Module):
    """the network of gsub/rnn, rounded as in its tables"""

    def __init__(self, path):
        super().__init__()
        self.net, _ = network.load_net(M.N + "numbering.npz", path)
        self.net.eval()

    def forward(self, w):
        n, k = self.net, w[:, 4]
        a, b = (n.side(i, k, x).round().clamp(min=1 - M.LEVELS) for i, x in enumerate((w[:, 3 - torch.arange(4)], w[:, 5:])))
        return ((a + b) * M.STEP).masked_fill(n.cand[k] < 0, -1e9)


def load(path):
    d = torch.load(path, weights_only=True)
    if "o" not in d:
        return Old(path)
    net = M.Net(torch.from_numpy(np.load(M.N + "numbering.npz")["cand"]).long(), d["o"])
    net.load_state_dict(d["net"])
    return net.eval()


z = np.load(M.N + "numbering.npz")
chars, kana, cand = {str(c): i + 2 for i, c in enumerate(z["chars"])}, [str(x)[1:] for x in z["kana"]], z["cand"]
names = [(t, g) for t, g, *_ in json.load(open("build/jmnedict-test.json"))[13000:26368]]
words = [d for d in map(json.loads, open("build/check/words.jsonl", encoding="utf-8")) if all(map(is_han, d["t"]))]
SETS = {"names": names, "common words": [(d["t"], d["gold"]) for d in words if d["same"] and d["kind"] == "common"], "other words": [(d["t"], d["gold"]) for d in words if d["same"] and d["kind"] != "common"][:40000]}


def places(items):
    wins, of = [], []
    for n, (t, _) in enumerate(items):
        x = [chars.get(c, 1) for c in t]
        for i, c in enumerate(t):
            if is_han(c):
                wins.append([x[j] if 0 <= j < len(x) else 0 for j in range(i - 4, i + 5)])
                of.append(n)
    return np.array(wins), np.array(of)


READY = {k: (v, *places(v)) for k, v in SETS.items()}
if __name__ == "__main__":
    print("thresholds", *M.CUTS)
    for path in sys.argv[1:]:
        net = load(path)
        print(path.split("scratchpad/")[-1])
        for title, (items, win, of) in READY.items():
            s, g = M.answers(net, torch.from_numpy(win))
            s = np.where(cand[win[:, 4], 0] < 0, 0, s)
            least, said = np.ones(len(items)), [""] * len(items)
            np.minimum.at(least, of, s)
            for n, k, j in zip(of.tolist(), win[:, 4].tolist(), g.tolist()):
                r = kana[cand[k][j]] if cand[k][j] >= 0 else "?"
                said[n] += "" if r == "~" else r.split("/")[0]
            ok = np.array([canon(a) in {canon(x) for x in b} for a, (_, b) in zip(said, items)])
            print(f"  {title} ({len(items)}):", " ".join(f"{np.mean((least > c) & ok):.1%}/{np.mean((least > c) & ~ok):.1%}" for c in M.CUTS), flush=True)
