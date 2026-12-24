#!/bin/sh
# The default font: sentences (Tatoeba, Wikipedia) + common words, then names on top.  usage (from prototype/): sh design/build_font.sh [out.ttf]
# Takes about 30 minutes and 12 GB of memory; PROCS=2 (default 4) needs less and takes longer. How to make the inputs: README.md, "GSUB 版のフォント". NAMES= sh design/build_font.sh leaves the names out, WIKI= the Wikipedia sentences.
set -e
OUT=${1:-build/furigana.ttf}
NAMES=${NAMES-build/names-all.jsonl}
WIKI=${WIKI-build/wikipedia.jsonl}
REAL_NAMES=${REAL_NAMES-build/jmnedict.jsonl}  # names with their dictionary readings: where they are often misread, no ruby
for f in build/SawarabiMincho-Regular.ttf build/labelled.jsonl build/words-all.jsonl build/number_table.json $NAMES $WIKI $REAL_NAMES; do
  [ -s "$f" ] || { echo "missing: $f (see README.md)" >&2; exit 1; }
done
export NAMES REAL_NAMES BOTH_VIEWS=1 DISPATCH=40 GUARD=10,0.9 NUMBER_TABLE=build/number_table.json
BASE=${OUT%.ttf}-base.ttf  # every kanji + reading one glyph; ruby_layout.py then sets the ruby
.venv/bin/python -u design/build_combined.py build/SawarabiMincho-Regular.ttf "$BASE" 1 build/labelled.jsonl build/labelled.jsonl build/words-all.jsonl $WIKI
.venv/bin/python design/ruby_layout.py "$BASE" "$OUT" build/labelled.jsonl $WIKI
