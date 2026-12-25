"""Can GSUB multiply matrices, and what does one multiply-and-add cost?  usage: matrix_check.py base.ttf [text-font.ttf]

After "How a font can run code" (https://arman.wtf/writing/a-font-can-run-code): a hidden glyph is a number, adding is a
substitution. Written from scratch here.
  typed: both matrices are in the text, 12,34×56,78= (one digit an entry); each result entry is a hidden glyph after "=",
         and one lookup per a[i][k]*b[k][j] adds the product, looked up in the 9×9 table.
  fixed: the matrix is in the font (as a neural network's weights are), the vector is typed as # (1) and . (0)."""

import io
import random
import statistics
import sys
import time

import uharfbuzz as hb
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen


def build(chars, extra, fea):
    order = [".notdef", *chars.values(), *extra]
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap({ord(c): g for c, g in chars.items()})
    fb.setupGlyf({g: TTGlyphPen(None).glyph() for g in order})
    fb.setupHorizontalMetrics({g: (500, 0) for g in order})
    fb.setupHorizontalHeader()
    fb.setupOS2()
    fb.setupPost()
    addOpenTypeFeaturesFromString(fb.font, fea)
    f = io.BytesIO()
    fb.font.save(f)
    return f.getvalue(), order


def shaper(data):
    font = hb.Font(hb.Face(hb.Blob(data)))

    def shape(text):
        b = hb.Buffer()
        b.add_str(text)
        b.guess_segment_properties()
        hb.shape(font, b, {})
        return [g.codepoint for g in b.glyph_infos]

    return shape


def clock(shape, texts, rounds=5):
    best = []
    for t in texts:
        ts = []
        for _ in range(rounds):
            t0 = time.perf_counter()
            shape(t)
            ts.append(time.perf_counter() - t0)
        best.append(min(ts))
    return statistics.median(best) * 1e6


CH = {c: f"d{c}" for c in "0123456789"} | {",": "comma", "×": "times", "=": "equal", "#": "on", ".": "off"}


def typed(n):
    top = 81 * n
    T = [f"t{v}" for v in range(top + 1)]
    fea = [f"@t = [{' '.join(T)}]; @any = [{' '.join(CH.values())}];"]
    for p in sorted({a * b for a in range(1, 10) for b in range(1, 10)}):
        fea.append(f"lookup add{p} {{ sub @t by [{' '.join(T[min(top, v + p)] for v in range(top + 1))}]; }} add{p};")
    fea.append(f"lookup begin {{ sub equal by equal {'t0 ' * (n * n)}; }} begin;")
    side = n * n + n - 1
    at_a = lambda i, k: i * (n + 1) + k  # noqa: E731
    at_b = lambda k, j: side + 1 + k * (n + 1) + j  # noqa: E731
    length = 2 * side + 1  # position of "="
    steps = []
    for i in range(n):
        for j in range(n):
            for k in range(n):
                a, b = at_a(i, k), at_b(k, j)
                rules = [f"sub d{x} {'@any ' * (b - a - 1)}d{y} {'@any ' * (length - b)}{'@t ' * (i * n + j)}@t' lookup add{x * y};" for x in range(1, 10) for y in range(1, 10)]
                name = f"m{i}{j}{k}"
                fea.append(f"lookup {name} useExtension {{ {' '.join(rules)} }} {name};")
                steps.append(name)
    fea.append("feature calt { lookup begin; " + " ".join(f"lookup {s};" for s in steps) + " } calt;")
    data, order = build(CH, T, "\n".join(fea))
    shape = shaper(data)
    rnd = random.Random(n)
    texts, wrong = [], 0
    for q in range(3000):
        A, B = ([[rnd.randint(0, 9) if q else 9 for _ in range(n)] for _ in range(n)] for _ in "AB")
        t = "×".join(",".join("".join(map(str, r)) for r in M) for M in (A, B)) + "="
        got = [int(order[g][1:]) for g in shape(t)[len(t):]]
        wrong += got != [sum(A[i][k] * B[k][j] for k in range(n)) for i in range(n) for j in range(n)]
        texts.append(t)
    us = clock(shape, texts[:200])
    print(f"typed {n}×{n} times {n}×{n}: {3000 - wrong}/3000 right; {n**3} products, {len(data) / 1024:.0f} KB, {us:.0f} µs, {us / n**3:.2f} µs a product", flush=True)


def fixed(n, limit=63):
    rnd = random.Random(n)
    W = [[rnd.randint(-7, 7) for _ in range(n)] for _ in range(n)]  # W[j][i]: input i to output j
    V = [f"v{x + limit}" for x in range(-limit, limit + 1)]
    clip = lambda x: max(-limit, min(limit, x))  # noqa: E731
    fea = [f"@v = [{' '.join(V)}]; @px = [on off];"]
    for w in range(-7, 8):
        fea.append(f"lookup add{w + 7} {{ sub @v by [{' '.join(V[clip(x + w) + limit] for x in range(-limit, limit + 1))}]; }} add{w + 7};")
    fea.append(f"lookup begin {{ sub equal by equal {f'v{limit} ' * n}; }} begin;")
    for i in range(n):
        fea.append(f"lookup in{i} useExtension {{ " + " ".join(f"sub on {'@px ' * (n - 1 - i)}equal {'@v ' * j}@v' lookup add{W[j][i] + 7};" for j in range(n) if W[j][i]) + f" }} in{i};")
    fea.append("feature calt { lookup begin; " + " ".join(f"lookup in{i};" for i in range(n)) + " } calt;")
    data, order = build(CH, V, "\n".join(fea))
    shape = shaper(data)
    texts, wrong = [], 0
    for _ in range(1000):
        x = [rnd.random() < 0.5 for _ in range(n)]
        want = [0] * n
        for i in range(n):
            if x[i]:
                want = [clip(s + W[j][i]) for j, s in enumerate(want)]
        t = "".join(".#"[b] for b in x) + "="
        wrong += [int(order[g][1:]) - limit for g in shape(t)[n + 1 :]] != want
        texts.append(t)
    us = clock(shape, texts[:200])
    print(f"fixed {n}×{n} times a vector: {1000 - wrong}/1000 right; {n * n} weights (half the inputs on), {len(data) / 1024:.0f} KB, {us:.0f} µs, {us / n / n:.2f} µs a weight", flush=True)


if __name__ == "__main__":
    for n in (2, 3, 4):
        typed(n)
    for n in (8, 16, 30):
        fixed(n)
    for p in sys.argv[1:]:
        t = "彼は駅前の市場で新鮮な魚を買い、家族のために夕食を作って待っていた。"
        us = clock(shaper(open(p, "rb").read()), [t] * 5)
        print(f"for scale, {p.rsplit('/', 1)[-1]}: a line of {len(t)} characters {us:.0f} µs, {us / len(t):.0f} µs a character")
