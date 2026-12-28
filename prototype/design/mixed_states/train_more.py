"""gsub/ml/train.py with the added sentences of more.sh: as many places an epoch and as many epochs as before, but about half of the places in
sentences come from the added ones.  usage: train_more.py folder count|transformer out.pt [epochs]      GSUB: the folder gsub
FROM=net.pt: goes on from that network, at GENTLY (0.3) times the usual rates.
folder: that of gsub/ml/make_table.sh, with more0.npz ... more3.npz (places.py over the added sentences, named more0 ... more3)"""

import os
import sys

G = os.environ.get("GSUB", "gsub")
sys.path[:0] = [G + "/ml", G + "/rule-ml", G + "/common"]
import train

train.SETS = {"texts": {"tatoeba": 300000, "wiki": 250000, "cc": 250000, "novels": 400000, "newcc": 150000, "newwiki": 100000},
              **{f"more{i}": {f"more{i}": 337500} for i in range(4)},
              "words": train.SETS["words"]}  # fmt: skip

if old := os.environ.get("FROM"):
    import torch

    gently = float(os.environ.get("GENTLY", 0.3))
    for kind, new in list(train.KINDS.items()):

        class Going(new):
            RATE, SIDE_RATE = new.RATE * gently, new.SIDE_RATE and new.SIDE_RATE * gently

            def __init__(self, cand):
                super().__init__(cand)
                self.load_state_dict(torch.load(old, weights_only=True)["net"])

        train.KINDS[kind] = Going

if __name__ == "__main__":
    train.main(*sys.argv[1:])
