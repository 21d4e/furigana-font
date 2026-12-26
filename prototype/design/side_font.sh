#!/bin/sh
# The default font since 2026-12-26: the rules' font with the network's table on top.  usage (from prototype/):
#   sh design/side_font.sh name finished.pkl                                          about 4 minutes; finished.pkl: build/side/<name>.pkl of an earlier run
#   PY=python-with-torch PLACES=... sh design/side_font.sh name table.pkl counts.npz   chooses the answers anew
# B: the rules' font (build_font.sh's out.ttf without .ttf).
# table.pkl: side_gtable.py's; counts.npz: side_answers.py count's. Settings are those of docs/design-stateful.md, 55. T: the folder with the teaching texts.
set -e
n=$1; O=build/side; T=${T:-build/clean5}; B=${B:-build/clean5-novel}; PY=${PY:-python3}; P=.venv/bin/python; mkdir -p $O
W=cc=1,wiki=1,words=5,names=2,tatoeba=1,novels=1,newwords=0.5,newnames=0.3,han=5
if [ -z "$3" ]; then [ "$2" -ef $O/$n.pkl ] || cp "$2" $O/$n.pkl; else
PRIOR=3 BARE=0.25 HIDE_DOUBT=3 PER_KANJI=10 $PY design/side_answers.py write $2 $3 $W 0 1 $O/$n-loud.pkl
$PY design/side_quiet.py $O/$n-loud.pkl $O/$n.pkl ${PLACES:?name=places.npz:prefix of running text, for example "new.npz:cc new.npz:wiki"}
fi
$P -u design/side_layer.py $B-base.ttf $O/$n.pkl build/$n-base.ttf
$P -u design/side_check.py $B.ttf build/$n-base.ttf $O/$n.pkl build/web.jsonl:0:1000
$P -u design/ruby_layout.py build/$n-base.ttf build/$n.ttf $T/labelled.jsonl $T/wikipedia.jsonl $T/cc.jsonl $T/novel-taught.jsonl
