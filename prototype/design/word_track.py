"""Throwaway: which measures reduce the reading errors, above all inside kanji runs of three or more?

A rule may look at the cut text in addition to the plain text: a word boundary shows as "|" and hides what is behind it.
Where the boundaries come from is what the experiments vary:
  list     longest match of kanji runs against a list of words (cuts only inside kanji runs)
  teacher  the teacher's own word boundaries (not available to a font: the upper bound)
  tagger   boundaries predicted for each kanji by rules of the same kind as the reading rules, learned from the teacher's
Other measures: guard rules (see learn), and dictionary words read by the teacher as extra training text.

usage: word_track.py labelled_with_words.jsonl dictionary_words.jsonl     learn on the first 130k sentences, test on the next 20k
"""

import json
import math
import sys
from collections import Counter, defaultdict

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/feasibility/distill")
from distill import ANY, TEMPLATES, is_han

CUT = "|"
SEG = [("s", 1, 0), ("s", 0, 1), ("s", 1, 1), ("s", 2, 0), ("s", 0, 2), ("s", 2, 1), ("s", 1, 2)]  # templates on the cut text


def runs(text):
    i = 0
    while i < len(text):
        j = i
        while j < len(text) and is_han(text[j]):
            j += 1
        if j > i:
            yield i, j
        i = max(j, i + 1)


def cuts(text, words):
    """Positions inside kanji runs where a known word starts or ends."""
    out = set()
    for a, b in runs(text):
        i = a
        while i < b:
            n = next((n for n in range(min(4, b - i), 1, -1) if text[i : i + n] in words), 0)
            if n:
                out |= {i, i + n} - {a, b}
                i += n
            else:
                i += 1
    return out


def keys(text, i, cut, order):
    """order: templates from low to high priority, ("raw" | "cut", kind, left length, right length)"""
    n = len(text)
    for t, (view, kind, l, r) in enumerate(order):
        if view == "raw":
            if i - l < 0 or i + 1 + r > n:
                continue
            left, right = text[i - l : i], text[i + 1 : i + 1 + r]
            if kind == "c":
                if all(is_han(c) for c in left + right):
                    yield t, (ANY * l, ANY * r)
            else:
                yield t, (left, right)
            continue
        left, j = "", i
        while len(left) < l and j > 0:
            if j in cut:
                left = CUT + left
                break
            j -= 1
            left = text[j] + left
        right, j = "", i + 1
        while len(right) < r and j < n:
            if j in cut:
                right += CUT
                break
            right += text[j]
            j += 1
        if (len(left) == l or left[:1] == CUT) and (len(right) == r or right[-1:] == CUT) and CUT in left + right:
            yield t, (left, right)


def learn_kanji(items, order, min_gain, guard):
    """items: [(reading, {template: key})] of one kanji -> default reading, {(template, key): reading}"""
    alone = [lab for lab, ks in items if 0 not in ks and 1 not in ks]  # order starts with the any-kanji templates
    default = Counter(alone or [lab for lab, _ in items]).most_common(1)[0][0]
    pred, table = [default] * len(items), {}
    for t in range(len(order)):
        groups = defaultdict(list)
        for idx, (_, ks) in enumerate(items):
            if t in ks:
                groups[ks[t]].append(idx)
        for key, idxs in groups.items():
            best, hits = Counter(items[j][0] for j in idxs).most_common(1)[0]
            gain = hits - sum(pred[j] == items[j][0] for j in idxs)
            sure = guard and order[t][1] == "s" and order[t][2] + order[t][3] == 1 and gain >= 0 and hits >= guard[0] and hits >= guard[1] * len(idxs)
            if gain >= min_gain or (sure and any(r != best for r in list(table.values()) + [default])):
                table[t, key] = best
                for j in idxs:
                    pred[j] = best
    return default, table


def learn(data, cut_of, order, min_gain=1, guard=None):
    """guard = (support, purity): keep a one-neighbour rule that gains nothing in training when it is that sure, so that it
    outranks the any-kanji rules in text the training did not have (a kun reading before its okurigana, after any word)"""
    occ = defaultdict(list)
    for text, labels in data:
        cut = cut_of[id(text)]
        for i, lab in enumerate(labels):
            if lab is not None:
                occ[text[i]].append((lab, dict(keys(text, i, cut, order))))
    model, count = {}, 0
    for kanji, items in occ.items():
        default, table = learn_kanji(items, order, min_gain, guard)
        model[kanji] = (default, table)
        count += len(table)
    return model, count


def predict(model, text, i, cut, order):
    if text[i] not in model:
        return None
    default, table = model[text[i]]
    m = [(t, table[t, k]) for t, k in keys(text, i, cut, order) if (t, k) in table]
    return max(m)[1] if m else default


def load(path, limit=None, skip=0):
    """[(text, labels, word starts)] as distill.load, plus the positions where a word of the teacher starts"""
    out = []
    for n, line in enumerate(open(path, encoding="utf-8")):
        if n < skip:
            continue
        if limit is not None and len(out) >= limit:
            break
        text, labels, starts = [], [], set()
        for base, reading, *w in json.loads(line)["s"]:  # files labelled before the teacher script wrote word starts have none
            if w and w[0]:
                starts.add(len(text))
            for k, ch in enumerate(base):
                text.append(ch)
                labels.append(None if not is_han(ch) else reading if len(base) == 1 else f"{reading}/{len(base)}" if k == 0 else "~")
        out.append(("".join(text), labels, starts))
    return out


def unigram_cuts(text, cost, unknown):
    """Word starts of the cheapest way to cut the whole text into listed words (each has a cost; any single character may stand alone)."""
    n = len(text)
    best, back = [0.0] + [1e18] * n, [0] * (n + 1)
    for i in range(n):
        if best[i] + unknown < best[i + 1]:
            best[i + 1], back[i + 1] = best[i] + unknown, i
        for j in range(i + 1, min(n, i + 8) + 1):
            c = cost.get(text[i:j])
            if c is not None and best[i] + c < best[j]:
                best[j], back[j] = best[i] + c, i
    out, j = set(), n
    while j > 0:
        j = back[j]
        out.add(j)
    return out


def back_cuts(text, words):
    """As cuts(), matching from the end of each kanji run."""
    out = set()
    for a, b in runs(text):
        j = b
        while j > a:
            n = next((n for n in range(min(4, j - a), 1, -1) if text[j - n : j] in words), 0)
            if n:
                out |= {j - n, j} - {a, b}
                j -= n
            else:
                j -= 1
    return out


def tags(text, starts):
    """per kanji: does a word start here, does one end here"""
    return [("B" if i in starts or i == 0 else "I") + ("E" if i + 1 in starts or i + 1 == len(text) else "I") if is_han(c) else None for i, c in enumerate(text)]


def from_tags(tg):
    return {i for i, t in enumerate(tg) if t and t[0] == "B"} | {i + 1 for i, t in enumerate(tg) if t and t[1] == "E"}


if __name__ == "__main__":
    train, test = load(sys.argv[1], 130000), load(sys.argv[1], 20000, 130000)
    dic = load(sys.argv[2])
    raw = [("raw", *t) for t in TEMPLATES]
    seg = [("cut", *t) for t in SEG]
    mixed = raw[:3] + seg + raw[3:]
    seen = Counter(t[a:b] for t, _, _ in train for a, b in runs(t) if 2 <= b - a <= 4)
    lists = {"train": {w for w, c in seen.items() if c >= 2}, "dict": {t for t, _, _ in dic if all(map(is_han, t)) and len(t) <= 4}}
    lists["both"] = lists["train"] | lists["dict"]
    G = (10, 0.9)
    tagger = {}  # extra training -> model

    def cut_fn(source, more):
        if source is None:
            return lambda text, starts: set()
        if source == "teacher":
            return lambda text, starts: starts
        if source.startswith("list"):
            return lambda text, starts: cuts(text, lists[source[5:]])
        if source.startswith("back"):
            return lambda text, starts: back_cuts(text, lists[source[5:]])
        if source.startswith("tape"):  # the cheapest cut as a tape can compute it (viterbi_states.py): "tape K step"
            from viterbi_states import segment

            K, step = map(int, source.split()[1:])
            words = Counter(t[a:b] for t, _, st in train + dic for a, b in zip(sorted(st), sorted(st)[1:] + [len(t)]))
            total = sum(words.values())
            cost = {w: max(1, round(-math.log(c / total) / step)) for w, c in words.items() if len(w) <= K}
            unknown = round(-math.log(0.1 / total) / step)
            memo = {}
            return lambda text, starts: memo.get(text) or memo.setdefault(text, segment(text, cost, unknown, K)[0])
        if source.startswith("unigram"):  # "unigram" = words of the teacher in the training text; "unigram+dict" adds dictionary words, each counted once
            words = Counter(t[a:b] for t, _, st in train + (dic if "dict" in source else []) for a, b in zip(sorted(st), sorted(st)[1:] + [len(t)]))
            total = sum(words.values())
            cost = {w: -math.log(c / total) for w, c in words.items() if len(w) <= 8}
            unknown = -math.log(0.1 / total)
            memo = {}
            return lambda text, starts: memo.get(text) or memo.setdefault(text, unigram_cuts(text, cost, unknown))
        if more not in tagger:  # learn the tagger; its guard keeps sure one-neighbour tags too
            data = [(t, tags(t, s), set()) for t, _, s in train + (dic if more else [])]
            tagger[more] = learn_from(data, raw, G)
            right = total = 0
            for text, _, starts in test:
                for i, want in enumerate(tags(text, starts)):
                    if want:
                        total += 1
                        right += predict(tagger[more][0], text, i, set(), raw) == want
            print(f"  tagger{' + dictionary words' if more else ''}: {tagger[more][1]} rules, tag right for {right / total:.2%} of {total} kanji", flush=True)
        return lambda text, starts: from_tags([predict(tagger[more][0], text, i, set(), raw) if is_han(c) else None for i, c in enumerate(text)])

    def learn_from(data, order, guard, gain=1):
        return learn([(t, lab) for t, lab, _ in data], {id(t): c for t, _, c in data}, order, gain, guard)

    grid = [("as before", None, False, None, 1), ("guard", None, False, G, 1), ("dictionary words", None, True, None, 1), ("guard + dictionary words", None, True, G, 1)]
    for src in ("list train", "list dict", "list both", "teacher", "tagger", "back dict", "unigram", "unigram+dict", "tape 4 3", "tape 3 2"):
        grid += [(f"cuts from {src}", src, False, None, 1), (f"cuts from {src} + guard + dictionary words", src, True, G, 1)]
    grid += [(f"guard + dictionary words, rules that gain {g}+", None, True, G, g) for g in (2, 3, 5)]
    grid = [g for g in grid if len(sys.argv) < 4 or any(k in g[0] for k in sys.argv[3:])]
    for label, source, more, guard, gain in grid:
        fn = cut_fn(source, more)
        order = raw if source is None else mixed
        data = [(t, lab, fn(t, s)) for t, lab, s in train + (dic if more else [])]
        model, count = learn_from(data, order, guard, gain)
        tot, bad, same = Counter(), Counter(), [0, 0]
        for text, labels, starts in test:
            cut = fn(text, starts)
            for mine, want in zip(tags(text, cut), tags(text, starts)):
                if want and source:
                    same[1] += 1
                    same[0] += mine == want
            for a, b in runs(text):
                for i in range(a, b):
                    if labels[i] is not None:
                        tot[min(b - a, 3)] += 1
                        bad[min(b - a, 3)] += predict(model, text, i, cut, order) != labels[i]
        print(f"{label}: {count} rules; wrong in runs of 1 / 2 / 3+: " + " / ".join(f"{bad[k]} ({bad[k] / tot[k]:.2%})" for k in (1, 2, 3))
              + f"; all {sum(bad.values())} ({sum(bad.values()) / sum(tot.values()):.2%})" + (f"; boundaries as the teacher's for {same[0] / same[1]:.2%} of kanji" if source else ""), flush=True)
