"""Looks for mistakes in the letters of the ruby, whatever the model: not whether a reading is right, but whether the
font draws the reading the engine gave, whole, over its own characters, and leaves the text alone.

usage: python3 check_text.py FONT WORKDIR SET.txt [SET.txt ...]

WORKDIR holds, per set: rs/SET.jsonl (mecari-cli), rs-shaped/SET.jsonl (shape_json) and rs-spans/SET.jsonl (meter).
Per set it counts, and prints the first few of:
  shaped     lines the font did not shape
  text       lines whose glyphs, without the ruby, are not the ones the font gives without the Wasm module
  words      lines whose words, put together, are not the line (normalized, without spaces)
  letters    letters of a reading that are not kana, so that the ruby would drop them
  drawn      lines whose ruby glyphs are not the kana of the readings that were placed
  missing    words with kanji and a reading, but no ruby on any of their kanji
  extra      ruby over digits and symbols alone, which get none (〇 does), or over emoji alone, 🈵 too
  placement  readings over characters of a word without that reading
  overlap    pairs of readings that run into each other
Exits with 1 if any is not 0.
"""
import json
import os
import re
import sys
import unicodedata as ud

import uharfbuzz as hb

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'tools')]
from check import KANJI, RsFont, hira, placement, ruby_map  # noqa: E402
from convert import REPLACEMENTS  # noqa: E402

SILENT = re.compile(r'sil-\w+|[∅* ]')          # Mecari's marks for no sound
KANA = re.compile('[\u3041-\u3096ー]*')
PICTURE = re.compile('[\U0001f000-\U0001fbff]')
KATAKANA = re.compile('[\u30a1-\u30ff]+')


def lines(path):
    # strict=False: shape_json and meter copy the line into the JSON as it is, tabs too.
    with open(path, encoding='utf-8') as f:
        return [json.loads(x, strict=False) for x in f if x.strip()]


def normal(text):
    """The text as the engine sees it, for comparing: normalized, without spaces and case."""
    t = ud.normalize('NFKC', ''.join(REPLACEMENTS.get(ord(c), c) for c in text))
    t = ''.join(REPLACEMENTS.get(ord(c), c) for c in t)
    return ''.join(t.split()).lower()


def takes_ruby(c):
    return ud.category(c)[0] == 'L' or c == '〇'


def missing(tokens, spans):
    """Words with kanji and a reading of which no kanji carries ruby. The words are found by counting the letters
    each character becomes (㍿ four); a line where they do not add up (か and a combining ゙) is passed over."""
    text = tokens['t']
    each = [normal(c) for c in text]
    solid = [i for i, c in enumerate(each) for _ in c]
    if [len(w[0]) for w in tokens['s']] != [len(normal(w[0])) for w in tokens['s']] or \
            ''.join(normal(w[0]) for w in tokens['s']) != ''.join(each):
        return []
    covered = {i for b, e, _ in spans['r'] for i in range(b, e)}
    out, at = [], 0
    for word, reading, *_ in tokens['s']:
        where = solid[at:at + len(word)]
        at += len(word)
        kanji = [i for i in where if KANJI.search(each[i]) and not PICTURE.match(text[i])]
        if kanji and hira(reading) and not covered & set(kanji):
            out.append(f'{word} {reading}')
    return out


def check(font, plain, kana_of, rows, tokens, spans):
    """{what: [example, ...]} over the lines of a set"""
    bad = {k: [] for k in ('shaped', 'text', 'words', 'letters', 'drawn', 'missing', 'extra', 'placement', 'overlap')}
    for r, tk, sp in zip(rows, tokens, spans, strict=True):
        t = r['t']
        if not r['ok']:
            bad['shaped'].append(t)
            continue
        if [g[0] for g in r['g'] if g[0] not in font.ruby] != plain(t):
            bad['text'].append(t)
        if normal(''.join(w[0] for w in tk['s'])) != normal(t):
            bad['words'].append(f"{t} | {''.join(w[0] for w in tk['s'])}")
        for word, reading, *_ in tk['s']:
            if KATAKANA.fullmatch(word):
                continue  # gets no ruby
            left = KANA.sub('', SILENT.sub('', reading))
            if left:
                bad['letters'].append(f'{t} | {word} {reading}')
        drawn = hira(''.join(kana_of.get(g[0], '') for g in r['g']))
        if drawn != hira(''.join(k for *_, k in sp['r'])):
            bad['drawn'].append(f'{t} | {drawn}')
        bad['missing'] += [f'{t} | {w}' for w in missing(tk, sp)]
        if any(not any(map(takes_ruby, normal(PICTURE.sub('', t[b:e])))) for b, e, _ in sp['r']):
            bad['extra'].append(t)
        # characters that normalizing removes would hide the word from placement()
        bare = {'t': tk['t'], 'r': [[b, e, k] for b, e, k in sp['r'] if normal(t[b:e]) == ud.normalize('NFKC', t[b:e]).lower()]}
        if placement([bare], [tk])[0]:
            bad['placement'].append(t)
        if font.overlaps([r]):
            bad['overlap'].append(t)
    return bad


def main(font_path, work, *sets):
    font, kana_of = RsFont(font_path), ruby_map(font_path, True)
    hbfont = hb.Font(hb.Face(hb.Blob.from_file_path(font_path)))

    def plain(t):
        buf = hb.Buffer()
        buf.add_str(t)
        buf.guess_segment_properties()
        hb.shape(hbfont, buf, shapers=['ot'])
        return [g.codepoint for g in buf.glyph_infos]

    failed = 0
    for path in sets:
        name = os.path.basename(path).removesuffix('.txt')
        rows, tokens, spans = (lines(os.path.join(work, d, name + '.jsonl')) for d in ('rs-shaped', 'rs', 'rs-spans'))
        with open(path, encoding='utf-8') as f:
            n = sum(1 for x in f if x.rstrip('\n'))
        bad = check(font, plain, kana_of, rows, tokens, spans)
        print(f'{name}: {len(rows)} of {n} lines; ' + ', '.join(f'{k} {len(v)}' for k, v in bad.items()))
        for k, v in bad.items():
            for x in v[:3]:
                print(f'  {k}: {x[:160]}')
        failed += len(rows) != n or any(bad.values())
    return bool(failed)


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
