"""Checks the engine's features node by node against the port's lattice JSON, for many sentences.

    python3 check_features.py engine model.bin lines.txt port_lattices.jsonl

For each node the port scored (Mecari computes features only inside ambiguous spans), the engine must have a node
on the same span with the same set of (key, value, index) features; reports the count and the largest score
difference (the port prints scores with two decimals).
"""
import json
import subprocess
import sys


def main(engine, model, lines_path, lat_path):
    lines = [l for l in open(lines_path, encoding='utf-8').read().split('\n') if l]
    lats = [l for l in open(lat_path, encoding='utf-8').read().split('\n') if l]
    out = subprocess.run([engine, model, lines_path], env={'DEBUG': '1'}, capture_output=True, text=True).stdout
    per = []
    cur_nodes = {}
    for l in out.split('\n'):
        p = l.split('\t')
        if p[0] == 'NODE':
            cur = [float(p[5]), set()]
            cur_nodes.setdefault((int(p[1]), int(p[2])), []).append(cur)
        elif p[0] == 'F':
            cur[1].add((p[1], round(float(p[2]), 5), int(p[3])))
        elif l.startswith('{'):
            per.append(cur_nodes)
            cur_nodes = {}
    # (the engine prints a line's nodes before the line's JSON)
    nodes_total = differing = 0
    maxdiff = 0.0
    for t, lj, ours in zip(lines, lats, per):
        port = json.loads(lj)
        for nd in port['nodes']:
            tip = nd.get('tooltip', '')
            if 'Features:\n' not in tip:
                continue
            fs = set()
            for l in tip.split('Features:\n', 1)[1].split('\n'):
                p = l.split('\t')
                if len(p) == 4:
                    fs.add((p[1], round(float(p[2]), 5), int(p[3])))
            sc = float(nd['label'].split('\n')[-1])
            nodes_total += 1
            m = [x for x in ours.get((nd['begin'], nd['end']), []) if x[1] == fs]
            if not m:
                differing += 1
                if differing <= 5:
                    print('differs:', t, (nd['begin'], nd['end']), nd['label'].replace('\n', ' | '))
            else:
                maxdiff = max(maxdiff, abs(round(m[0][0], 2) - sc))
    print(f'scored nodes: {nodes_total}, differing: {differing}, largest score difference: {maxdiff:.2f}')


if __name__ == '__main__':
    main(*sys.argv[1:])
