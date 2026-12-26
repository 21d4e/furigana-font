"""answers.py with the sets of the network that reads alone.  usage: as gsub/corrections/answers.py"""
import os, sys, runpy
sys.path[:0] = ["gsub/corrections"]
import answers as a
a.WEIGHTS = {"cc": 1, "wiki": 1, "novels": 1, "tatoeba": 1, "words": 5, "names": 1, "real": 0.5, "han": 5, "newcc": 1, "newwiki": 1}
a.RUNNING = ("newcc", "newwiki")
a.PRIOR, a.PER_KANJI = float(os.environ.get("PRIOR", 3)), 0
a.DOUBT = float(os.environ.get("DOUBT", 1))
import numpy as np, pickle
what, path, *rest = sys.argv[1:]
d = pickle.load(open(path, "rb"))
if what == "count": a.count(d, rest[0], rest[1:])
else:
    with np.load(rest[0]) as c: d["table"] = a.choose(d, {k: c[k] for k in c.files})
    d["table"] = {k: a.tidy(v, d["groups"]) for k, v in d["table"].items()}
    a.quiet(d, [x.split("=")[1] for x in rest[2:] if x.startswith("running=")])
    a.export(d, rest[1])
    a.score(d, [x for x in rest[2:] if not x.startswith("running=")])
