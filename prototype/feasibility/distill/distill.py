"""Feasibility 3: distill a teacher's per-kanji readings into short-context rules a font can hold.

Two students:
  han  - context is only the kanji touching the target (what GSUB sees when the caller splits kanji and kana runs)
  any  - context is any neighbouring character (what GSUB sees when the whole line is one run)
A rule is (left context, kanji, right context) -> reading. "*" in a context means "any kanji".
At shaping time the highest-priority matching rule wins; priority is the order rules were learned in, last first.

usage: distill.py train.jsonl test.jsonl [more_test.jsonl ...] [--train N] [--test N] [--save rules.json --tier han --min-gain 2]
"""

import argparse
import json
from collections import Counter, defaultdict

ANY = "*"
# (left length, right length); "s" = specific characters, "c" = any-kanji class. Later = higher priority.
TEMPLATES = [("c", 1, 0), ("c", 0, 1), ("c", 1, 1), ("s", 1, 0), ("s", 0, 1), ("s", 1, 1),
             ("s", 2, 0), ("s", 0, 2), ("s", 2, 1), ("s", 1, 2), ("s", 3, 0), ("s", 0, 3), ("s", 2, 2)]  # fmt: skip


def is_han(c):
    return "一" <= c <= "鿿" or "㐀" <= c <= "䶿" or c == "々"


def load(path, limit=None, skip=0):
    """Yield (text, labels): labels[i] is the reading over text[i] for kanji, None for other characters."""
    out = []
    for n, line in enumerate(open(path, encoding="utf-8")):
        if n < skip:
            continue
        if limit is not None and len(out) >= limit:
            break
        text, labels = [], []
        for base, reading, *_ in json.loads(line)["s"]:
            for k, ch in enumerate(base):
                text.append(ch)
                if not is_han(ch):
                    labels.append(None)
                elif len(base) == 1:
                    labels.append(reading)
                else:  # the teacher could not split this group: reading sits on its first character
                    labels.append(f"{reading}/{len(base)}" if k == 0 else "~")
        out.append(("".join(text), labels))
    return out


def keys(text, i, tier):
    """All (template index, context key) for position i."""
    n = len(text)

    def ctx(lo, hi):  # characters lo..hi-1, or None when the student may not look there
        if lo < 0 or hi > n:
            return None
        s = text[lo:hi]
        if tier == "han" and not all(is_han(c) for c in s):
            return None
        return s

    for t, (kind, l, r) in enumerate(TEMPLATES):
        left, right = ctx(i - l, i), ctx(i + 1, i + 1 + r)
        if left is None or right is None:
            continue
        if kind == "c":
            if all(is_han(c) for c in left + right):
                yield t, (ANY * l, ANY * r)
        else:
            yield t, (left, right)


def learn(data, tier, min_gain, guard=None):
    """guard = (support, purity): also keep a one-neighbour rule that gains nothing in training when it is that sure and the
    kanji has another reading, so that it outranks the any-kanji rules in text the training did not have (design/word_track.py)"""
    occ = defaultdict(list)  # kanji -> [(label, {template: key})]
    for text, labels in data:
        for i, lab in enumerate(labels):
            if lab is not None:
                occ[text[i]].append((lab, dict(keys(text, i, tier))))
    rules = {}  # kanji -> [(template, left, right, reading)] in learning order (low priority first)
    for kanji, items in occ.items():
        # default = the usual reading when no kanji touches the target; the any-kanji rules then cover compounds
        alone = [lab for lab, ks in items if 0 not in ks and 1 not in ks]
        default = Counter(alone or [lab for lab, _ in items]).most_common(1)[0][0]
        pred = [default] * len(items)
        mine = [(-1, "", "", default)]
        for t in range(len(TEMPLATES)):
            groups = defaultdict(list)
            for idx, (_, ks) in enumerate(items):
                if t in ks:
                    groups[ks[t]].append(idx)
            for key, idxs in groups.items():
                if len(idxs) < min_gain:
                    continue
                best, hits = Counter(items[j][0] for j in idxs).most_common(1)[0]
                gain = hits - sum(pred[j] == items[j][0] for j in idxs)
                kind, l, r = TEMPLATES[t]
                sure = guard and kind == "s" and l + r == 1 and gain >= 0 and hits >= guard[0] and hits >= guard[1] * len(idxs)
                if gain >= min_gain or (sure and any(m[3] != best for m in mine)):
                    mine.append((t, key[0], key[1], best))
                    for j in idxs:
                        pred[j] = best
        rules[kanji] = mine
    return rules


def index(rules):
    idx = {}
    for kanji, mine in rules.items():
        table = {}
        for t, left, right, reading in mine:
            table[(t, left, right)] = reading  # same template+key cannot repeat
        idx[kanji] = (mine[0][3], table)
    return idx


def predict(idx, text, i, tier):
    if text[i] not in idx:
        return None
    default, table = idx[text[i]]
    best, best_t = default, -1
    for t, key in keys(text, i, tier):
        r = table.get((t, key[0], key[1]))
        if r is not None and t > best_t:
            best, best_t = r, t
    return best


def evaluate(idx, data, tier):
    total = right = unseen = sent_ok = sents = 0
    for text, labels in data:
        ok = True
        for i, lab in enumerate(labels):
            if lab is None:
                continue
            total += 1
            p = predict(idx, text, i, tier)
            unseen += p is None
            if p == lab:
                right += 1
            else:
                ok = False
        sents += 1
        sent_ok += ok
    return right / total, unseen / total, sent_ok / sents, total


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("train")
    ap.add_argument("tests", nargs="+")
    ap.add_argument("--train", dest="ntrain", type=int, default=100000)
    ap.add_argument("--test", dest="ntest", type=int, default=20000)
    ap.add_argument("--save")
    ap.add_argument("--tier", default="han")
    ap.add_argument("--min-gain", type=int, default=2)
    a = ap.parse_args()

    train = load(a.train, a.ntrain)
    tests = {"held-out": load(a.train, a.ntest, skip=a.ntrain)}
    for p in a.tests[0:]:
        if p != a.train:
            tests[p.split("/")[-1]] = load(p)
    nk = sum(lab is not None for _, labs in train for lab in labs)
    print(f"train: {len(train)} sentences, {nk} kanji, {len({t[i] for t, labs in train for i, lab in enumerate(labs) if lab is not None})} distinct")
    if a.save:
        rules = learn(train, a.tier, a.min_gain)
        json.dump(rules, open(a.save, "w"), ensure_ascii=False)
        print(f"saved {sum(len(v) - 1 for v in rules.values())} rules for {len(rules)} kanji")
    else:
        print("tier min_gain rules(excl. defaults) | " + " | ".join(f"{k}: kanji acc / sentence acc" for k in tests))
        for tier in ("han", "any"):
            for g in (10**9, 50, 20, 10, 5, 3, 2, 1):
                rules = learn(train, tier, g)
                idx = index(rules)
                cells = []
                for name, data in tests.items():
                    acc, unseen, sacc, total = evaluate(idx, data, tier)
                    cells.append(f"{acc:.4f} / {sacc:.3f} (unseen {unseen:.4f}, n={total})")
                label = "default-only" if g > 10**6 else g
                print(f"{tier} {label} {sum(len(v) - 1 for v in rules.values())} | " + " | ".join(cells), flush=True)
