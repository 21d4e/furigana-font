# fine.sh net name VAR=value... : table and counts
net=$1; n=$2; shift 2; N=${DATA:-build/net-only}; X=$N/texts.npz; W=$N/words.npz; D=/home/user/furigana-font/prototype/design/split_nets
env "$@" $S/nn/bin/python $D/count_table.py $N/numbering.npz $S/shapes/$net.pt $S/shapes/$n.pkl $X:tatoeba $X:wiki $X:cc $X:novels $X:newcc $X:newwiki $W:words $W:names $W:real $W:han | tail -1
.venv/bin/python gsub/rnn/answers.py count $S/shapes/$n.pkl $S/shapes/$n.counts.npz cc=$X:cc wiki=$X:wiki novels=$X:novels tatoeba=$X:tatoeba words=$W:words names=$W:names real=$W:real han=$W:han newcc=$X:newcc newwiki=$X:newwiki > /dev/null
