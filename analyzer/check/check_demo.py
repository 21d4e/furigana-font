"""Tells whether the Rust analyzer reads as Mecari itself does with the same model, by asking the public demo.

usage: python3 check_demo.py MODEL_TAG WORKDIR [N]

Gives the demo N sentences (default 300, drawn with a fixed seed from the sets run into WORKDIR/rs), one at a time,
because what stands before a sentence can change its first word. Exits with 1 if a word of kanji and digits reads
differently, or the text is cut into other words: the analyzer then does something other than Mecari's program, whatever
the model. (The demo shows no reading over kana, so words with kana in them are compared by the cuts alone.)
If the demo runs another model than MODEL_TAG (models/version.json), nothing can be told; exits with 2.
Needs node, playwright and google.github.io.
"""
import glob
import json
import os
import random
import re
import subprocess
import sys
import unicodedata as ud
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from readings import hira, lines  # noqa: E402

READ = re.compile(r'[\u3005-\u3007\u4e00-\u9fff\uf900-\ufaff0-9,.:/]+')   # what the demo shows a whole reading over
VERSION = 'https://google.github.io/mecari/models/version.json'


def norm(s):
    return re.sub('[‐-―−]', '-', ud.normalize('NFKC', s))


def words(pieces):
    """Joins the demo's pieces (a word's first has 1 in the third place) into [word, reading]."""
    out = []
    for base, reading, first in pieces:
        if first or not out:
            out.append([norm(base), hira(reading)])
        else:
            out[-1][0] += norm(base)
            out[-1][1] += hira(reading)
    return out


def main(tag, work, n=300):
    version = json.load(urllib.request.urlopen(VERSION, timeout=60))['version']
    if version != tag:
        print(f'demo: not compared: the demo runs {version}, not {tag}')
        return 2
    ours = {}
    for p in sorted(glob.glob(os.path.join(work, 'rs', '*.jsonl'))):
        if not p.endswith('stress.jsonl'):
            ours.update((r['t'], r['s']) for r in lines(p) if not re.search(r'\s', r['t']))
    asked = random.Random(1).sample(sorted(ours), min(int(n), len(ours)))
    src, out = os.path.join(work, 'demo.txt'), os.path.join(work, 'demo.jsonl')
    with open(src, 'w', encoding='utf-8') as f:
        f.write('\n'.join(asked) + '\n')
    run = subprocess.run(['node', os.path.join(HERE, 'ask_demo.js'), src, out, '0'], capture_output=True, text=True)
    if run.returncode:
        print(f'demo: not compared: ask_demo.js failed\n{run.stderr[-2000:]}')
        return 2
    demo = lines(out)
    cuts = readings = 0
    for d in demo:
        a, b = [[norm(w[0]), hira(w[1])] for w in ours[d['t']] if w[0].strip()], words(d['s'])
        read = [[w for w in x if READ.fullmatch(w[0])] for x in (a, b)]
        cut = [w for w, _ in a] != [w for w, _ in b]
        cuts += cut
        readings += read[0] != read[1]
        if cut or read[0] != read[1]:
            print(f"  {d['t']}\n    analyzer: {' '.join('/'.join(w) for w in a)}\n    demo:   {' '.join('/'.join(w) for w in b)}")
    print(f'demo: {len(demo)} of {len(asked)} sentences compared; words cut differently in {cuts}, read differently in {readings}')
    return int(bool(cuts or readings or len(demo) != len(asked)))


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
