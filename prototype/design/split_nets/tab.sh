# tab.sh table.pkl name : counts, answers and scores of a table
N=${DATA:-build/net-only}; X=$N/texts.npz; W=$N/words.npz; DEV="cc=$N/dev.npz:cc wiki=$N/dev.npz:wiki tatoeba=$N/dev.npz:tatoeba"; O=$S/shapes/$2
.venv/bin/python gsub/rnn/answers.py count $1 $O.counts.npz cc=$X:cc wiki=$X:wiki novels=$X:novels tatoeba=$X:tatoeba words=$W:words names=$W:names real=$W:real han=$W:han newcc=$X:newcc newwiki=$X:newwiki > /dev/null
.venv/bin/python gsub/rnn/answers.py write $1 $O.counts.npz $O.json running=$X:newcc $DEV
