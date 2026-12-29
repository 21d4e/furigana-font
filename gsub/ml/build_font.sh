#!/bin/sh
# Builds a machine-learning font from the table of any model here.  usage: sh gsub/ml/build_font.sh [table] [out.ttf]
# Default: build/readings.pkl -> build/furigana-ml.ttf and .woff2. About 5 minutes. How to make a table: gsub/ml/README.md
# table: .pkl of the model adding (scores the font adds; with build/place-names.jsonl, made by gsub/data/place_names.py), or .json of the others (an answer for every pair of states)
set -e
cd "$(dirname "$0")/../.."
TABLE=${1:-build/readings.pkl}; OUT=${2:-build/furigana-ml.ttf}
PY=.venv/bin/python; T=build/taught; STEM=${OUT%.ttf}; BASE=build/SawarabiMincho-Regular.ttf
for f in "$TABLE" $BASE build/number_table.json $T/labelled.jsonl build/web.jsonl build/jmnedict.jsonl; do
  [ -s "$f" ] || { echo "missing: $f" >&2; exit 1; }
done
case $TABLE in
*.pkl)
  for f in build/place-names.jsonl build/words-all.jsonl build/new-cc.jsonl build/new-wikipedia.jsonl; do
    [ -s "$f" ] || { echo "missing: $f" >&2; exit 1; }
  done
  $PY -u gsub/ml/adding/whole_names.py "$TABLE" build/place-names.jsonl build/words-all.jsonl \
    $T/labelled.jsonl:130000,$T/wikipedia.jsonl,$T/cc.jsonl,$T/novel-taught.jsonl,build/new-cc.jsonl:60000,build/new-wikipedia.jsonl:53500 "$STEM-names.json"
  $PY gsub/ml/adding/make_font.py list "$TABLE" "$STEM-names.json" "$STEM-list.json"
  $PY -u gsub/ml/common/bare_font.py $BASE "$STEM-list.json" build/number_table.json "$STEM-bare.ttf"
  $PY -u gsub/ml/adding/make_font.py font "$TABLE" "$STEM-names.json" "$STEM-bare.ttf" "$STEM-plain.ttf"
  $PY gsub/ml/adding/check_font.py "$TABLE" "$STEM-names.json" "$STEM-plain.ttf" build/web.jsonl:3000 build/jmnedict.jsonl:6000 build/place-names.jsonl:6000
  ;;
*)
  $PY -u gsub/ml/common/bare_font.py $BASE "$TABLE" build/number_table.json "$STEM-bare.ttf"
  $PY -u gsub/rule-ml/correct.py "$STEM-bare.ttf" "$TABLE" "$STEM-plain.ttf"
  $PY gsub/rule-ml/check/check_corrections.py "$STEM-bare.ttf" "$STEM-plain.ttf" "$TABLE" build/web.jsonl:1000
  ;;
esac
$PY gsub/common/ruby_layout.py "$STEM-plain.ttf" "$OUT" $T/labelled.jsonl $T/wikipedia.jsonl $T/cc.jsonl $T/novel-taught.jsonl
