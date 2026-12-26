"""The ruby of the Wasm font: its glyphs, and whether the readings run into each other or sit on the wrong characters."""
import os
import struct
import sys
import unicodedata as ud

from fontTools.ttLib import TTFont

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../analyzer/check'))
from readings import hira  # noqa: E402


class RubyFont:
    def __init__(self, path):
        f = TTFont(path)
        d = f.reader['Rby ']
        n, m = struct.unpack_from('<II', d)
        self.ruby = {}   # glyph id -> kana
        for i in range(n):
            cp, *glyphs = struct.unpack_from('<%dI' % (1 + m), d, 36 + 4 * m + 4 * (1 + m) * i)
            self.ruby.update((g, chr(cp)) for g in glyphs)
        order, hm = f.getGlyphOrder(), f['hmtx']
        self.radv = {g: hm[order[g]][0] for g in self.ruby}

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
