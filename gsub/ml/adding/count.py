"""How every kanji is read for each pair of contexts: ../../rule-ml/answers.py count, with room for as many contexts as number_contexts.py makes.

usage: count.py contexts.pkl counts.npz name=places ...    (the kanji without rules, as with ALONE=1)
"""

import os
import pickle
import sys

os.environ["ALONE"] = "1"
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)) + p for p in ("/../../rule-ml", "/../../common")]
import answers as A
import numpy as np

A.BASE = np.array([1 << 13, 1 << 5, 1 << 18, 1 << 18, 1 << 5], np.int64)
A.count(pickle.load(open(sys.argv[1], "rb")), sys.argv[2], sys.argv[3:])
