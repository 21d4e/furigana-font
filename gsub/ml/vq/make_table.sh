#!/bin/sh
# Makes the table of the model vq.  usage: sh gsub/ml/vq/make_table.sh [out.json]        (default: build/readings-vq.json)
# About 7 minutes once the networks are there (gsub/ml/common/networks.sh, which this runs first, takes hours). Results of the steps: build/ml/vq/
set -e
cd "$(dirname "$0")/../../.."
OUT=${1:-build/readings-vq.json}
export PROCS=${PROCS-2} PYTHONHASHSEED=0 ALONE=1
PY=.venv/bin/python; NET=${PY_NET:-$PY}; N=build/ml; X=$N/texts.npz; W=$N/words.npz; O=$N/vq
sh gsub/ml/common/networks.sh
mkdir -p $O

counted="tatoeba=$X:tatoeba wiki=$X:wiki cc=$X:cc novels=$X:novels newcc=$X:newcc newwiki=$X:newwiki words=$W:words names=$W:names real=$W:real han=$W:han"
for f in $N/q*.npz; do i=$(basename $f .npz); i=${i#q}; counted="$counted more${i#0}=$f"; done

[ -s $O/contexts.pkl ] || $NET gsub/ml/vq/states.py contexts $N/numbering.npz $N/count.pt,$N/transformer.pt $O/contexts.pkl $X:tatoeba $X:wiki $X:cc $X:novels $X:newcc $X:newwiki $W:words $W:names $W:real $W:han
[ -s $O/counts.npz ] || $NET gsub/ml/vq/states.py count $O/contexts.pkl $O/counts.npz $counted
[ -s $O/states.npz ] || PROCS=1 $NET gsub/ml/vq/fit.py $O/contexts.pkl $O/counts.npz $O/states.npz # one process: it needs much memory
[ -s $O/table.pkl ] || $NET gsub/ml/vq/states.py table $O/contexts.pkl $O/counts.npz $O/states.npz $O/table
# LONE: how sure the networks must be of a pair of states never met. Stricter than in count-transformer, or unknown names are read wrong more often
LONE=0.85 $PY gsub/ml/common/finish.py $O/table.pkl $O/table.npz "$OUT" running=$X:newcc cc=$N/dev.npz:cc wiki=$N/dev.npz:wiki tatoeba=$N/dev.npz:tatoeba
