# the machine-learning font with learnt states: all of the data set counted (the trial held a tenth back), table, font, checks
S=/tmp/claude-0/s/437494147947/scratchpad; cd $S/ruby-wt; export GSUB=$PWD/gsub PYTHONHASHSEED=0 PROCS=2; V=/dev/shm/v10; O=/dev/shm/vq; X=$V/n/texts.npz; W=$V/n/words.npz; Q=/home/user/furigana-font/prototype/design/vq_states; N=$S/nn/bin/python; n=vq-f
$N $Q/lab.py count $O/ctx.pkl $O/ctxall.npz tatoeba=$X:tatoeba wiki=$X:wiki cc=$X:cc novels=$X:novels newcc=$X:newcc newwiki=$X:newwiki words=$W:words names=$W:names real=$W:real han=$W:han $(i=0; for f in $V/q/*.npz; do echo more$i=$f; i=$((i+1)); done) | tail -1
NET=0.3 START=more SMOOTH=20 $N $Q/fit.py $O/ctx.pkl $O/ctxall.npz $O/$n.npz
$N $Q/lab.py table $O/ctx.pkl $O/ctxall.npz $O/$n.npz $O/curf
$N gsub/ml/finish.py $O/curf.pkl $O/curf.npz $V/$n.json running=$X:newcc cc=$V/ans/new.npz:ccdev; echo "table $(date +%T)"
bash $V/mlfont.sh $n; bash $V/checks.sh $V/gn-d.ttf $V/$n.ttf $n
