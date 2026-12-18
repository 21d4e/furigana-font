"""Throwaway: does the number machine plus a learned table beat rules on numbers and the character after them?
The table is keyed by what the machine carries on its tape: the exact value below 100, else the last unit pronounced.
usage: number_layer.py labelled.jsonl  (130k train, last 20k test)"""
import json
import sys
import unicodedata
from collections import Counter, defaultdict

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/feasibility/distill")
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from distill import index, is_han, learn, load, predict
from tape_vm import say

path = sys.argv[1]


def strong(ch):
    """Script that decides the shaping run in Chromium (digits and punctuation follow the character before them)."""
    if is_han(ch):
        return "han"
    return "other" if ch.isalpha() or "ぁ" <= ch <= "ヿ" else None


def instances(skip, limit):
    for n, line in enumerate(open(path, encoding="utf-8")):
        if n < skip or n >= skip + limit:
            continue
        s = json.loads(line)["s"]
        text = "".join(seg[0] for seg in s)
        pos = 0
        for i, (b, r) in enumerate(s):
            nb = unicodedata.normalize("NFKC", b)
            if nb.isdigit() and nb.isascii() and (len(nb) == 1 or nb[0] != "0") and len(nb) <= 12:
                nxt = s[i + 1] if i + 1 < len(s) else ("", "")
                before = next((strong(c) for c in reversed(text[:pos]) if strong(c)), None)
                yield {"n": int(nb), "digits": nb, "R": r.replace(" ", ""), "c": nxt[0][:1], "r": nxt[1] if len(nxt[0]) == 1 else None,
                       "text": text, "at": pos + len(b), "joined": before in (None, "han"), "sent": n - skip}  # fmt: skip
            pos += len(b)


def sig(n):
    if n == 0:
        return None
    last = str(n % 10) if n % 10 else "十" if n % 100 else "百" if n % 1000 else "千" if n % 10000 else "万" if n % 10**8 else "億"
    return last, len(str(n).rstrip("0")) == 1  # last unit, and whether it is the only thing pronounced


def edit(plain, target):
    k = 0
    while k < min(len(plain), len(target)) and plain[k] == target[k]:
        k += 1
    return plain[k:], target[k:]


def apply(plain, e):
    return plain[: len(plain) - len(e[0])] + e[1] if e and plain.endswith(e[0]) else plain


train, test = list(instances(0, 130000)), list(instances(130000, 20000))
exact, by_sig, memo = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
for x in train:
    for c in {x["c"], None}:  # None: the machine cannot see what follows
        r = x["r"] if c else None
        if x["n"] < 100:
            exact[x["n"], c][x["R"], r] += 1
        by_sig[sig(x["n"]), c][edit(say(x["n"]), x["R"]), r] += 1
        memo[x["digits"], c][x["R"], r] += 1
top = lambda t, k: t[k].most_common(1)[0][0] if k in t else None  # noqa: E731
sents = [load(path, 130000), load(path, 20000, 130000)]
han, anyr = index(learn(sents[0], "han", 2)), index(learn(sents[0], "any", 2))


def tape(x, sees_next):
    c = x["c"] if sees_next else None
    hit = top(exact, (x["n"], c)) if x["n"] < 100 else None
    if hit:
        return hit
    hit = top(by_sig, (sig(x["n"]), c))
    return (apply(say(x["n"]), hit[0]), hit[1]) if hit else (apply(say(x["n"]), (top(by_sig, (sig(x["n"]), None)) or [None])[0]), None)


def report(name, rows):
    g = sum(a for a, _ in rows)
    k = [b for _, b in rows if b is not None]
    print(f"  {name}: number {g / len(rows):.1%} of {len(rows)}" + (f", kanji after it {sum(k) / len(k):.1%} of {len(k)}" if k else ""))


seen = {(x["digits"], x["c"]) for x in train}
for env in ("whole line", "Chromium runs"):
    for subset, keep in (("all numbers", lambda x: True), ("number + next character not in training", lambda x: (x["digits"], x["c"]) not in seen)):
        rows = defaultdict(list)
        for x in test:
            if not keep(x):
                continue
            kanji = x["r"] is not None and is_han(x["c"])
            text = sents[1][x["sent"]][0]
            sees = env == "whole line" or (x["joined"] and (is_han(x["c"]) or not strong(x["c"] or "。")))
            rule = lambda idx, tier: predict(idx, text, x["at"], tier) == x["r"] if kanji else None  # noqa: E731
            m = top(memo, (x["digits"], x["c"] if sees else None)) or top(memo, (x["digits"], None)) or (say(x["n"]), None)
            rows["plain number, kanji by kanji-only rules"].append((say(x["n"]) == x["R"], rule(han, "han")))
            if env == "whole line":
                rows["memorised number, kanji by rules that see the digits"].append((m[0] == x["R"], rule(anyr, "any")))
            t = tape(x, sees)
            rows["tape: machine + learned table"].append((t[0] == x["R"], (t[1] == x["r"] if t[1] else rule(han, "han")) if kanji else None))
        print(f"{env}, {subset}")
        for name, r in rows.items():
            report(name, r)
print(f"table: {len(exact)} exact-value entries, {len(by_sig)} last-unit entries; numbers before kana in test: {sum(not x['joined'] for x in test) / len(test):.1%}")
