# best.sh net : table with every pair, counts   (in /dev/shm: large)
N=${DATA:-build/net-only}; X=$N/texts.npz; W=$N/words.npz; D=/home/user/furigana-font/prototype/design/split_nets; T=/dev/shm/$1
RARE=0 $S/nn/bin/python $D/count_table.py $N/numbering.npz $S/shapes/$1.pt $T.pkl $X:tatoeba $X:wiki $X:cc $X:novels $X:newcc $X:newwiki $W:words $W:names $W:real $W:han | tail -1
.venv/bin/python gsub/rnn/answers.py count $T.pkl $T.counts.npz cc=$X:cc wiki=$X:wiki novels=$X:novels tatoeba=$X:tatoeba words=$W:words names=$W:names real=$W:real han=$W:han newcc=$X:newcc newwiki=$X:newwiki > /dev/null
