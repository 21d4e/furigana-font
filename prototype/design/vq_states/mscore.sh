# mscore.sh states name: the mixed font's table (as m11) on the data set's checked answers
S=/tmp/claude-0/s/437494147947/scratchpad; cd $S/ruby-wt; export GSUB=$PWD/gsub PYTHONHASHSEED=0; V=/dev/shm/v10; O=/dev/shm/vq; N=$S/nn/bin/python; cur=$O/mcur${SLOT:-0}
$N /home/user/furigana-font/prototype/design/vq_states/lab.py table $O/mctx.pkl $O/mctx.npz $1 $cur | tee $O/$2.log
$N - $cur <<'PY'
import sys, numpy as np
z = np.load(sys.argv[1] + ".npz"); more = {k: z[k] for k in z.files if k.startswith("more")}
np.savez(sys.argv[1] + "-c.npz", **{k: z[k] for k in z.files if k not in more}); np.savez(sys.argv[1] + "-m.npz", **more)
PY
bash $V/w.sh new $cur.pkl $cur-c.npz $cur-m.npz:1 $2 WEIGH=words=20,han=20,novels=10,newwords=2,cc=5,wiki=5,tatoeba=5
