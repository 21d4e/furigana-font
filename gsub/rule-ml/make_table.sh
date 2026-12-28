#!/bin/sh
# Makes the table of corrections for a font of gsub/rule/build_font.sh.  usage: sh gsub/rule-ml/make_table.sh [font.ttf] [out.json]
# font.ttf: build/furigana.ttf; out.json: build/corrections.json. Inputs: those of the font, and the four files of gsub/rule-ml/README.md.
# About 3 hours and 7 GB of memory. Every step keeps its result in build/rule-ml/; a step whose result is there is not done again. To start anew
# (new texts, new font), empty that folder. Needs PyTorch; PY_NET: a Python that has it, if .venv has not.
set -e
cd "$(dirname "$0")/../.."
FONT=${1:-build/furigana.ttf}; OUT=${2:-build/corrections.json}
export PROCS=${PROCS-2} PYTHONHASHSEED=0
PY=.venv/bin/python; NET=${PY_NET:-$PY}; C=gsub/rule-ml; T=build/taught; N=build/rule-ml; H=$N/held-out
for f in "$FONT" $T/labelled.jsonl $T/wikipedia.jsonl $T/cc.jsonl $T/novel-taught.jsonl build/words-all.jsonl build/names-all.jsonl build/jmnedict.jsonl build/sudachi.jsonl \
         build/new-cc.jsonl build/new-wikipedia.jsonl build/number_table.json build/SawarabiMincho-Regular.ttf; do
  [ -s "$f" ] || { echo "missing: $f (see gsub/rule-ml/README.md)" >&2; exit 1; }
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
[ -s $N/numbering.npz ] || $PY $C/numbering.py $N/numbering.npz $T/labelled.jsonl:130000 $T/wikipedia.jsonl $T/cc.jsonl $T/novel-taught.jsonl build/words-all.jsonl build/names-all.jsonl
[ -s $N/new.npz ] || $PY $C/places.py "$FONT" $N/numbering.npz $N/new.npz cc=build/new-cc.jsonl:0:60000 ccdev=build/new-cc.jsonl:60000 wiki=build/new-wikipedia.jsonl:0:53500 wikidev=build/new-wikipedia.jsonl:53500
[ -s $N/known.npz ] || {
  awk 'NR%4==1' build/words-all.jsonl > $N/words.jsonl
  cat build/names-all.jsonl build/jmnedict.jsonl | awk 'NR%10==1' > $N/names.jsonl
  awk 'NR%16==3' build/words-all.jsonl > $N/wordsdev.jsonl  # none of them is in words.jsonl
  # common words written in kanji only; every eighth word is kept for gsub/check/check_font.sh
  awk 'NR%8!=1' build/sudachi.jsonl | $PY -c "import json, sys; sys.path.insert(0, 'gsub/common'); from rules import is_han; [print(l, end='') for l in sys.stdin for d in [json.loads(l)] if d.get('kind') == 'common' and d['same'] and all(map(is_han, d['t']))]" > $N/han.jsonl
  $PY $C/places.py "$FONT" $N/numbering.npz $N/known.npz words=$N/words.jsonl names=$N/names.jsonl wordsdev=$N/wordsdev.jsonl han=$N/han.jsonl
}
[ -s $N/unseen.npz ] || {
  cat $H/names.unseen.jsonl $H/real.unseen.jsonl > $N/newnames.jsonl
  $PY $C/places.py $H/font.ttf $N/numbering.npz $N/unseen.npz tatoeba=$H/tatoeba.unseen.jsonl novels=$H/novels.unseen.jsonl newwords=$H/words.unseen.jsonl newnames=$N/newnames.jsonl
}

# what stands beside the kanji of the texts the font was taught: more contexts for the table. How the font reads them says nothing, so nobody learns from it
[ -s $N/taught.npz ] || $PY $C/places.py "$FONT" $N/numbering.npz $N/taught.npz tatoeba=$T/labelled.jsonl:0:130000 wiki=$T/wikipedia.jsonl cc=$T/cc.jsonl novels=$T/novel-taught.jsonl

# the network: places to learn from in an epoch. Names are only ever seen whole (view 0)
[ -s $N/net.pt ] || {
  $NET -u $C/network.py $N/numbering.npz $N/net.part ${EPOCHS:-12} cc=$N/new.npz:cc:600000 wiki=$N/new.npz:wiki:400000 tatoeba=$N/unseen.npz:tatoeba:200000 novels=$N/unseen.npz:novels:400000 \
    words=$N/known.npz:words:150000 names=$N/known.npz:names:150000:0 newwords=$N/unseen.npz:newwords:100000 newnames=$N/unseen.npz:newnames:150000:0 \
    -- cc=$N/new.npz:ccdev wiki=$N/new.npz:wikidev words=$N/known.npz:wordsdev
  mv $N/net.part $N/net.pt
}

# the table
[ -s $N/contexts.npz ] || $NET $C/contexts.py $N/numbering.npz $N/net.pt $N/contexts.npz seen=$N/new.npz:cc seen=$N/new.npz:wiki seen=$N/known.npz:words seen=$N/known.npz:names seen=$N/unseen.npz:novels \
  new=$N/unseen.npz:tatoeba new=$N/unseen.npz:newwords new=$N/unseen.npz:newnames new=$N/taught.npz:tatoeba new=$N/taught.npz:wiki new=$N/taught.npz:cc new=$N/taught.npz:novels
[ -s $N/table.pkl ] || $NET $C/table.py $N/numbering.npz $N/net.pt $N/contexts.npz $N/table.pkl
[ -s $N/counts.npz ] || $PY $C/answers.py count $N/table.pkl $N/counts.npz cc=$N/new.npz:cc wiki=$N/new.npz:wiki words=$N/known.npz:words names=$N/known.npz:names tatoeba=$N/unseen.npz:tatoeba \
  novels=$N/unseen.npz:novels newwords=$N/unseen.npz:newwords newnames=$N/unseen.npz:newnames han=$N/known.npz:han
$PY $C/answers.py write $N/table.pkl $N/counts.npz "$OUT" running=$N/new.npz:cc running=$N/new.npz:wiki cc=$N/new.npz:ccdev wiki=$N/new.npz:wikidev words=$N/known.npz:wordsdev
