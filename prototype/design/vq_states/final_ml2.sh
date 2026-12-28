# the machine-learning font with the chosen settings; ctxall.npz is of final_ml.sh
S=/tmp/claude-0/s/437494147947/scratchpad; cd $S/ruby-wt; export GSUB=$PWD/gsub PYTHONHASHSEED=0 PROCS=1; V=/dev/shm/v10; O=/dev/shm/vq; X=$V/n/texts.npz; Q=/home/user/furigana-font/prototype/design/vq_states; N=$S/nn/bin/python; n=vq-g
NET=3 START=more SMOOTH=20 $N $Q/fit.py $O/ctx.pkl $O/ctxall.npz $O/$n.npz
$N $Q/lab.py table $O/ctx.pkl $O/ctxall.npz $O/$n.npz $O/curf
LONE=0.85 $N gsub/ml/finish.py $O/curf.pkl $O/curf.npz $V/$n.json running=$X:newcc cc=$V/ans/new.npz:ccdev; echo "table $(date +%T)"
until grep -q "^n30" $O/net.log; do sleep 2; done
bash $V/mlfont.sh $n; bash $V/checks.sh $V/gn-d.ttf $V/$n.ttf $n
