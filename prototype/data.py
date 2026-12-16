"""Throwaway: pull kanji readings and common words from KANJIDIC2/JMdict, align kana to kanji."""

import json
import sqlite3
import sys
from collections import Counter, defaultdict
from functools import lru_cache

import jamdict_data

G1 = "一右雨円王音下火花貝学気九休玉金空月犬見五口校左三山子四糸字耳七車手十出女小上森人水正生青夕石赤千川先早草足村大男竹中虫町天田土二日入年白八百文木本名目立力林六"
DAKU = dict(zip("かきくけこさしすせそたちつてとはひふへほ", "がぎぐげござじずぜぞだぢづでどばびぶべぼ"))
HANDAKU = dict(zip("はひふへほ", "ぱぴぷぺぽ"))
COMMON = ("news1", "ichi1", "spec1", "spec2", "gai1")


def hira(s):
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)


def is_kanji(c):
    return "一" <= c <= "鿿"


db = sqlite3.connect(jamdict_data.JAMDICT_DB_PATH)

# kanji -> ordered base readings (stem only), and kun okurigana: kanji -> [(stem, okurigana)]
readings, okuri, grade = defaultdict(list), defaultdict(list), {}
for lit, g, rtype, val in db.execute(
    "select c.literal, c.grade, r.r_type, r.value from character c join rm_group g on g.cid=c.ID "
    "join reading r on r.gid=g.ID where r.r_type in ('ja_on','ja_kun') and c.grade is not null order by c.ID, r.rowid"
):
    grade[lit] = g
    val = hira(val).replace("-", "")
    stem, _, oku = val.partition(".")
    if stem not in readings[lit]:
        readings[lit].append(stem)
    if oku and (stem, oku) not in okuri[lit]:
        okuri[lit].append((stem, oku))


def variants(r):
    out = [r]
    heads = [r] + [m[r[0]] + r[1:] for m in (DAKU, HANDAKU) if r[0] in m]
    for h in heads:
        if h not in out:
            out.append(h)
        if len(h) >= 2 and h[-1] in "つちくき" and h[:-1] + "っ" not in out:
            out.append(h[:-1] + "っ")
    return out


def align(word, kana):
    """Return [reading per kanji] or None when no per-kanji split exists (jukujikun etc.)."""
    w = hira(word)

    @lru_cache(None)
    def go(i, j):
        if i == len(w):
            return () if j == len(kana) else None
        c = w[i]
        if not is_kanji(c):
            return go(i + 1, j + 1) if j < len(kana) and kana[j] == c else None
        for base in readings.get(c, ()):
            for v in variants(base):
                if kana.startswith(v, j):
                    rest = go(i + 1, j + len(v))
                    if rest is not None:
                        return (v,) + rest
        return None

    return go(0, 0)


# common words: (kanji form, first kana reading)
words = {}
for idseq, text in db.execute(
    f"select distinct k.idseq, k.text from Kanji k join KJP p on p.kid=k.ID where p.text in {COMMON}"
):
    if not any(is_kanji(c) for c in text) or text in words:
        continue
    row = db.execute("select text from Kana where idseq=? and nokanji=0 order by ID limit 1", (idseq,)).fetchone()
    if row:
        words[text] = hira(row[0])

aligned, unaligned = {}, {}
for w, k in words.items():
    if not all(c in readings for c in w if is_kanji(c)):
        continue
    a = align(w, k)
    (aligned if a else unaligned)[w] = a or k


def defaults(scope):
    """isolated default = reading of the one-kanji word; compound default = most used in multi-kanji words."""
    iso, comp = {}, {}
    use = defaultdict(Counter)
    for w, a in aligned.items():
        ks = [c for c in w if is_kanji(c)]
        if len(ks) > 1:
            for c, r in zip(ks, a):
                use[c][r] += 1
    for c in scope:
        one = aligned.get(c)
        iso[c] = one[0] if one else okuri[c][0][0] if okuri[c] else readings[c][0]
        comp[c] = use[c].most_common(1)[0][0] if use[c] else readings[c][0]
    return iso, comp


def needs_rule(w, a, iso, comp):
    ks = [c for c in w if is_kanji(c)]
    if len(ks) == 1:
        # okurigana words are handled by okurigana rules, not the word table
        return len(w) == 1 and a[0] != iso[ks[0]]
    adjacent = any(is_kanji(x) and is_kanji(y) for x, y in zip(w, w[1:]))
    return any(r != (comp[c] if adjacent else iso[c]) for c, r in zip(ks, a))


def stats(scope, label):
    iso, comp = defaults(scope)
    inscope = {w: a for w, a in aligned.items() if all(c in scope for c in w if is_kanji(c))}
    un = {w: k for w, k in unaligned.items() if all(c in scope for c in w if is_kanji(c))}
    two = [w for w, a in inscope.items() if needs_rule(w, a, iso, comp)]
    one = [w for w, a in inscope.items() if needs_rule(w, a, iso, iso)]
    print(f"[{label}] kanji={len(scope)} common words={len(inscope) + len(un)} unaligned={len(un)}")
    print(f"  word rules, one default per kanji: {len(one)}")
    print(f"  word rules, isolated + compound defaults: {len(two)}")
    print(f"  reading glyphs (incl. variants seen): {sum(len(set(readings[c]) | {r for w, a in inscope.items() for k, r in zip([x for x in w if is_kanji(x)], a) if k == c}) for c in scope)}")
    lens = Counter(len(r) for c in scope for r in readings[c])
    print(f"  ruby length histogram (kana per kanji): {dict(sorted(lens.items()))}")
    return iso, comp, inscope, un, two


if __name__ == "__main__":
    jouyou = [c for c, g in grade.items() if g in "123456" or g == "8"]
    stats(jouyou, "jouyou")
    iso, comp, inscope, un, rules = stats(list(G1), "grade1")
    print("  unaligned sample:", list(un.items())[:40])
    json.dump(
        {
            "readings": {c: readings[c] for c in G1},
            "okuri": {c: okuri[c] for c in G1},
            "iso": iso,
            "comp": comp,
            "words": {w: inscope[w] for w in rules},
            "jukujikun": {w: k for w, k in un.items() if all(is_kanji(c) for c in w)},
        },
        open(sys.argv[1], "w"),
        ensure_ascii=False,
        indent=1,
    )
