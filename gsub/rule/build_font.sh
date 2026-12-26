#!/bin/sh
# Builds the GSUB font.  usage: sh gsub/rule/build_font.sh [out.ttf]        (default: build/furigana.ttf; also writes out.ttf.woff2)
# About 70 minutes and 7 GB of memory with PROCS=2; more processes are faster but need more memory. How to make the inputs: gsub/data/README.md
set -e
cd "$(dirname "$0")/../.."
OUT=${1:-build/furigana.ttf}
export PROCS=${PROCS-2} PYTHONHASHSEED=0
PY=.venv/bin/python
BASE=build/SawarabiMincho-Regular.ttf
T=build/taught                          # sentences with readings, doubtful ones checked
TALK=$T/labelled.jsonl                  # Tatoeba; must come first
MORE="$T/wikipedia.jsonl $T/cc.jsonl $T/novel-taught.jsonl"
WORDS=build/words-all.jsonl             # common words of the dictionaries
NAMES=build/names-all.jsonl             # names of places and people from the same dictionaries
REAL_NAMES=build/jmnedict.jsonl         # names with the readings people have
NUMBERS=build/number_table.json
for f in $BASE $TALK $MORE $WORDS $NAMES $REAL_NAMES $NUMBERS; do
  [ -s "$f" ] || { echo "missing: $f (see gsub/data/README.md)" >&2; exit 1; }
done
STEM=${OUT%.ttf}
$PY -u gsub/rule/learn.py "$STEM-rules.json" $NAMES $REAL_NAMES $TALK $WORDS $MORE
$PY -u gsub/rule/make_font.py $BASE "$STEM-rules.json" $NUMBERS "$STEM-plain.ttf"
$PY gsub/common/ruby_layout.py "$STEM-plain.ttf" "$OUT" $TALK $MORE
