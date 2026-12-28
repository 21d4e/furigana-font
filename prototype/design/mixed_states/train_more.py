"""gsub/ml/train.py with the added sentences of more.sh: as many places an epoch and as many epochs as before, but about half of the places in
sentences come from the added ones.  usage: train_more.py folder count|transformer out.pt [epochs]      GSUB: the folder gsub
folder: that of gsub/ml/make_table.sh, with more0.npz ... more3.npz (places.py over the added sentences, named more0 ... more3)"""

import os
import sys

G = os.environ.get("GSUB", "gsub")
sys.path[:0] = [G + "/ml", G + "/rule-ml", G + "/common"]
import train

train.SETS = {"texts": {"tatoeba": 300000, "wiki": 250000, "cc": 250000, "novels": 400000, "newcc": 150000, "newwiki": 100000},
              **{f"more{i}": {f"more{i}": 337500} for i in range(4)},
              "words": train.SETS["words"]}  # fmt: skip

if __name__ == "__main__":
    train.main(*sys.argv[1:])
