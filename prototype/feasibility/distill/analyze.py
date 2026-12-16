"""Feasibility 3: where the kanji-only student loses, and the ceiling of any kanji-only method.
usage: analyze.py tatoeba.jsonl ntrain ntest"""
import sys
from collections import Counter, defaultdict
from distill import evaluate, index, is_han, learn, load, predict

path, ntrain, ntest = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
train, test = load(path, ntrain), load(path, ntest, skip=ntrain)

def runs(text):
    i = 0
    while i < len(text):
        j = i
        while j < len(text) and is_han(text[j]) == is_han(text[i]):
            j += 1
        if is_han(text[i]):
            yield i, j
        i = j

# ceiling: the best any method can do when it sees only the kanji run (majority reading per run+position, fitted on the test set itself)
seen = defaultdict(Counter)
for text, labels in test:
    for i, j in runs(text):
        for k in range(i, j):
            seen[text[i:j], k - i][labels[k]] += 1
total = sum(sum(c.values()) for c in seen.values())
print(f"ceiling for kanji-only context (oracle on test): {sum(c.most_common(1)[0][1] for c in seen.values()) / total:.4f}")

han = index(learn(train, "han", 2))
anyr = index(learn(train, "any", 2))
print(f"rules learned with kana context, used where only kanji are visible: {evaluate(anyr, test, 'han')[0]:.4f}")
err = Counter(); n = Counter()
for text, labels in test:
    for i, j in runs(text):
        for k in range(i, j):
            kind = ("single kanji" if j - i == 1 else "in a kanji run") + (", kana follows" if j < len(text) and "ぁ" <= text[j] <= "ん" and k == j - 1 else "")
            n[kind] += 1
            err[kind] += predict(han, text, k, "han") != labels[k]
for kind in n:
    print(f"  {kind}: {n[kind]} kanji, kanji-only student wrong on {err[kind] / n[kind]:.3f} ({err[kind] / sum(err.values()):.2f} of all errors)")
# learning curve for the kanji-only student
for m in (10000, 30000, 60000, 130000):
    if m <= ntrain:
        r = learn(train[:m], "han", 2); a = learn(train[:m], "any", 2)
        print(f"train={m}: han rules={sum(len(v)-1 for v in r.values())} acc={evaluate(index(r), test, 'han')[0]:.4f} | any rules={sum(len(v)-1 for v in a.values())} acc={evaluate(index(a), test, 'any')[0]:.4f}")
