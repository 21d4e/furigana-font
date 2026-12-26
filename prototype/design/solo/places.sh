S=/tmp/claude-0/s/437494147947/scratchpad; cd $S/ruby-wt; export PROCS=2; T=build/taught; B=build/SawarabiMincho-Regular.ttf; N=build/net/numbering.npz; O=$S/solo; PY=.venv/bin/python
$PY $O/plain_places.py $B $N $O/a.npz tatoeba=$T/labelled.jsonl:0:130000 wikipedia=$T/wikipedia.jsonl cc=$T/cc.jsonl novels=$T/novel-taught.jsonl &&
$PY $O/plain_places.py $B $N $O/b.npz words=build/words-all.jsonl names=build/names-all.jsonl real=build/jmnedict.jsonl han=build/net/han.jsonl newcc=build/new-cc.jsonl:0:60000 newwiki=build/new-wikipedia.jsonl:0:53500 &&
$PY $O/plain_places.py $B $N $O/dev.npz cc=build/new-cc.jsonl:60000 wiki=build/new-wikipedia.jsonl:53500 tatoeba=$T/labelled.jsonl:130000:135000 wordsdev=build/net/wordsdev.jsonl
echo "exit $?"
