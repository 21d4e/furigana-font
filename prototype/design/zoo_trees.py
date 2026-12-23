"""Decision trees in place of the rule table: one tree (or many, added up) for each kanji.

usage: zoo_trees.py data.npz float.pt kind[:number] ...      data.npz: zoo_data.py; float.pt: lutnet.py float, whose picture of the characters
puts like characters side by side, so that "a neighbour from here to there" is a set of like characters (one glyph class in a font)
tree:m      one tree, leaves of m places or more           forest:n   n trees that vote           boost:n   n rounds of gradient boosting
"""

import multiprocessing as mp
import sys
import time
import warnings

import numpy as np

from zoo_nets import W, places, score

warnings.filterwarnings("ignore")
path, picture, *kinds = sys.argv[1:]
z = dict(np.load(path))


def order_of_characters():
    import torch
    from scipy.cluster.hierarchy import leaves_list, linkage

    e = torch.load(picture)["net"]["emb.weight"].numpy()[2:]
    e = e / np.linalg.norm(e, axis=1, keepdims=True)
    rank = np.zeros(len(e) + 2, np.float32)
    rank[0], rank[1] = -200, -100  # nothing there; a character not met
    rank[2 + leaves_list(linkage(e, "ward"))] = np.arange(len(e))
    return rank


rank = order_of_characters()
win, y, n = places(z)
by = np.argsort(win[:, W], kind="stable")
win, y, n = win[by], y[by], n[by]
SIDES = [i for i in range(2 * W + 1) if i != W]
tests = [k[:-4] for k in z if k.endswith(".win") and k != "train.win"]
asked = np.unique(np.concatenate([z[f"{t}.win"] for t in tests]).astype(np.int32), axis=0)
asked = asked[np.argsort(asked[:, W], kind="stable")]
kanji = np.unique(asked[:, W])
spans = [(k, *np.searchsorted(win[:, W], (k, k + 1)), *np.searchsorted(asked[:, W], (k, k + 1))) for k in kanji]


def one(job):
    (k, a, b, c, d), kind = job
    name, m = kind.split(":")
    m = int(m)
    if a == b:
        return c, d, np.full(d - c, -1), np.zeros(d - c), 0
    X, Y, w, Q = rank[win[a:b]][:, SIDES], y[a:b], np.sqrt(n[a:b]), rank[asked[c:d]][:, SIDES]
    if len(set(Y)) == 1:
        return c, d, np.full(d - c, Y[0]), np.full(d - c, (b - a) / (b - a + 1)), 1
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.tree import DecisionTreeClassifier

    classes, target = np.unique(Y, return_inverse=True)
    prior = np.bincount(target, w) / w.sum()
    if name == "boost" and len(Y) >= 40:
        import lightgbm as lgb

        two = len(classes) == 2
        f = lgb.train({"objective": "binary" if two else "multiclass", **({} if two else {"num_class": len(classes)}), "num_leaves": 31, "learning_rate": 0.1, "lambda_l2": 1.0,
                       "min_data_in_leaf": 2, "min_sum_hessian_in_leaf": 0.1, "max_bin": 8191, "min_data_in_bin": 1, "feature_pre_filter": False, "verbose": -1, "num_threads": 1}, lgb.Dataset(X, target, weight=w), m)  # fmt: skip
        p = f.predict(Q)
        p = np.stack([1 - p, p], 1) if two else p
        size = sum(t["num_leaves"] for t in f.dump_model()["tree_info"])
    elif name in ("forest", "boost"):
        f = RandomForestClassifier(m if name == "forest" else 30, max_features=0.5, random_state=0, n_jobs=1).fit(X, target, w)
        p, size = f.predict_proba(Q), sum(t.get_n_leaves() for t in f.estimators_)
    else:
        f = DecisionTreeClassifier(min_samples_leaf=m, random_state=0).fit(X, target, w)
        # a leaf of few places is not sure: what the kanji reads in general counts as two more
        size, leaf = f.get_n_leaves(), f.apply(Q)
        mass = np.zeros((f.tree_.node_count, len(classes)))
        np.add.at(mass, (f.apply(X), target), w)
        p = mass[leaf] + 2 * prior
        p /= p.sum(1, keepdims=True)
    return c, d, classes[p.argmax(1)], p.max(1), size


if __name__ == "__main__":
    for kind in kinds:
        t0 = time.time()
        got, sure, size = np.full(len(asked), -1), np.zeros(len(asked)), 0
        with mp.get_context("fork").Pool(int(__import__("os").environ.get("PROCS", 4))) as pool:
            for c, d, g, s, m in pool.imap_unordered(one, [(s, kind) for s in sorted(spans, key=lambda s: s[1] - s[2])], chunksize=4):
                got[c:d], sure[c:d] = g, s
                size += m
        key = lambda w: [x.tobytes() for x in np.ascontiguousarray(w.astype(np.int32))]  # noqa: E731
        where = {b: i for i, b in enumerate(key(asked))}

        def said(w):
            at = np.fromiter((where[b] for b in key(w)), int, len(w))
            return got[at], sure[at]

        print(f"{kind}: {size} leaves, {time.time() - t0:.0f}s")
        score(kind, said, z)
