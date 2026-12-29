#!/bin/sh
# Makes the table of corrections for a font of gsub/rule/build_font.sh.  usage: sh gsub/rule-ml/make_table.sh [font.ttf] [out.json]
# font.ttf: build/furigana.ttf; out.json: build/corrections.json. Inputs: gsub/data/README.md.
# The networks are those of the machine-learning font: run gsub/ml/common/networks.sh first. About 2 hours and 10 GB of memory, most of it for the
# rules of the font without the quarter. Every step keeps its result in build/rule-ml/; a step whose result is there is not done again. To start
# anew (new texts, new font), empty that folder. Needs PyTorch; PY_NET: a Python that has it, if .venv has not.
set -e
cd "$(dirname "$0")/../.."
FONT=${1:-build/furigana.ttf}; OUT=${2:-build/corrections.json}
export PROCS=${PROCS-2} PYTHONHASHSEED=0
PY=.venv/bin/python; NET=${PY_NET:-$PY}; C=gsub/rule-ml; T=build/taught; N=build/rule-ml; H=$N/held-out; M=build/ml
for f in "$FONT" $T/labelled.jsonl $T/wikipedia.jsonl $T/cc.jsonl $T/novel-taught.jsonl build/words-all.jsonl build/names-all.jsonl build/jmnedict.jsonl build/sudachi.jsonl \
         build/new-cc.jsonl build/new-wikipedia.jsonl build/number_table.json build/SawarabiMincho-Regular.ttf; do
  [ -s "$f" ] || { echo "missing: $f (see gsub/data/README.md)" >&2; exit 1; }
done
for f in $M/numbering.npz $M/texts.npz $M/words.npz $M/count.pt $M/transformer.pt build/more/00.jsonl.xz; do
  [ -s $f ] || { echo "missing: $f (run gsub/ml/common/networks.sh first)" >&2; exit 1; }
done
$NET -c "import torch" || { echo "PyTorch is missing: uv pip install --python .venv/bin/python torch" >&2; exit 1; }
mkdir -p $H

# a font that was not taught a quarter of the data shows how the rules err on what is new
[ -s $H/font.ttf.names.json ] || {
  $PY $C/hold_out.py $H tatoeba=$T/labelled.jsonl:130000 wiki=$T/wikipedia.jsonl cc=$T/cc.jsonl novels=$T/novel-taught.jsonl words=build/words-all.jsonl names=build/names-all.jsonl real=build/jmnedict.jsonl
  $PY -u gsub/rule/learn.py $H/rules.json $H/names.taught.jsonl $H/real.taught.jsonl $H/tatoeba.taught.jsonl $H/words.taught.jsonl $H/wiki.taught.jsonl $H/cc.taught.jsonl $H/novels.taught.jsonl
  $PY -u gsub/rule/make_font.py build/SawarabiMincho-Regular.ttf $H/rules.json build/number_table.json $H/font.ttf
}

# the places: what stands beside each kanji, its reading, and what the font shows there
[ -s $N/new.npz ] || $PY $C/places.py "$FONT" $M/numbering.npz $N/new.npz cc=build/new-cc.jsonl:0:60000 ccdev=build/new-cc.jsonl:60000 wiki=build/new-wikipedia.jsonl:0:53500 wikidev=build/new-wikipedia.jsonl:53500
[ -s $N/known.npz ] || {
  awk 'NR%4==1' build/words-all.jsonl > $N/words.jsonl
  cat build/names-all.jsonl build/jmnedict.jsonl | awk 'NR%10==1' > $N/names.jsonl
  awk 'NR%16==3' build/words-all.jsonl > $N/wordsdev.jsonl  # none of them is in words.jsonl
  # common words written in kanji only; every eighth word is kept for gsub/check/check_font.sh
  awk 'NR%8!=1' build/sudachi.jsonl | $PY -c "import json, sys; sys.path.insert(0, 'gsub/common'); from rules import is_han; [print(l, end='') for l in sys.stdin for d in [json.loads(l)] if d.get('kind') == 'common' and d['same'] and all(map(is_han, d['t']))]" > $N/han.jsonl
  $PY $C/places.py "$FONT" $M/numbering.npz $N/known.npz words=$N/words.jsonl names=$N/names.jsonl wordsdev=$N/wordsdev.jsonl han=$N/han.jsonl
}
[ -s $N/unseen.npz ] || {
  cat $H/names.unseen.jsonl $H/real.unseen.jsonl > $N/newnames.jsonl
  $PY $C/places.py $H/font.ttf $M/numbering.npz $N/unseen.npz tatoeba=$H/tatoeba.unseen.jsonl novels=$H/novels.unseen.jsonl newwords=$H/words.unseen.jsonl newnames=$N/newnames.jsonl
}

for f in build/more/*.jsonl.xz; do # the sentences nobody has checked
  i=$(basename $f .jsonl.xz); [ -s $N/q$i.npz ] && continue
  $PY $C/places.py "$FONT" $M/numbering.npz $N/part.npz more=$f
  $PY $C/squeeze.py $N/part.npz:more $N/q$i.part.npz
  rm $N/part.npz; mv $N/q$i.part.npz $N/q$i.npz
done
more() { for f in $N/q*.npz; do i=$(basename $f .npz); i=${i#q}; echo more${i#0}=$f; done; }

# the states, from the mean of the networks' scores. ROW: fewer contexts than in the machine-learning font, for here the rules read most places
X=$M/texts.npz; W=$M/words.npz
[ -s $N/states.pkl ] || ROW=5 $NET gsub/ml/count-transformer/to_table.py $M/numbering.npz $M/count.pt,$M/transformer.pt $N/states.pkl $X:tatoeba $X:wiki $X:cc $X:novels $X:newcc $X:newwiki $W:words $W:names $W:real $W:han

# the answers
[ -s $N/counts.npz ] || $PY $C/answers.py count $N/states.pkl $N/counts.npz cc=$N/new.npz:cc wiki=$N/new.npz:wiki words=$N/known.npz:words names=$N/known.npz:names tatoeba=$N/unseen.npz:tatoeba \
  novels=$N/unseen.npz:novels newwords=$N/unseen.npz:newwords newnames=$N/unseen.npz:newnames han=$N/known.npz:han $(more)
$PY $C/answers.py write $N/states.pkl $N/counts.npz "$OUT" running=$N/new.npz:cc running=$N/new.npz:wiki cc=$N/new.npz:ccdev wiki=$N/new.npz:wikidev words=$N/known.npz:wordsdev
