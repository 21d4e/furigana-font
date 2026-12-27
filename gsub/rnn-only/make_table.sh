#!/bin/sh
# Makes the table of the network-only font.  usage: sh gsub/rnn-only/make_table.sh [out.json]        (default: build/readings.json)
# Inputs: gsub/rnn-only/README.md. About 2.5 hours and 8 GB of memory, most of it for the training (EPOCHS=32, BATCH=4096). Every step keeps its result in
# build/net-only/; a step whose result is there is not done again. To start anew, empty that folder. Needs PyTorch; PY_NET: a Python that has it, if .venv has not.
set -e
cd "$(dirname "$0")/../.."
OUT=${1:-build/readings.json}
export PROCS=${PROCS-2} PYTHONHASHSEED=0 ALONE=1
PY=.venv/bin/python; NET=${PY_NET:-$PY}; C=gsub/rnn; T=build/taught; N=build/net-only; BASE=build/SawarabiMincho-Regular.ttf
for f in $BASE $T/labelled.jsonl $T/wikipedia.jsonl $T/cc.jsonl $T/novel-taught.jsonl build/words-all.jsonl build/names-all.jsonl build/jmnedict.jsonl build/sudachi.jsonl \
         build/new-cc.jsonl build/new-wikipedia.jsonl; do
  [ -s "$f" ] || { echo "missing: $f (see gsub/rnn-only/README.md)" >&2; exit 1; }
done
$NET -c "import torch" || { echo "PyTorch is missing: uv pip install --python .venv/bin/python torch" >&2; exit 1; }
mkdir -p $N

# the places: what stands beside each kanji, and its reading
[ -s $N/numbering.npz ] || $PY $C/numbering.py $N/numbering.npz $T/labelled.jsonl:130000 $T/wikipedia.jsonl $T/cc.jsonl $T/novel-taught.jsonl build/words-all.jsonl build/names-all.jsonl
[ -s $N/texts.npz ] || $PY $C/places.py $BASE $N/numbering.npz $N/texts.npz tatoeba=$T/labelled.jsonl:0:130000 wiki=$T/wikipedia.jsonl cc=$T/cc.jsonl novels=$T/novel-taught.jsonl \
  newcc=build/new-cc.jsonl:0:60000 newwiki=build/new-wikipedia.jsonl:0:53500
[ -s $N/words.npz ] || {
  # common words written in kanji only; every eighth word is kept for gsub/check/check_font.sh
  awk 'NR%8!=1' build/sudachi.jsonl | $PY -c "import json, sys; sys.path.insert(0, 'gsub/common'); from rules import is_han; [print(l, end='') for l in sys.stdin for d in [json.loads(l)] if d.get('kind') == 'common' and d['same'] and all(map(is_han, d['t']))]" > $N/han.jsonl
  $PY $C/places.py $BASE $N/numbering.npz $N/words.npz words=build/words-all.jsonl names=build/names-all.jsonl real=build/jmnedict.jsonl han=$N/han.jsonl
}
[ -s $N/dev.npz ] || $PY $C/places.py $BASE $N/numbering.npz $N/dev.npz cc=build/new-cc.jsonl:60000 wiki=build/new-wikipedia.jsonl:53500 tatoeba=$T/labelled.jsonl:130000:135000

# the network: places to learn from in an epoch. Names are only ever seen whole (view 0)
X=$N/texts.npz; W=$N/words.npz; DEV="cc=$N/dev.npz:cc wiki=$N/dev.npz:wiki tatoeba=$N/dev.npz:tatoeba"
# keep.pt: the state after every epoch; a stopped training goes on from there
[ -s $N/net.pt ] || {
  export BATCH=${BATCH:-4096} KEEP=${KEEP:-$N/keep.pt}
  $NET -u $C/network.py $N/numbering.npz $N/net.part ${EPOCHS:-32} tatoeba=$X:tatoeba:400000 wiki=$X:wiki:700000 cc=$X:cc:600000 novels=$X:novels:400000 newcc=$X:newcc:400000 newwiki=$X:newwiki:300000 \
    words=$W:words:400000 names=$W:names:200000:0 real=$W:real:300000:0 han=$W:han:150000:0 -- $DEV
  mv $N/net.part $N/net.pt; rm -f "$KEEP"
}

# the table
[ -s $N/contexts.npz ] || $NET $C/contexts.py $N/numbering.npz $N/net.pt $N/contexts.npz seen=$X:tatoeba seen=$X:wiki seen=$X:cc seen=$X:novels seen=$X:newcc seen=$X:newwiki seen=$W:words seen=$W:names seen=$W:real seen=$W:han
[ -s $N/table.pkl ] || $NET $C/table.py $N/numbering.npz $N/net.pt $N/contexts.npz $N/table.pkl
[ -s $N/counts.npz ] || $PY $C/answers.py count $N/table.pkl $N/counts.npz cc=$X:cc wiki=$X:wiki novels=$X:novels tatoeba=$X:tatoeba words=$W:words names=$W:names real=$W:real han=$W:han newcc=$X:newcc newwiki=$X:newwiki
$PY $C/answers.py write $N/table.pkl $N/counts.npz "$OUT" running=$X:newcc $DEV
