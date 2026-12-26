#!/bin/sh
# The rules' font (the default font is this one with a network's table on top: side_font.sh): sentences (Tatoeba, Wikipedia, web pages, old novels; doubtful readings checked) + common words, then names on top.  usage (from prototype/): sh design/build_font.sh [out.ttf]
# Takes about 70 minutes and 7 GB of memory (PROCS=4 is faster but needs more than 16 GB). How to make the inputs: README.md, "GSUB 版のフォント". NAMES= sh design/build_font.sh leaves the names out, WIKI= all sentences but Tatoeba's; TAUGHT: the folder of the sentences.
set -e
OUT=${1:-build/furigana.ttf}
NAMES=${NAMES-build/names-all.jsonl}
TAUGHT=${TAUGHT-build/clean5}  # after three rounds of review
WIKI=${WIKI-"$TAUGHT/wikipedia.jsonl $TAUGHT/cc.jsonl $TAUGHT/novel-taught.jsonl"}
TALK=${TALK-$TAUGHT/labelled.jsonl}  # Tatoeba
export PROCS=${PROCS-2}
REAL_NAMES=${REAL_NAMES-build/jmnedict.jsonl}  # names with their dictionary readings: where they are often misread, no ruby
for f in build/SawarabiMincho-Regular.ttf $TALK build/words-all.jsonl build/number_table.json $NAMES $WIKI $REAL_NAMES; do
  [ -s "$f" ] || { echo "missing: $f (see README.md)" >&2; exit 1; }
done
export NAMES REAL_NAMES BOTH_VIEWS=1 DISPATCH=40 GUARD=10,0.9 NUMBER_TABLE=build/number_table.json
BASE=${OUT%.ttf}-base.ttf  # every kanji + reading one glyph; ruby_layout.py then sets the ruby
.venv/bin/python -u design/build_combined.py build/SawarabiMincho-Regular.ttf "$BASE" 1 "$TALK" "$TALK" build/words-all.jsonl $WIKI
.venv/bin/python design/ruby_layout.py "$BASE" "$OUT" "$TALK" $WIKI
