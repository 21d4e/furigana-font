#!/bin/sh
# About 1.3 million more sentences to learn from, from the same two sources as before.  usage: more.sh main-checkout prototype jamdict.db out
# out: a folder with 8 GB of room (the text is not kept in this repository). out/have.txt: every sentence already taught or used for testing, one a line
# main-checkout: main with its build/ (analyzer, labelled.jsonl, web.txt, wiki.txt). prototype: this one, for the reviewed corrections
set -e
R=$1; Q=$2; DB=$3; D=$4; PY=$R/.venv/bin/python; mkdir -p $D/raw $D/t $D/a $D/b; cd $R
for s in 04 07 10 13; do # wiki40b
  curl -sSf -o $D/raw/wiki-train.tfrecord-$s https://storage.googleapis.com/tfds-data/datasets/wiki40b/ja/1.3.0/wiki40b-train.tfrecord-000$s-of-00016
  $PY gsub/data/wiki_text.py $D/raw/wiki-train.tfrecord-$s 110000 $D/t/w$s build/web build/wiki $D/have
done
for k in 0 1; do # ABEJA CC JA: two slices of 24 MB from each of its 19 files, at other places than before
  for i in $(seq 0 18); do from=$((k * 11000000000 + i * 137000000 + 1300000000)); curl -sSf -r $from-$((from + 23999999)) -o $D/raw/cc-$k-$i https://abeja-cc-ja.s3.ap-northeast-1.amazonaws.com/common_crawl_$i.jsonl; done
  $PY gsub/data/wiki_text.py $(ls $D/raw/cc-$k-* | paste -sd,) 600000 $D/t/c$k build/web build/wiki $D/have
done
cat $D/t/c0.txt $D/t/c1.txt $D/t/w*.txt | awk '!seen[$0]++' > $D/all.txt
split -n l/4 -d -a 1 $D/all.txt $D/more
part() {
  p=$D/more$1; mv $p $p.txt
  $PY -c "import json, sys; [print(json.dumps({'t': l.rstrip('\n'), 'g': []}, ensure_ascii=False)) for l in sys.stdin]" < $p.txt > $p.gold.jsonl
  $R/analyzer/target/release/mecari-cli $R/build/analyzer-model.bin $p.txt > $p.rs.jsonl
  $PY $R/gsub/data/other_text.py label $R/build/labelled.jsonl $DB $p
  cd $Q # what a person decided in the first two reviews; the later ones are about single places
  $PY design/review_apply.py $DB build/doubtful.json build/review.json design/review_answers.json $p.jsonl=$D/a/more$1.jsonl
  $PY design/review2_apply.py $DB build/review2.json design/review2_answers.json build/suspects.json $D/a/more$1.jsonl=$D/b/more$1.jsonl
}
for i in 0 1 2 3; do (part $i) & done; wait
