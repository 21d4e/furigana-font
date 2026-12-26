# the network that reads alone: 24 more rounds, then table, font and the same comparison
S=/tmp/claude-0/s/437494147947/scratchpad; cd $S/ruby-wt; O=$S/solo; L=$S/solo-long; mkdir -p $L; A=$O/a.npz; B=$O/b.npz; D=$O/dev.npz; N=$S/nn/bin/python; PY=.venv/bin/python; R=build/rules; T=build/taught
while pgrep -f "[m]ake30.sh" > /dev/null; do sleep 10; done
[ -s $L/net.pt ] || { START=$O/net.pt LR=0.005 THREADS=4 $N -u gsub/corrections/network.py build/net/numbering.npz $L/net.part 24 tatoeba=$A:tatoeba:400000 wiki=$A:wikipedia:700000 cc=$A:cc:600000 novels=$A:novels:400000 \
  newcc=$B:newcc:400000 newwiki=$B:newwiki:300000 words=$B:words:400000 names=$B:names:200000:0 real=$B:real:300000:0 han=$B:han:150000:0 -- cc=$D:cc wiki=$D:wiki tatoeba=$D:tatoeba words=$D:wordsdev && mv $L/net.part $L/net.pt; } || exit 1
sed "s#$O/net.pt#$L/net.pt#g; s#^S=.*#&#" $O/table.sh | sed 's#\$O/net.pt#$L/net.pt#g; s#\$O/contexts.npz#$L/contexts.npz#g; s#\$O/\$n#$L/$n#g' > $L/table.sh
export L; FILL=.6 ROW=1 MAXS=120 DOUBT=0 PROCS=3 sh $L/table.sh t || exit 1
$PY $O/base_font.py build/SawarabiMincho-Regular.ttf $L/t.json build/number_table.json $L/base.ttf && $PY gsub/correct.py $L/base.ttf $L/t.json $L/plain.ttf || exit 1
$PY gsub/check/check_corrections.py $L/base.ttf $L/plain.ttf $L/t.json build/web.jsonl:1000 | cut -c1-300 &
$PY gsub/ruby_layout.py $L/plain.ttf $R/solo-long.ttf $T/labelled.jsonl $T/wikipedia.jsonl $T/cc.jsonl $T/novel-taught.jsonl
wait
$PY gsub/check/compare_texts.py $R/net-20261226.ttf,$R/solo.ttf,$R/solo-long.ttf web=build/web.jsonl wikipedia=build/new-wikipedia.jsonl:53500 news=build/genre/news-sites.jsonl tatoeba=build/labelled.jsonl:130000 novels=build/genre/novels.jsonl &
$PY gsub/check/score_text.py $R/solo-long.ttf build/labelled.jsonl build/web build/genre/news-gsd | grep "against the corpus" &
( $PY gsub/check/names_check.py build/jmnedict-test.json:13000:26368 $R/solo.ttf $R/solo-long.ttf; $PY gsub/check/words_check.py build/check/words.jsonl $R/solo.ttf $R/solo-long.ttf | grep "ttf\|common" ) &
wait
for t in build/labelled.jsonl build/check/web.jsonl; do $PY gsub/check/wrap_check.py $R/solo-long.ttf $t | grep auto-phrase; done
$PY gsub/check/ruby_check.py $R/solo.ttf $R/solo-long.ttf build/labelled.jsonl build/web.jsonl | cut -c1-200
for i in 1 2 3; do node gsub/check/chromium_ab.js $R/furigana.ttf $R/solo-long.ttf build/check/lines.json | tail -1; done
ls -la $R/solo-long.ttf*
