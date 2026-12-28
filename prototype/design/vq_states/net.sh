# net.sh name settings of fit.py...: learnt on the held-out counts, then sentences and (other than the final) names in one line
S=/tmp/claude-0/s/437494147947/scratchpad; cd $S/ruby-wt; export GSUB=$PWD/gsub PYTHONHASHSEED=0 PROCS=1; V=/dev/shm/v10; O=/dev/shm/vq; E=$V/ans/new.npz; N=$S/nn/bin/python; P=.venv/bin/python; Q=/home/user/furigana-font/prototype/design/vq_states; n=$1; shift
env "$@" $N $Q/fit.py $O/ctx.pkl $O/ctx.npz $O/$n.npz > $O/$n.fit
$N $Q/lab.py table $O/ctx.pkl $O/ctx.npz $O/$n.npz $O/cur$n > /dev/null
env "$@" $N gsub/ml/finish.py $O/cur$n.pkl $O/cur$n.npz $O/$n.json running=$E:cc cc=$E:ccdev wiki=$E:wikidev > $O/$n.out 2>&1
$P -u gsub/ml/bare_font.py build/SawarabiMincho-Regular.ttf $O/$n.json build/number_table.json $O/$n-bare.ttf > /dev/null && $P -u gsub/rule-ml/correct.py $O/$n-bare.ttf $O/$n.json $O/$n-plain.ttf > /dev/null
$P gsub/check/names_check.py build/jmnedict-test.json:0:13000 $O/$n-plain.ttf > $O/$n.names 2>&1
echo "$n $* | $(sed -n 1p $O/$n.out) | $(tail -1 $O/$n.out) | $(tail -1 $O/$n.names)" >> $O/net.log
