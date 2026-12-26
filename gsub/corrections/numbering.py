"""Characters and readings as numbers, for the network and its tables.

usage: numbering.py out.npz texts.jsonl[:first n lines] ...
  chars  characters, the most frequent first; the number of a character is its place + 2 (0 = nothing there, 1 = a character not listed)
  cand   for each character's number the numbers of its readings, the most frequent first; -1 = no more. A place in this row is a "slot"
  kana   kanji + reading, by the number of the reading
"""

import os
import sys
from collections import Counter

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # gsub/
from rules import BARE, load

SLOTS = 24  # readings of one kanji that the network can choose from

if __name__ == "__main__":
    out, *specs = sys.argv[1:]
    count, seen = Counter(), Counter()
    for spec in specs:
        path, _, many = spec.partition(":")
        for text, labels in load(path, int(many) if many else None):
            count.update(text)
            seen.update((c, r) for c, r in zip(text, labels) if r and r != BARE)
    chars = {c: n + 2 for n, (c, _) in enumerate(count.most_common(32000))}  # they are kept as 16-bit numbers
    cand, used, kana = np.full((len(chars) + 2, SLOTS), -1, np.int32), Counter(), []
    for (c, r), _ in seen.most_common():
        if used[c] < SLOTS and c in chars:
            cand[chars[c], used[c]] = len(kana)
            kana.append(c + r)
            used[c] += 1
    np.savez(out, cand=cand, kana=np.array(kana), chars=np.array(list(chars)))
    print(f"{len(chars)} characters, {len(kana)} readings of {len(used)} kanji")
