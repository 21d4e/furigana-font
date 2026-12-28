#!/bin/sh
# From a trained network of hard attention to a finished font.  usage: build_attend.sh pick.pt out-folder
# TREE: the tree of claude/gsub-rules with its build/ ; PLACES: the folder with numbering.npz, texts.npz, words.npz, dev.npz; NET: a Python with PyTorch
set -e
export ML=${ML:-$TREE/gsub/ml}
: "${TREE:?}" "${PLACES:?}" "${NET:?}"
O=$2; mkdir -p "$O"; PY=$TREE/.venv/bin/python; T=$TREE/build/taught
[ -s "$O/discrete.pkl" ] || $NET -u discrete.py "$PLACES" "$1" "$O/discrete.pkl" ${EPOCHS:-4} ${SHARE:-0.6}
[ -s "$O/tables.json" ] || $NET -u tables.py "$PLACES" "$O/discrete.pkl" "$O/tables"
$PY to_font.py order "$TREE/build/SawarabiMincho-Regular.ttf" "$O/tables.pkl" "$O/base.ttf"
$PY "$TREE/gsub/ml/bare_font.py" "$O/base.ttf" "$O/tables.json" "$TREE/build/number_table.json" "$O/bare.ttf"
$PY -u to_font.py attend "$O/bare.ttf" "$O/tables" "$O/plain.ttf"
$NET to_font.py check "$O/plain.ttf" "$O/tables.pkl" "$TREE/build/web.jsonl:1500"
$PY "$TREE/gsub/common/ruby_layout.py" "$O/plain.ttf" "$O/furigana-attend.ttf" "$T/labelled.jsonl" "$T/wikipedia.jsonl" "$T/cc.jsonl" "$T/novel-taught.jsonl"
