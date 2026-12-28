# the joint training's networks and codes as a table, scored like the others; meanwhile more smoothing for the learnt states
S=/tmp/claude-0/s/437494147947/scratchpad; O=/dev/shm/vq
cd $S/ruby-wt; export GSUB=$PWD/gsub PYTHONHASHSEED=0 PROCS=2; V=/dev/shm/v10; X=$V/n/texts.npz; W=$V/n/words.npz; E=$V/ans/new.npz; Q=/home/user/furigana-font/prototype/design/vq_states; N=$S/nn/bin/python
(PROCS=1 bash $O/try.sh s5 NET=0.3 START=more SMOOTH=5; PROCS=1 bash $O/try.sh s20 NET=0.3 START=more SMOOTH=20) &
$N $Q/lab.py contexts $V/n/numbering.npz $O/a/count.pt,$O/a/transformer.pt $O/actx.pkl $X:tatoeba $X:wiki $X:cc $X:novels $E:cc $E:wiki $W:words $W:names $W:real $W:han
$N $Q/lab.py count $O/actx.pkl $O/actx.npz tatoeba=$X:tatoeba wiki=$X:wiki cc=$X:cc novels=$X:novels newcc=$E:cc newwiki=$E:wiki words=$W:words names=$W:names real=$W:real han=$W:han $(i=0; for f in $V/q/*.npz; do echo more$i=$f; i=$((i+1)); done) | tail -1
$N $Q/vq.py states $O/actx.pkl $O/a/codes.npz $O/a-codes.npz
CTX=$O/actx SLOT=a bash $O/score.sh $O/a-codes.npz a-codes; CTX=$O/actx SLOT=a bash $O/score.sh now a-now; CTX=$O/actx bash $O/try.sh a-fit NET=0.3 START=more SMOOTH=5; wait; tail -3 $O/tries.log; echo "after done $(date +%T)"
