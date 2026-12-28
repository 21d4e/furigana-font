# final_mix.sh settings of fit.py...: the mixed font: the whole data set counted (the trial held a tenth back), table, font, checks. After q2.sh
S=/tmp/claude-0/s/437494147947/scratchpad; cd $S/ruby-wt; export GSUB=$PWD/gsub PYTHONHASHSEED=0 PROCS=2; V=/dev/shm/v10; O=/dev/shm/vq; Q=/home/user/furigana-font/prototype/design/vq_states; N=$S/nn/bin/python; P=.venv/bin/python; T=/dev/shm/clean10; E=$V/new.npz; n=vq-m; M=mctx2
[ -s $O/mall.npz ] || ALONE= $N $Q/lab.py count $O/$M.pkl $O/mall.npz cc=$E:cc wiki=$E:wiki words=$V/known.npz:words names=$V/known.npz:names tatoeba=$V/unseen.npz:tatoeba novels=$V/unseen.npz:novels newwords=$V/unseen.npz:newwords newnames=$V/unseen.npz:newnames han=$V/known.npz:han $(i=0; for f in $V/q/*.npz; do echo more$i=$f; i=$((i+1)); done) | tail -1
env WEIGH=words=20,han=20,novels=10,newwords=2,newnames=0.3,names=2,cc=5,wiki=5,tatoeba=5 "$@" $N $Q/fit.py $O/$M.pkl $O/mall.npz $O/$n.npz
$N $Q/lab.py table $O/$M.pkl $O/mall.npz $O/$n.npz $O/curm
$N gsub/rule-ml/answers.py write $O/curm.pkl $O/curm.npz $V/$n.json running=$E:cc running=$E:wiki cc=$V/ans/new.npz:ccdev > $V/$n.out 2>&1; cat $V/$n.out; echo "table $(date +%T)"
$P -u gsub/rule-ml/correct.py $V/rules-plain.ttf $V/$n.json $V/$n-plain.ttf
$P gsub/rule-ml/check/check_corrections.py $V/rules-plain.ttf $V/$n-plain.ttf $V/$n.json build/web.jsonl:1000
$P gsub/common/ruby_layout.py $V/$n-plain.ttf $V/$n.ttf $T/labelled.jsonl $T/wikipedia.jsonl $T/cc.jsonl $T/novel-taught.jsonl; echo "font $(date +%T)"
bash $V/checks.sh $V/m11.ttf $V/$n.ttf $n
