"""answers.py count with room for as many contexts as contexts_all.py makes.  usage: count_all.py gsub-folder contexts.pkl counts.npz name=places ..."""

import os
import pickle
import sys

sys.path[:0] = [sys.argv[1] + "/rule-ml", sys.argv[1] + "/common"]
import answers as A
import numpy as np

os.environ["ALONE"] = "1"
A.BASE = np.array([1 << 13, 1 << 5, 1 << 18, 1 << 18, 1 << 5], np.int64)
A.count(pickle.load(open(sys.argv[2], "rb")), sys.argv[3], sys.argv[4:])
