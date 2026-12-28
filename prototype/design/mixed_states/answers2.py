"""The mixed font's table with the states of the counting network and the Transformer (gsub/ml/to_table.py) in place of the FastGRNN's.
As gsub/rule-ml/answers.py: the answers come from counting, and the networks' own answer weighs as much as PRIOR places.

states.pkl may also be of residual_table.py: then the networks' answers depend on the reading of the rules.
usage: answers2.py states.pkl counts.npz out.json running=places.npz:name ... test-name=places.npz:name ...      GSUB: the folder gsub
PRIOR, PER_KANJI, DOUBT, HIDE_DOUBT: as there. MEND, FILL: how sure the networks must be for their answer to count where the rules show a reading / none.
CARE: pairs of states never met get the networks' answer too, if they are surer than OVER (over a reading of the rules) or GIVE (where the rules
show none), and if that is expected to matter in CARE places or more (0: never). Expected: how often the pair is, times how often the rules
show this where the kanji has the reading the networks give.
MORE=more.npz:weight adds the places count_more.py counted; WEIGH=name=weight,...: other weights than those of answers.py beside them."""

import os
import pickle
import sys

G = os.environ.get("GSUB", "gsub")
sys.path[:0] = [G + "/rule-ml", G + "/common"]
import answers as A
import numpy as np

e = lambda k, v: float(os.environ.get(k, v))  # noqa: E731
A.DOUBT, A.HIDE_DOUBT = e("DOUBT", 1), e("HIDE_DOUBT", 3)
A.PRIOR, A.PER_KANJI, MEND, FILL = e("PRIOR", 3), e("PER_KANJI", 10), e("MEND", 0.6), e("FILL", 0.85)
CARE, OVER, GIVE = e("CARE", 0), e("OVER", 0.92), e("GIVE", 0.75)


class Says(dict):
    """what the networks answer, asked as answers.py's choose asks its table: (kanji) -> {(slot of the rules, left, right): slot}"""

    def __init__(self, d):
        rows, sure, often = d["said"]
        self.told = rows[:, 1] if "told" in d else np.zeros(len(rows), int)  # the reading of the rules an answer is for
        rows = np.delete(rows, 1, 1) if "told" in d else rows
        self.top = d["cand"].shape[1]
        kana = np.array([str(x) for x in d["kana"]] + ["~"], object)
        one = np.array([x != "~" and "/" not in x for x in kana])  # readings of one kanji
        ok = one[d["cand"][rows[:, 0], rows[:, 3]]]
        self.rows, self.sure, self.often, self.told, self.apart = rows[ok], sure[ok], often[ok], self.told[ok].astype(np.int64), "told" in d
        self.key = (self.rows[:, 0].astype(np.int64) << 19) | (self.told << 14) | (self.rows[:, 1].astype(np.int64) << 7) | self.rows[:, 2]
        o = np.argsort(self.key)
        self.key, self.rows, self.sure, self.often, self.told = self.key[o], self.rows[o], self.sure[o], self.often[o], self.told[o]

    def ask(self, k, r, a, b):
        key = (k << 19) | ((r if self.apart else r * 0) << 14) | (a << 7) | b
        at = np.searchsorted(self.key, key).clip(max=len(self.key) - 1)
        hit = (self.key[at] == key) & (self.sure[at] > np.where(r == self.top, FILL, MEND))
        return np.where(hit, self.rows[at, 3], r)


def unmet(d, c, says, cells):
    """-> kanji: [(slot of the rules, left, right, slot)]"""
    keys = np.concatenate([c[s + ".key"] for s in A.WEIGHTS])
    n = np.concatenate([c[s + ".n"] * min(w, 1) for s, w in A.WEIGHTS.items()])
    # how often the rules show r where kanji k reads j: from the cells, their states left out
    krj = (keys >> 24) << 10 | (keys >> 19 & 31) << 5 | keys & 31
    krj, inv = np.unique(krj, return_inverse=True)
    m = np.bincount(inv, n)
    k, r, j = krj >> 10, krj >> 5 & 31, krj & 31
    kj, inv = np.unique(k << 5 | j, return_inverse=True)
    share = m / np.bincount(inv, m)[inv]
    out, total, top = {}, 0, says.top
    mine = says.rows[:, 0].astype(np.int64) << 5 | says.rows[:, 3]
    for r0 in range(top + 1):  # one reading of the rules at a time
        w = (r == r0) & (j != r0)
        if not w.any():
            continue
        o = np.argsort(k[w] << 5 | j[w])
        have, part = (k[w] << 5 | j[w])[o], share[w][o]
        at = np.searchsorted(have, mine).clip(max=len(have) - 1)
        ok = (have[at] == mine) & (says.sure > (GIVE if r0 == top else OVER)) & (says.often * part[at] >= CARE)
        if says.apart:
            ok &= says.told == r0
        rows = says.rows[ok]
        cell = ((rows[:, 0].astype(np.int64) << 5 | r0) << 7 | rows[:, 1]) << 7 | rows[:, 2]
        rows = rows[~np.isin(cell, cells)]
        total += len(rows)
        for x, u, v, y in rows.tolist():
            out.setdefault(x, []).append((r0, u, v, y))
    print(f"{total:,} answers for pairs never met, {len(out)} kanji", flush=True)
    return out


def main(path, counts, out, *rest):
    d = pickle.load(open(path, "rb"))
    says = Says(d)
    with np.load(counts) as c:
        c = {k: c[k] for k in c.files}
    if os.environ.get("MORE"):
        path, w = os.environ["MORE"].rsplit(":", 1)
        with np.load(path) as m:
            c |= {k: m[k] for k in m.files}
        A.WEIGHTS |= {k: float(v) for k, v in (x.split("=") for x in os.environ.get("WEIGH", "").split(",") if x)}
        A.WEIGHTS |= {k[:-4]: float(w) for k in c if k.startswith("more") and k.endswith(".key")}
    cells = np.unique(np.concatenate([c[s + ".key"] for s in A.WEIGHTS]) >> 5)
    k, r, a, b = cells >> 19, (cells >> 14) & 31, (cells >> 7) & 127, cells & 127
    net = says.ask(k, r, a, b)
    table = {}
    for x, y, u, v, j in zip(*(z[net != r].tolist() for z in (k, r, a, b, net))):
        table.setdefault(x, []).append((y, u, v, j))
    d["table"] = {x: (v[0], v[1], table.get(x, []), *v[3:]) for x, v in d["table"].items()}
    print(f"{len(cells):,} cells met; the networks change {np.mean(net != r):.1%} of them", flush=True)
    full = d["table"]
    d["table"] = A.choose(d, c)
    if CARE:
        extra = unmet(d, c, says, cells)
        for x, more in extra.items():
            v = d["table"].get(x) or (full[x][0], full[x][1], [], *full[x][3:])
            d["table"][x] = (v[0], v[1], v[2] + more, *v[3:])
    del d["said"]
    d["table"] = {k: A.tidy(v, d["groups"]) for k, v in d["table"].items()}
    A.quiet(d, [x.split("=")[1] for x in rest if x.startswith("running=")])
    A.export(d, out)
    A.score(d, [x for x in rest if not x.startswith("running=")])


if __name__ == "__main__":
    main(*sys.argv[1:])
