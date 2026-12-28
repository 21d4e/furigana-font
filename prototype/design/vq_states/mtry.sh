# mtry.sh name settings...: the mixed font: fit and score
S=/tmp/claude-0/s/437494147947/scratchpad; cd $S/ruby-wt; export GSUB=$PWD/gsub PYTHONHASHSEED=0 PROCS=${PROCS:-1}; O=/dev/shm/vq; n=$1; shift
env WEIGH=words=20,han=20,novels=10,newwords=2,newnames=0.3,names=2,cc=5,wiki=5,tatoeba=5 "$@" $S/nn/bin/python /home/user/furigana-font/prototype/design/vq_states/fit.py $O/${MCTX:-mctx}.pkl $O/${MCTX:-mctx}.npz $O/$n.npz > $O/$n.fit && r=$(SLOT=$n bash $O/mscore.sh $O/$n.npz $n); echo "$n $* | $(cat $O/$n.fit) | $r" >> $O/mtries.log
