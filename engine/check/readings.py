"""What the checks share: reading JSON lines, and Mecari's readings as plain hiragana."""
import json
import re

KANJI = re.compile(r'[\u3005-\u3007\u4e00-\u9fff\uf900-\ufaff]')


def lines(path):
    # strict=False: shape_json and meter copy the line into the JSON as it is, tabs too.
    with open(path, encoding='utf-8') as f:
        return [json.loads(x, strict=False) for x in f if x.strip()]


def hira(p):
    return ''.join(c for c in p if '\u3041' <= c <= '\u3096')
