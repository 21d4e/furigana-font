#!/bin/sh
# Makes the scores and exceptions of the model adding.  usage: sh gsub/ml/adding/make_table.sh [out.pkl]   (default: build/readings.pkl)
# About 20 minutes once the networks are there (gsub/ml/common/networks.sh, which this runs first, takes hours).
# Results of the steps: build/ml/adding/; a step whose result is there is not done again
set -e
cd "$(dirname "$0")/../../.."
OUT=${1:-build/readings.pkl}
export PROCS=${PROCS-2} PYTHONHASHSEED=0 ALONE=1
PY=.venv/bin/python; NET=${PY_NET:-$PY}; N=build/ml; X=$N/texts.npz; W=$N/words.npz; O=$N/adding; HERE=gsub/ml/adding; NETS=$N/count.pt,$N/transformer.pt
sh gsub/ml/common/networks.sh
mkdir -p $O

[ -s $O/contexts.pkl ] || $NET $HERE/number_contexts.py $N/numbering.npz $NETS $O/contexts.pkl $O/numbers.npz $X:tatoeba $X:wiki $X:cc $X:novels $X:newcc $X:newwiki $W:words $W:names $W:real $W:han

count() { [ -s $O/$1.npz ] || { $PY $HERE/count.py $O/contexts.pkl $O/$1.part.npz $2 && mv $O/$1.part.npz $O/$1.npz; }; }
count c-texts "tatoeba=$X:tatoeba wiki=$X:wiki cc=$X:cc novels=$X:novels newcc=$X:newcc newwiki=$X:newwiki"
count c-words "words=$W:words names=$W:names real=$W:real han=$W:han"
C=$O/c-texts.npz,$O/c-words.npz
for f in $N/q[0-9][0-9].npz; do i=$(basename $f .npz); i=${i#q}; count c-more$i "more${i#0}=$f"; C=$C,$O/c-more$i.npz; done

[ -s $O/scores.npz ] || $NET -u $HERE/learn.py $O/contexts.pkl $O/numbers.npz $C $O/scores.npz 14
[ -s $O/refined.npz ] || $NET -u $HERE/refine.py $O/contexts.pkl $C $O/scores.npz $N/numbering.npz $NETS $O/refined.npz 5 \
  $X:tatoeba=3 $X:wiki=3 $X:cc=3 $X:novels=3 $X:newcc=3 $X:newwiki=3 $W:words=5 $W:names=1 $W:real=0.5 $W:han=5 $N/q00.npz=1 $N/q01.npz=1 $N/q02.npz=1 $N/q03.npz=1
[ -s $O/whole.npz ] || $NET $HERE/whole_numbers.py $N/numbering.npz $O/contexts.pkl $O/numbers.npz $O/refined.npz $O/whole.npz 12 3
$PY $HERE/exceptions.py $O/contexts.pkl $C $O/whole.npz "$OUT" 1
