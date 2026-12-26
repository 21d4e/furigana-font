#!/bin/sh
# Builds the network-only font from its table.  usage: sh gsub/rnn-only/build_font.sh [table.json] [out.ttf]
# Default: build/readings.json -> build/furigana-rnn-only.ttf and .woff2. About 4 minutes. How to make the table: gsub/rnn-only/README.md
set -e
cd "$(dirname "$0")/../.."
TABLE=${1:-build/readings.json}; OUT=${2:-build/furigana-rnn-only.ttf}
PY=.venv/bin/python; T=build/taught; STEM=${OUT%.ttf}; BASE=build/SawarabiMincho-Regular.ttf
for f in "$TABLE" $BASE build/number_table.json $T/labelled.jsonl build/web.jsonl; do
  [ -s "$f" ] || { echo "missing: $f" >&2; exit 1; }
done
$PY -u gsub/rnn-only/bare_font.py $BASE "$TABLE" build/number_table.json "$STEM-bare.ttf"
$PY -u gsub/rnn/correct.py "$STEM-bare.ttf" "$TABLE" "$STEM-plain.ttf"
$PY gsub/rnn/check/check_corrections.py "$STEM-bare.ttf" "$STEM-plain.ttf" "$TABLE" build/web.jsonl:1000
$PY gsub/common/ruby_layout.py "$STEM-plain.ttf" "$OUT" $T/labelled.jsonl $T/wikipedia.jsonl $T/cc.jsonl $T/novel-taught.jsonl
