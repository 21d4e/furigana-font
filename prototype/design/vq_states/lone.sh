# lone.sh name settings: the candidate's table with other thresholds; sentences on the held-out answers, names on those not used for the final numbers
S=/tmp/claude-0/s/437494147947/scratchpad; cd $S/ruby-wt; export GSUB=$PWD/gsub PYTHONHASHSEED=0; V=/dev/shm/v10; O=/dev/shm/vq; E=$V/ans/new.npz; N=$S/nn/bin/python; P=.venv/bin/python; n=$1; shift
env "$@" $N gsub/ml/finish.py $O/held.pkl $O/held.npz $O/$n-h.json running=$E:cc cc=$E:ccdev wiki=$E:wikidev > $O/$n.out 2>&1
env "$@" $N gsub/ml/finish.py $O/curf.pkl $O/curf.npz $O/$n.json running=$V/n/texts.npz:newcc cc=$E:ccdev > $O/$n-all.out 2>&1
$P -u gsub/ml/bare_font.py build/SawarabiMincho-Regular.ttf $O/$n.json build/number_table.json $O/$n-bare.ttf > /dev/null && $P -u gsub/rule-ml/correct.py $O/$n-bare.ttf $O/$n.json $O/$n-plain.ttf > /dev/null
$P gsub/check/names_check.py build/jmnedict-test.json:0:13000 $O/$n-plain.ttf > $O/$n.names 2>&1
echo "$n $* | $(sed -n 1p $O/$n.out) | $(tail -1 $O/$n.out) | $(tail -1 $O/$n.names)" >> $O/lone.log
