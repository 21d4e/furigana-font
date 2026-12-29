"""gsub/ml/adding/exceptions.py with weights for more sets of counts.
usage: exceptions.py gsub-folder set=weight,... contexts.pkl counts.npz,... whole.npz|readings.pkl out.pkl [gain]
readings.pkl: a finished table, of which only the exceptions are written anew"""

import os
import pickle
import runpy
import sys
import tempfile

import numpy as np

gsub, extra, ctx, counts, rounded, *rest = sys.argv[1:]
sys.path[:0] = [gsub + p for p in ("/ml/common", "/rule-ml", "/common")]
import finish

finish.WEIGHTS |= {k: float(v) for k, v in (x.split("=") for x in extra.split(","))} if extra != "-" else {}
with tempfile.TemporaryDirectory(dir=os.path.dirname(rest[0])) as tmp:
    if rounded.endswith(".pkl"):
        f = pickle.load(open(rounded, "rb"))
        rounded = tmp + "/whole.npz"
        np.savez(rounded, **{k: v for k, v in f.items() if k not in ("contexts", "but", "say", "start")})
    sys.argv = ["exceptions.py", ctx, counts, rounded, *rest]
    runpy.run_path(gsub + "/ml/adding/exceptions.py", run_name="__main__")
