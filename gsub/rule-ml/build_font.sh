#!/bin/sh
# Adds the table of corrections to a font of gsub/rule/build_font.sh.  usage: sh gsub/rule-ml/build_font.sh [rules.ttf] [corrections.json] [out.ttf]
# Default: build/furigana.ttf + build/corrections.json -> build/furigana-rule-ml.ttf and .woff2. About 4 minutes. Reads rules-plain.ttf, which
# gsub/rule/build_font.sh leaves beside its font. How to make the table: gsub/rule-ml/README.md
set -e
cd "$(dirname "$0")/../.."
RULES=${1:-build/furigana.ttf}; TABLE=${2:-build/corrections.json}; OUT=${3:-build/furigana-rule-ml.ttf}
PY=.venv/bin/python; T=build/taught; PLAIN=${RULES%.ttf}-plain.ttf; STEM=${OUT%.ttf}
for f in "$RULES" "$PLAIN" "$TABLE" $T/labelled.jsonl build/web.jsonl; do
  [ -s "$f" ] || { echo "missing: $f" >&2; exit 1; }
done
$PY -u gsub/rule-ml/correct.py "$PLAIN" "$TABLE" "$STEM-plain.ttf"
$PY gsub/rule-ml/check/check_corrections.py "$PLAIN" "$STEM-plain.ttf" "$TABLE" build/web.jsonl:1000
$PY gsub/common/ruby_layout.py "$STEM-plain.ttf" "$OUT" $T/labelled.jsonl $T/wikipedia.jsonl $T/cc.jsonl $T/novel-taught.jsonl
