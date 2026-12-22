#!/bin/sh
# The default font: sentences + common words, then names on top.  usage (from prototype/): sh design/build_font.sh [out.ttf]
# Takes about 8 minutes and 12 GB of memory. How to make the inputs: README.md, "GSUB 版のフォント". NAMES= sh design/build_font.sh leaves the names out.
set -e
OUT=${1:-build/furigana.ttf}
NAMES=${NAMES-build/names.jsonl}
for f in build/SawarabiMincho-Regular.ttf build/labelled.jsonl build/words-jc.jsonl build/number_table.json $NAMES; do
  [ -s "$f" ] || { echo "missing: $f (see README.md)" >&2; exit 1; }
done
export NAMES BOTH_VIEWS=1 DISPATCH=40 GUARD=10,0.9 NUMBER_TABLE=build/number_table.json
exec .venv/bin/python -u design/build_combined.py build/SawarabiMincho-Regular.ttf "$OUT" 1 build/labelled.jsonl build/labelled.jsonl build/words-jc.jsonl
