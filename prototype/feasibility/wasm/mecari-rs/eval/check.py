"""Compares a run of run_all.sh with the port (Mecari itself) and prints the numbers of docs 2f-2q.

usage: python3 check.py WORKDIR [OLD_WORKDIR]

WORKDIR holds, per set (sets/*.txt):
  gold/SET.jsonl         the port's words and readings (run, TOKENS=1)
  rs/SET.jsonl           the Rust engine's (mecari-cli)
  port-shaped/SET.jsonl  the port's font shaped by HarfBuzz (shape_json build/mecari.ttf)
  rs-shaped/SET.jsonl    the Rust font shaped by HarfBuzz (shape_json build/mecari-rs.ttf)
  rs-spans/SET.jsonl     where the Rust font puts each reading (meter)
and the two fonts as port.ttf and rs.ttf. With OLD_WORKDIR (an earlier run), it also reports kanji that lost
their reading and sentences whose readings moved.

Per set it prints:
  words      sentences whose words and readings are the port's: the same / the same but for white space / other
  ruby       of the sentences the port drew ruby in and reads no digit or symbol in (since 2p the Rust font
             draws no reading over those), those where the Rust font draws the same kana
  overlap    pairs of readings that run into each other
  placement  readings over characters of a word without that reading (2l)
  width      the shaped text's width against the text's own, without ruby, and how many sentences grew
"""
import json
import os
import re
import struct
import sys
import unicodedata as ud

from fontTools.ttLib import TTFont

SETS = ['eval', 'num2000', 'money900', 'time1000', 'date1000', 'datetat58']


def lines(p):
    with open(p, encoding='utf-8') as f:
        return [json.loads(l) for l in f if l.strip()]


# --- words and readings ---------------------------------------------------------------------------------------

def words(gold, rs):
    norm = lambda r: [(s.strip(), p) for s, p, *_ in r['s'] if s.strip()]
    same = ws = 0
    for g, r in zip(gold, rs):
        if g['s'] == r['s']:
            same += 1
        elif norm(g) == norm(r):
            ws += 1
    return same, ws, len(gold) - same - ws


# --- ruby kana drawn ------------------------------------------------------------------------------------------

def ruby_map(font, rs):
    """Glyph id -> kana, from the 'Rby ' table (the two fonts lay it out differently)."""
    d = TTFont(font).reader['Rby ']
    if rs:
        n, m = struct.unpack_from('<II', d)
        out = {}
        for i in range(n):
            rec = struct.unpack_from('<%dI' % (1 + m), d, 8 + 4 * m + 4 * (1 + m) * i)
            for g in rec[1:]:
                out[g] = chr(rec[0])
        return out
    n = struct.unpack_from('<I', d)[0]
    return {struct.unpack_from('<II', d, 4 + 8 * i)[1]: chr(struct.unpack_from('<II', d, 4 + 8 * i)[0]) for i in range(n)}


def kana(row, m):
    return ''.join(m.get(g[0], '') for g in row['g'])


def digit_or_symbol(c):
    """hb/src/lib.rs's is_digit_or_symbol: since 2p the Rust font draws no reading over these."""
    o = ord(c)
    if 0x41 <= o <= 0x5A or 0x61 <= o <= 0x7A or 0xFF21 <= o <= 0xFF3A or 0xFF41 <= o <= 0xFF5A:
        return False
    return (0x21 <= o <= 0x7E or 0xA1 <= o <= 0xBF or o in (0xD7, 0xF7) or 0xFF01 <= o <= 0xFF5E
            or 0xFFE0 <= o <= 0xFFEE or 0x2000 <= o <= 0x2BFF or 0x3000 <= o <= 0x3004 or 0x3008 <= o <= 0x303F)


def reads_digits(gold_row):
    """Whether the port draws a reading over a digit or symbol in this sentence (a word with one and a reading)."""
    return any(any(map(digit_or_symbol, w[0])) and w[1] not in ('', 'sil-m', 'sil-s', '∅') and hira(w[1])
               for w in gold_row['s'])


def ruby(gold, port, rs, mp, mr):
    """Of the sentences the port draws ruby in and reads no digit or symbol, those where the Rust font draws the
    same kana. Sentences where the port reads digits or symbols differ on purpose since 2p (not counted)."""
    both = [(g, n) for w, g, n in zip(gold, port, rs)
            if g['ok'] and n['ok'] and kana(g, mp) and not reads_digits(w)]
    return sum(kana(g, mp) == kana(n, mr) for g, n in both), len(both)


# --- overlaps and width ---------------------------------------------------------------------------------------

class RsFont:
    def __init__(self, path):
        f = TTFont(path)
        d = f.reader['Rby ']
        n, m = struct.unpack_from('<II', d)
        self.ruby = {g for i in range(n) for g in struct.unpack_from('<%dI' % (1 + m), d, 8 + 4 * m + 4 * (1 + m) * i)[1:]}
        order, hm = f.getGlyphOrder(), f['hmtx']
        self.radv = {g: hm[order[g]][0] for g in self.ruby}
        self.cmap, self.hm = f.getBestCmap(), hm

    def overlaps(self, rows):
        bad = 0
        for r in rows:
            pen, boxes = 0, []
            for g, adv, dx, dy in r['g']:
                if g in self.ruby:
                    boxes.append((pen + dx, pen + dx + self.radv[g]))
                pen += adv
            boxes.sort()
            bad += sum(1 for a, b in zip(boxes, boxes[1:]) if b[0] < a[1] - 1)
        return bad

    def plain(self, t):
        return sum(self.hm[self.cmap[ord(c)]][0] if ord(c) in self.cmap else 1000 for c in t)

    def width(self, rows):
        w = lambda r: sum(g[1] for g in r['g'])
        shaped = sum(map(w, rows))
        plain = sum(self.plain(r['t']) for r in rows)
        return 100 * (shaped - plain) / plain, sum(1 for r in rows if w(r) > self.plain(r['t']))


# --- placement (2l) -------------------------------------------------------------------------------------------

def hira(p):
    return ''.join(c for c in p if '\u3041' <= c <= '\u3096')


def placement(spans, tokens):
    """Readings whose characters are not in a word (from the last matched one on) that has that reading, or in a run
    of words, for a character that holds several (㍿). The meter's readings leave ー out, so the comparison keeps
    hiragana only."""
    bad = total = 0
    for sp, tk in zip(spans, tokens):
        t = sp['t']
        toks = [(ud.normalize('NFKC', s).replace(' ', ''), hira(p.replace(' ', ''))) for s, p, *_ in tk['s']]
        j = 0
        for b, e, k in sp['r']:
            total += 1
            k = hira(k)
            base = ud.normalize('NFKC', t[b:e]).replace(' ', '')
            for jj in range(j, len(toks)):
                if base and base in toks[jj][0] and k in toks[jj][1]:
                    j = jj
                    break
            else:
                bad += not any(base == ''.join(x[0] for x in toks[a:z]) and k == ''.join(x[1] for x in toks[a:z])
                               for a in range(j, len(toks)) for z in range(a + 2, min(a + 5, len(toks)) + 1))
    return bad, total


# --- against an earlier run -----------------------------------------------------------------------------------

KANJI = re.compile(r'[\u3005-\u3007\u4e00-\u9fff\uf900-\ufaff]')


def kanji_lost(old, new):
    lost = moved = 0
    for a, b in zip(old, new):
        t = a['t']
        ca = {i for x, y, _ in a['r'] for i in range(x, y) if KANJI.match(t[i])}
        cb = {i for x, y, _ in b['r'] for i in range(x, y) if KANJI.match(t[i])}
        lost += len(ca - cb)
        moved += a['r'] != b['r']
    return lost, moved


def main():
    w = sys.argv[1]
    old = sys.argv[2] if len(sys.argv) > 2 else None
    p = lambda d, s, root=w: os.path.join(root, d, s + '.jsonl')
    mp = ruby_map(os.path.join(w, 'port.ttf'), False)
    mr = ruby_map(os.path.join(w, 'rs.ttf'), True)
    rf = RsFont(os.path.join(w, 'rs.ttf'))
    for s in SETS:
        if not os.path.exists(p('rs', s)):
            continue
        gold, rs = lines(p('gold', s)), lines(p('rs', s))
        same, ws, other = words(gold, rs)
        shaped = lines(p('rs-shaped', s))
        rsame, rn = ruby(gold, lines(p('port-shaped', s)), shaped, mp, mr)
        bad, total = placement(lines(p('rs-spans', s)), rs)
        pct, grew = rf.width(shaped)
        print(f'{s}: {len(gold)} sentences')
        print(f'  words      the same {same}, white space only {ws}, other {other}')
        print(f'  ruby       the same as the port in {rsame} / {rn} (sentences where the port reads no digit or symbol)')
        print(f'  overlap    {rf.overlaps(shaped)} pairs')
        print(f'  placement  {bad} of {total} readings on the wrong characters')
        print(f'  width      {pct:+.2f}% against the text without ruby; {grew} sentences wider')
        if old and os.path.exists(p('rs-spans', s, old)):
            lost, moved = kanji_lost(lines(p('rs-spans', s, old)), lines(p('rs-spans', s)))
            print(f'  vs old     {lost} kanji lost their reading; readings changed in {moved} sentences')


if __name__ == '__main__':
    main()
