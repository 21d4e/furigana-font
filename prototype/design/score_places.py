"""Place names, each written alone, in finished fonts.  usage: score_places.py place-names-test.json font.ttf ...      (from prototype/; CODE as in score_words.py)
right / wrong / a kanji without ruby, %, of up to 2,000 names of each kind; ヶ and ケ may be read が, か or け."""

import json
import random
import sys
from collections import Counter

from score_words import canon, is_han, reader, said

names = json.load(open(sys.argv[1], encoding="utf-8"))
for kind in ("city", "town", "address", "new", "address, new"):
    some = [(t, {canon(g) for g in gold}) for t, gold, k in names if k == kind and any(map(is_han, t))]
    random.Random(4).shuffle(some)
    print(f"== {kind} ({len(some[:2000])})")
    for path in sys.argv[2:]:
        shape, c = reader(path)[0], Counter()
        for t, gold in some[:2000]:
            rs, n = shape(t), len(t)
            views = {said("".join(k if x in "ヶケ" else x for x in t), rs, 0, n) for k in "がかけ"}
            c["bare" if None in views else "right" if views & gold else "wrong"] += 1
        print(f"  {path.rsplit('/', 1)[-1][:-4]:18} " + " / ".join(f"{100 * c[k] / c.total():.1f}" for k in ("right", "wrong", "bare")))
