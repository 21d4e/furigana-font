# mscore.sh states name: the mixed font's table (gsub/rule-ml/answers.py) on the data set's checked answers
S=/tmp/claude-0/s/437494147947/scratchpad; cd $S/ruby-wt; export GSUB=$PWD/gsub PYTHONHASHSEED=0; V=/dev/shm/v10; O=/dev/shm/vq; N=$S/nn/bin/python; cur=$O/mcur${SLOT:-0}; E=$V/ans/new.npz
$N /home/user/furigana-font/prototype/design/vq_states/lab.py table $O/${MCTX:-mctx}.pkl $O/${MCTX:-mctx}.npz $1 $cur | tee $O/$2.log
$N gsub/rule-ml/answers.py write $cur.pkl $cur.npz $O/$2.json running=$E:cc running=$E:wiki cc=$E:ccdev wiki=$E:wikidev words=$V/known.npz:wordsdev > $O/$2.out 2>&1; $N /dev/shm/more/loss.py $O/$2.out
