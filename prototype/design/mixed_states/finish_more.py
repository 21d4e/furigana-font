"""gsub/ml/finish.py with the places count_more.py counted (NO_RULES=1).  usage: finish_more.py table.pkl counts.npz more.npz:weight out.json running=... name=...
GSUB: the folder gsub. PRIOR, SHOW, LONE, CARE: as there. WEIGH=name=weight,...: other weights than there. CARE keeps the number of answers; the more is counted, the higher it can be."""

import os
import pickle
import sys

G = os.environ.get("GSUB", "gsub")
sys.path[:0] = [G + "/ml", G + "/rule-ml", G + "/common"]
import finish as F
import numpy as np

path, counts, more, out, *rest = sys.argv[1:]
d = pickle.load(open(path, "rb"))
c = dict(np.load(counts))
if more != "-":
    p, w = more.rsplit(":", 1)
    m = dict(np.load(p))
    c |= m
    F.WEIGHTS |= {k[:-4]: float(w) for k in m if k.endswith(".key")}
F.WEIGHTS |= {k: float(v) for k, v in (x.split("=") for x in os.environ.get("WEIGH", "").split(",") if x)}
rows = F.rows_of(d, *F.decide(d, c))
del d["said"]
d["table"] = {k: F.tidy((v[0], v[1], rows[k]), d["groups"]) for k, v in d["table"].items() if k in rows}
F.A.quiet(d, [x.split("=")[1] for x in rest if x.startswith("running=")])
print(f"{sum(len(v[2]) for v in d['table'].values()):,} rules, {sum(x[2] < 0 for v in d['table'].values() for x in v[2]):,} of them defaults")
F.A.export(d, out)
F.score(d, [x for x in rest if not x.startswith("running=")])
