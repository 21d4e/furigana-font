#!/bin/sh
# Net first: the network's table gives every reading, rules only the exceptions.  usage: sh build.sh tree out-folder
# tree: a checkout of claude/gsub-rules with gsub.patch, where gsub/rnn-only/make_table.sh has run (build/net-only/: table.pkl, counts.npz, *.npz). PY_NET: a Python with numpy.
# BARE is .33 for the table AND for the exceptions: with a table written at the usual .25 the font hides far more (design-stateful.md, 62).
set -e
HERE=$(cd "$(dirname "$0")" && pwd); A=$(cd "$2" && pwd); cd "$1"; N=build/net-only; PY=.venv/bin/python; NET=${PY_NET:-$PY}
export ALONE=1 PYTHONHASHSEED=0 BARE=0.33 OMP_NUM_THREADS=1 TABLE=$A/table.json JSON=$A/net-first.json
$PY gsub/rnn/answers.py write $N/table.pkl $N/counts.npz "$TABLE" running=$N/texts.npz:newcc cc=$N/dev.npz:cc
OUT=$A/base.npz $NET "$HERE/base.py"
$NET "$HERE/except.py" "$A/base.npz" 0.4 0.72 0.5
rm "$A/base.npz"
[ -n "$ONLY_JSON" ] || sh gsub/rnn-only/build_font.sh "$JSON" "$A/net-first.ttf"
