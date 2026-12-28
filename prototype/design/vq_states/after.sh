# after the joint training: its networks and codes as a table, scored like the others; then the candidate font
S=/tmp/claude-0/s/437494147947/scratchpad; O=/dev/shm/vq
while pgrep -f "vq.py train" > /dev/null || pgrep -f "mtry.sh f-" > /dev/null; do sleep 3; done
cd $S/ruby-wt; export GSUB=$PWD/gsub PYTHONHASHSEED=0 PROCS=3; V=/dev/shm/v10; X=$V/n/texts.npz; W=$V/n/words.npz; E=$V/ans/new.npz; Q=/home/user/furigana-font/prototype/design/vq_states; N=$S/nn/bin/python
bash $O/final_ml.sh > $O/final_ml.log 2>&1; echo "font done $(date +%T)"
$N $Q/lab.py contexts $V/n/numbering.npz $O/a/count.pt,$O/a/transformer.pt $O/actx.pkl $X:tatoeba $X:wiki $X:cc $X:novels $E:cc $E:wiki $W:words $W:names $W:real $W:han
$N $Q/lab.py count $O/actx.pkl $O/actx.npz tatoeba=$X:tatoeba wiki=$X:wiki cc=$X:cc novels=$X:novels newcc=$E:cc newwiki=$E:wiki words=$W:words names=$W:names real=$W:real han=$W:han $(i=0; for f in $V/q/*.npz; do echo more$i=$f; i=$((i+1)); done) | tail -1
$N $Q/vq.py states $O/actx.pkl $O/a/codes.npz $O/a-codes.npz
export CTX=$O/actx; bash $O/score.sh $O/a-codes.npz a-codes; bash $O/score.sh now a-now; PROCS=2 bash $O/try.sh a-fit NET=0.3; tail -1 $O/tries.log; echo "after done $(date +%T)"
