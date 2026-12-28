# score.sh states name: the finished table, scored on the data set's checked answers
S=/tmp/claude-0/s/437494147947/scratchpad; cd $S/ruby-wt; export GSUB=$PWD/gsub PYTHONHASHSEED=0; V=/dev/shm/v10; O=/dev/shm/vq; E=$V/ans/new.npz; N=$S/nn/bin/python; C=${CTX:-$O/ctx}; cur=$O/cur${SLOT:-0}
$N /home/user/furigana-font/prototype/design/vq_states/lab.py table $C.pkl $C.npz $1 $cur > $O/$2.out && $N gsub/ml/finish.py $cur.pkl $cur.npz $O/$2.json running=$E:cc cc=$E:ccdev wiki=$E:wikidev >> $O/$2.out 2>&1; echo "== $2"; cut -c1-160 $O/$2.out
