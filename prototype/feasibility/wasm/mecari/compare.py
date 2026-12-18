# Compares run.c's output with the teacher's labels (the demo in Chromium, teacher.js): per sentence, the pieces
# [base, reading, w] the same; per kanji, the reading of its piece the same.
# usage: compare.py gold.jsonl wasm.jsonl
import json, sys
KANJI = lambda ch: '\u3400' <= ch <= '\u9fff' or ch == '々'


def per_char(s):
    out = []
    for base, reading, w in s:
        for ch in base:
            out.append((ch, reading, len(base)))
    return out


gold = {}
for l in open(sys.argv[1]):
    x = json.loads(l); gold[x['t']] = x['s']
same_s = n_s = same_k = n_k = 0
diffs = []
for l in open(sys.argv[2]):
    x = json.loads(l)
    g = [list(p) for p in gold[x['t']]]
    w = [[b, r, int(f)] for b, r, f in x['s'] if b]
    g = [[b, r, int(f)] for b, r, f in g if b]
    n_s += 1; same_s += g == w
    gc, wc = per_char(g), per_char(w)
    if [c for c, _, _ in gc] != [c for c, _, _ in wc]:
        diffs.append((x['t'], 'characters differ')); continue
    for a, b in zip(gc, wc):
        if KANJI(a[0]):
            n_k += 1; same_k += a[1:] == b[1:]
    if g != w:
        diffs.append((x['t'], [(a, b) for a, b in zip(g, w) if a != b][:3]))
print(f'sentences: {same_s}/{n_s} the same ({100 * same_s / n_s:.2f}%)')
print(f'kanji: {same_k}/{n_k} the same reading and piece ({100 * same_k / max(n_k, 1):.2f}%)')
for d in diffs[:10]:
    print(d)
