#!/bin/sh
# The mixed font with the states of the counting network and the Transformer.  usage: trial.sh main-checkout ml-folder mixed-places out
# main-checkout: main (gsub/rule-ml, gsub/ml), with build/rules/furigana-plain.ttf and build/clean3 (teaching texts)
# ml-folder: build/net-only of gsub/ml/make_table.sh, with numbering.npz, texts.npz, words.npz, count.pt, transformer.pt
# mixed-places: build/net of gsub/rule-ml/make_table.sh, with numbering.npz, new.npz, known.npz, unseen.npz
# About 12 minutes and 5 GB per font. NET: a Python with PyTorch
set -e
Q=$(cd "$(dirname "$0")" && pwd); cd "$1"; N=$2; B=$3; O=$4; P=.venv/bin/python; NET=${NET:-python3}
export GSUB=$PWD/gsub PYTHONHASHSEED=0; mkdir -p "$O"
for x in new known unseen; do $P $Q/translate.py $B/numbering.npz $N/numbering.npz $B/$x.npz $O/$x.npz; done
X=$N/texts.npz; W=$N/words.npz
font() { # name ROW settings...: ROW is what a new state must earn; larger = fewer contexts, to_table.py has 1
  n=$1; row=$2; shift 2
  $NET -c "import sys; sys.path[:0] = ['gsub/ml', 'gsub/rule-ml', 'gsub/common']; import to_table as t; t.ROW = $row; t.main(*sys.argv[1:])" \
    $N/numbering.npz $N/count.pt,$N/transformer.pt $O/$n.pkl $X:tatoeba $X:wiki $X:cc $X:novels $X:newcc $X:newwiki $W:words $W:names $W:real $W:han
  $P gsub/rule-ml/answers.py count $O/$n.pkl $O/$n.npz cc=$O/new.npz:cc wiki=$O/new.npz:wiki words=$O/known.npz:words names=$O/known.npz:names \
    tatoeba=$O/unseen.npz:tatoeba novels=$O/unseen.npz:novels newwords=$O/unseen.npz:newwords newnames=$O/unseen.npz:newnames han=$O/known.npz:han
  env "$@" $P $Q/answers2.py $O/$n.pkl $O/$n.npz $O/$n.json running=$O/new.npz:cc running=$O/new.npz:wiki cc=$O/new.npz:ccdev wiki=$O/new.npz:wikidev words=$O/known.npz:wordsdev
  $P -u gsub/rule-ml/correct.py build/rules/furigana-plain.ttf $O/$n.json $O/$n-plain.ttf
  $P gsub/rule-ml/check/check_corrections.py build/rules/furigana-plain.ttf $O/$n-plain.ttf $O/$n.json build/web.jsonl:1000
  $P gsub/common/ruby_layout.py $O/$n-plain.ttf $O/$n.ttf build/clean3/labelled.jsonl build/clean3/wikipedia.jsonl build/clean3/cc.jsonl build/clean3/novel-taught.jsonl
}
font small 5 CARE=0.1 FILL=0.75 MEND=0.85 DOUBT=2 # g1 in section 71
font large 1 CARE=0.1 FILL=0.75 MEND=0.85 DOUBT=2 # g4
