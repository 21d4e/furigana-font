"""Compares the port's lattice JSON (LATTICE=1) with the engine's DEBUG=1 output for one sentence: nodes missing
on either side, and per node the features that differ, and the score.

    python3 compare_lattice.py port_lattice.json engine_debug.txt
"""
import json
import re
import sys


def main(port, ours):
    j = json.loads(open(port, encoding='utf-8').read().split('\n')[0])
    pn = {}
    for nd in j['nodes']:
        label = nd['label'].split('\n')
        tip = nd.get('tooltip', '')
        feats = {}
        if 'Features:\n' in tip:
            for l in tip.split('Features:\n', 1)[1].split('\n'):
                parts = l.split('\t')
                if len(parts) == 4:
                    feats[parts[1]] = (float(parts[2]), int(parts[3]))
        pn.setdefault((nd['begin'], nd['end'], label[0]), []).append((label, feats))
    on = {}
    cur = None
    for l in open(ours, encoding='utf-8'):
        p = l.rstrip('\n').split('\t')
        if p[0] == 'NODE':
            cur = {'score': float(p[5]), 'pron': p[4], 'feats': {}}
            on.setdefault((int(p[1]), int(p[2]), p[3]), []).append(cur)
        elif p[0] == 'F':
            cur['feats'][p[1]] = (float(p[2]), int(p[3]))
    for k in sorted(set(pn) | set(on)):
        a, b = pn.get(k, []), on.get(k, [])
        if len(a) != len(b):
            print('node count differs', k, len(a), len(b), [x[0] for x in a])
        for (label, fa), nb in zip(a, b):
            fb = nb['feats']
            miss = sorted(set(fa) - set(fb))
            extra = sorted(set(fb) - set(fa))
            if miss or extra:
                print(k, label[1:], 'ours %.2f' % nb['score'], nb['pron'])
                for m in miss:
                    print('   port only', m, fa[m])
                for m in extra:
                    print('   ours only', m, fb[m])


if __name__ == '__main__':
    main(*sys.argv[1:])
