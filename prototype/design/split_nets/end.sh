# end.sh net name tag VAR=value... : finish and score
net=$1; n=$2; t=$3; shift 3; N=${DATA:-build/net-only}; X=$N/texts.npz; D=/home/user/furigana-font/prototype/design/split_nets
{ echo "== $n $t $*"; env "$@" .venv/bin/python $D/finish.py $S/shapes/$n.pkl $S/shapes/$n.counts.npz $S/shapes/$n-$t.json running=$X:newcc cc=$N/dev.npz:cc wiki=$N/dev.npz:wiki tatoeba=$N/dev.npz:tatoeba | sed 's/wrong 0.00%, bare 100.00% -> //' | paste -sd'|' | sed 's/, whole line: / /g;s/, Chromium: / C /g;s/wrong //g;s/, bare / /g'
$S/nn/bin/python $D/table_unseen.py $S/shapes/$net.pt $S/shapes/$n.pkl $S/shapes/$n-$t.json | sed 's/network.*table/table/'; } > $S/shapes/$n-$t.txt 2>&1; cat $S/shapes/$n-$t.txt
