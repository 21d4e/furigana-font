"""Compares two token files (cli.rs output against the port's TOKENS=1 output): sentences whose tokens agree
exactly, tokens on segmentation, and kanji whose reading agrees. Prints the first differing sentences.

    python3 compare_tokens.py gold.jsonl ours.jsonl [n_examples]
"""
import json
import sys


def main(gold, ours, n_ex=10):
    g = [json.loads(l) for l in open(gold, encoding='utf-8')]
    o = [json.loads(l) for l in open(ours, encoding='utf-8')]
    assert len(g) == len(o)
    same = same_seg = 0
    tok_total = tok_same = 0
    shown = 0
    for a, b in zip(g, o):
        ta = [(s, r) for s, r, _ in a['s']]
        tb = [(s, r) for s, r, _ in b['s']]
        tok_total += len(ta)
        tok_same += len(set(ta) & set(tb)) if False else sum(1 for x in tb if x in ta)
        if ta == tb:
            same += 1
        elif shown < n_ex:
            shown += 1
            print(a['t'])
            print('  port:', ' '.join(f'{s}/{r}' for s, r in ta))
            print('  rust:', ' '.join(f'{s}/{r}' for s, r in tb))
        if [s for s, _ in ta] == [s for s, _ in tb]:
            same_seg += 1
    n = len(g)
    print(f'sentences identical: {same}/{n} ({100*same/n:.1f}%), same segmentation: {same_seg}/{n}')
    print(f'tokens: {tok_same}/{tok_total} of the port\'s found in ours')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], *(int(x) for x in sys.argv[3:]))
