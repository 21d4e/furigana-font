#!/bin/sh
# The font with numbered readings, the helper's table, the bookmarklet and the userscript.
# usage: sh gsub/helper/build.sh [font.ttf]        (default: build/furigana-corrected.ttf; writes build/helper/)
# About 5 minutes and 4 GB of memory. Build the table again whenever the font changes: the numbers belong to one font.
set -e
cd "$(dirname "$0")/../.."
FONT=${1:-build/furigana-corrected.ttf}
NAME="Furigana Trial"
PY=.venv/bin/python
O=build/helper
T=build/taught
for f in "$FONT" "$FONT.names.json" $T/cc.jsonl $T/wikipedia.jsonl $T/novel-taught.jsonl $T/labelled.jsonl; do
  [ -s "$f" ] || { echo "missing: $f (see gsub/helper/README.md)" >&2; exit 1; }
done
mkdir -p $O
$PY gsub/helper/number_font.py "$FONT" $O/FuriganaTrial.ttf "$NAME"
$PY gsub/helper/pairs.py $O/FuriganaTrial.ttf $O/pairs.json $T/cc.jsonl $T/wikipedia.jsonl $T/novel-taught.jsonl $T/labelled.jsonl:130000
$PY gsub/helper/pack.py $O/pairs.json "$NAME" $O
