"""Learn the rules of the font from text with readings.

usage: learn.py rules.json names.jsonl real_names.jsonl sentences.jsonl words.jsonl [more.jsonl ...]

Sentences first (of the first file only the first 130,000 lines: the rest are for testing), then words and other texts. Steps:
  1. learn     rules from every text, whole and as Chromium cuts it (views.py), with how sure each is of text it has not seen (crossfit.py)
  2. hide      a rule that is right less often than HIDE shows the kanji without ruby; words we do know get rules of their own back
  3. complete  known compounds that show ruby on some kanji only (complete.py)
  4. names     names.jsonl, taught on top without touching what ordinary text gets (names.py)
  5. doubt     real_names.jsonl: readings that names prove wrong are hidden (doubt.py); then step 3 once more
  6. show      the kanji of ALWAYS (rules.py) get back every reading that was hidden
"""

import json
import sys
import time

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/common")
from complete import complete
from crossfit import confirm, crossfit, scorer
from doubt import doubt, reliance, widen
from names import teach
from rules import ALWAYS, BARE, SENTENCES, is_han, load
from views import views

HIDE = 0.75  # least score of a rule whose reading is shown: how often it is right in text it has not seen
GUARD = (10, 0.9)  # rules.py, learn_kanji


def put(table, added):
    for (kanji, rule), reading in added.items():
        table[kanji][1][rule] = reading


def known_compounds(train, table):
    """teach known compounds the readings they lack, then let sentences decide how each is read"""
    more = complete(views(train), table)
    put(table, more)
    # a dictionary word cut at its kana (巻き寿司 ずし) must not outvote how sentences read the compound
    spoken = [d for d in train if d[0] and d[0][-1] in "。！？!?．."]
    rest = [d for d in train if not (d[0] and d[0][-1] in "。！？!?．.")]
    seen = views(spoken)
    firm = complete(seen + views(rest), table, least=3, purity=0.7, sentences=range(len(seen)))
    put(table, firm)
    print(f"known compounds completed: {len(more)} rules; read as sentences do: {len(firm)} rules", flush=True)


def show(table, model):
    """the kanji of ALWAYS: a hidden rule says again what it was learnt to say; one that only ever hid goes, and a shorter one speaks"""
    for kanji in ALWAYS:
        if kanji in table and kanji in model:
            (default, rules), (default_was, was) = table[kanji], model[kanji]
            kept = {k: was.get(k, BARE) if r == BARE else r for k, r in rules.items()}
            table[kanji] = [default_was if default == BARE else default, {k: r for k, r in kept.items() if r != BARE}]


def main(out, names_path, real_path, first, *more):
    t0 = time.time()
    train = load(first, SENTENCES) + [s for p in more for s in load(p)]

    model, inside, own, like = crossfit(train, GUARD)
    sure = scorer(inside, own, like)
    hidden = lambda key: sure(key) < HIDE  # noqa: E731
    known = confirm(views(train), model, hidden)
    see = lambda kanji, rule, r: BARE if r != "~" and hidden((kanji, rule)) else r  # noqa: E731
    table = {k: [see(k, None, d), {rule: see(k, rule, r) for rule, r in rules.items()}] for k, (d, rules) in model.items()}
    for (kanji, rule), reading in known.items():  # behind the others: the order of the rules numbers the glyphs of a kanji
        table[kanji][1].pop(rule, None)
        table[kanji][1][rule] = reading
    print(f"known words brought back: {len(known)} rules")
    print(f"hidden: {sum(r == BARE for _, rules in table.values() for r in rules.values())} rules, {sum(d == BARE for d, _ in table.values())} defaults")
    known_compounds(train, table)

    named = views(load(names_path))
    for t, _ in named:
        for c in filter(is_han, t):
            table.setdefault(c, [BARE, {}])
    taught = teach(views(train), named, table)
    put(table, taught)
    print(f"names: {len(taught)} rules")

    real, ordinary = load(real_path), views(train) + named
    beside, done = doubt(ordinary, real, table, (0.75, 2, 0.75, 2))
    put(table, beside)
    careful, doubted = widen(table, reliance(real, table), 0.5)
    returned = confirm(ordinary, careful, doubted.__contains__)
    put(careful, dict.fromkeys(doubted, BARE))
    put(careful, returned)
    print(f"real names: beside one kanji {dict(done)}; {len(doubted)} wide readings doubted, {len(returned)} rules bring known words back")
    del real, ordinary
    known_compounds(train, careful)  # 流行, 包丁: common words the correction hid
    show(careful, model)

    with open(out, "w", encoding="utf-8") as f:  # {kanji: [default, [[template, left, right, reading], ...]]}
        json.dump({k: [d, [[t, a, b, r] for (t, (a, b)), r in rules.items()]] for k, (d, rules) in careful.items()}, f, ensure_ascii=False)
    print(f"learned {sum(len(rules) for _, rules in careful.values())} rules for {len(careful)} kanji from {len(train)} sentences and words in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main(*sys.argv[1:])
