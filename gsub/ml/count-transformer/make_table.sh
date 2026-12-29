#!/bin/sh
# Makes the table of the model count-transformer.  usage: sh gsub/ml/count-transformer/make_table.sh [out.json]   (default: build/readings-count-transformer.json)
# About 10 minutes once the networks are there (gsub/ml/common/networks.sh, which this runs first, takes hours). Results of the steps: build/ml/count-transformer/
set -e
cd "$(dirname "$0")/../../.."
OUT=${1:-build/readings-count-transformer.json}
export PROCS=${PROCS-2} PYTHONHASHSEED=0 ALONE=1
PY=.venv/bin/python; NET=${PY_NET:-$PY}; N=build/ml; X=$N/texts.npz; W=$N/words.npz; O=$N/count-transformer
sh gsub/ml/common/networks.sh
mkdir -p $O

counted="tatoeba=$X:tatoeba wiki=$X:wiki cc=$X:cc novels=$X:novels newcc=$X:newcc newwiki=$X:newwiki words=$W:words names=$W:names real=$W:real han=$W:han"
for f in $N/q*.npz; do i=$(basename $f .npz); i=${i#q}; counted="$counted more${i#0}=$f"; done

[ -s $O/table.pkl ] || $NET gsub/ml/count-transformer/to_table.py $N/numbering.npz $N/count.pt,$N/transformer.pt $O/table.pkl $X:tatoeba $X:wiki $X:cc $X:novels $X:newcc $X:newwiki $W:words $W:names $W:real $W:han
[ -s $O/counts.npz ] || $PY gsub/rule-ml/answers.py count $O/table.pkl $O/counts.npz $counted
$PY gsub/ml/common/finish.py $O/table.pkl $O/counts.npz "$OUT" running=$X:newcc cc=$N/dev.npz:cc wiki=$N/dev.npz:wiki tatoeba=$N/dev.npz:tatoeba
