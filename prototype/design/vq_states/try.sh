# try.sh name settings...: fit and score
S=/tmp/claude-0/s/437494147947/scratchpad; cd $S/ruby-wt; export GSUB=$PWD/gsub PYTHONHASHSEED=0 PROCS=${PROCS:-1}; O=/dev/shm/vq; C=${CTX:-$O/ctx}; n=$1; shift
env "$@" $S/nn/bin/python /home/user/furigana-font/prototype/design/vq_states/fit.py $C.pkl $C.npz $O/$n.npz > $O/$n.fit && SLOT=$n bash $O/score.sh $O/$n.npz $n > /dev/null; echo "$n $* | $(cat $O/$n.fit) | $(sed -n 2p $O/$n.out) | $(tail -1 $O/$n.out)" >> $O/tries.log
