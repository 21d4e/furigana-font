#!/bin/sh
# Makes the table of the machine-learning font.  usage: sh gsub/ml/make_table.sh [out.json]        (default: build/readings.json)
# Inputs: gsub/data/README.md. About 5 hours on four processor cores and 10 GB of memory, most of it for the training. Every step keeps its result in
# build/ml/; a step whose result is there is not done again. To start anew, empty that folder. Needs PyTorch; PY_NET: a Python that has it, if .venv has not.
set -e
cd "$(dirname "$0")/../.."
OUT=${1:-build/readings.json}
export PROCS=${PROCS-2} PYTHONHASHSEED=0 ALONE=1
PY=.venv/bin/python; NET=${PY_NET:-$PY}; C=gsub/rule-ml; T=build/taught; N=build/ml; BASE=build/SawarabiMincho-Regular.ttf
for f in $BASE $T/labelled.jsonl $T/wikipedia.jsonl $T/cc.jsonl $T/novel-taught.jsonl build/words-all.jsonl build/names-all.jsonl build/jmnedict.jsonl build/sudachi.jsonl \
         build/new-cc.jsonl build/new-wikipedia.jsonl; do
  [ -s "$f" ] || { echo "missing: $f (see gsub/data/README.md)" >&2; exit 1; }
done
[ -s build/more/03.jsonl.xz ] || { echo "missing: build/more/ (gsub/data/more_sentences.sh)" >&2; exit 1; }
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

# the sentences nobody has checked: four parts to train with, all of them to count
for f in build/more/*.jsonl.xz; do
  i=$(basename $f .jsonl.xz); k=${i#0}; [ -s $N/q$i.npz ] && continue
  $PY $C/places.py $BASE $N/numbering.npz $N/part.npz more$k=$f
  $PY $C/squeeze.py $N/part.npz:more$k $N/q$i.part.npz
  if [ $k -lt 4 ]; then mv $N/part.npz $N/more$k.npz; else rm $N/part.npz; fi
  mv $N/q$i.part.npz $N/q$i.npz
done
more() { for f in $N/q*.npz; do i=$(basename $f .npz); i=${i#q}; echo more${i#0}=$f; done; }

# the two networks. *.pt.keep: the state after every epoch; a stopped training goes on from there
X=$N/texts.npz; W=$N/words.npz; O=gsub/ml
for k in count transformer; do [ -s $N/$k.pt ] || $NET -u $O/train.py $N $k $N/$k.pt; done

# the table, from the mean of their scores
[ -s $N/table.pkl ] || $NET $O/to_table.py $N/numbering.npz $N/count.pt,$N/transformer.pt $N/table.pkl $X:tatoeba $X:wiki $X:cc $X:novels $X:newcc $X:newwiki $W:words $W:names $W:real $W:han
[ -s $N/counts.npz ] || $PY $C/answers.py count $N/table.pkl $N/counts.npz cc=$X:cc wiki=$X:wiki novels=$X:novels tatoeba=$X:tatoeba words=$W:words names=$W:names real=$W:real han=$W:han newcc=$X:newcc newwiki=$X:newwiki $(more)
$PY $O/finish.py $N/table.pkl $N/counts.npz "$OUT" running=$X:newcc cc=$N/dev.npz:cc wiki=$N/dev.npz:wiki tatoeba=$N/dev.npz:tatoeba
