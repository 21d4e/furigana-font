#!/bin/sh
# About 2.7 million more sentences, from the same sources as before (wiki40b, ABEJA CC JA): only Mecari has read them, and the corrections made in
# the checked sentences are carried over.  usage: sh gsub/data/more_sentences.sh jamdict.db      -> build/more/00.jsonl.xz ... 12.jsonl.xz
# Needs everything of gsub/data/README.md up to step 6. Downloads 5.5 GB, 1.4 GB at a time; about 2 hours and 10 GB of memory. Optional:
# build/keep-out.txt, sentences that must not be taken, one a line. SHARDS, ROUNDS, PARTS: less of it, to try the steps.
set -e
cd "$(dirname "$0")/../.."
DB=$1; O=build/more; W=$O/work; PY=.venv/bin/python; R=gsub/data/review; mkdir -p $W
export PYTHONHASHSEED=0
for f in "$DB" build/labelled.jsonl build/web.txt build/wiki.txt build/sudachi.jsonl build/doubtful.json build/review.json build/round1/labelled.jsonl build/taught/labelled.jsonl; do
  [ -s "$f" ] || { echo "missing: $f (see gsub/data/README.md)" >&2; exit 1; }
done

# every sentence that is taught already or used for testing
[ -s $W/have.txt ] || {
  $PY -c "import json, sys; [print(json.loads(l)['t']) for p in sys.argv[1:] for l in open(p, encoding='utf-8')]" build/labelled.jsonl build/taught/*.jsonl build/new-*.jsonl build/genre/*[a-z].jsonl > $W/have.part
  [ ! -e build/keep-out.txt ] || cat build/keep-out.txt >> $W/have.part
  mv $W/have.part $W/have.txt
}
for s in ${SHARDS-02 04 05 07 08 10 11 13 14 15}; do
  [ -s $W/w$s.txt ] && continue
  curl -sSfL --retry 3 -o $W/wiki-train.tfrecord-$s https://storage.googleapis.com/tfds-data/datasets/wiki40b/ja/1.3.0/wiki40b-train.tfrecord-000$s-of-00016
  $PY gsub/data/wiki_text.py $W/wiki-train.tfrecord-$s 250000 $W/w$s build/web build/wiki $W/have
  rm $W/wiki-train.tfrecord-$s $W/w$s.gold.jsonl
done
for k in ${ROUNDS-0 1 2 3 4 5}; do # a slice of 36 MB from each of the 19 files, every round at other places
  [ -s $W/c$k.txt ] && continue
  for i in $(seq 0 18); do from=$((k * 9000000000 + i * 211000000 + 5100000000)); curl -sSf --retry 3 -r $from-$((from + 35999999)) -o $W/cc-$k-$i https://abeja-cc-ja.s3.ap-northeast-1.amazonaws.com/common_crawl_$i.jsonl; done
  $PY gsub/data/wiki_text.py "$(ls $W/cc-$k-* | paste -sd,)" 900000 $W/c$k build/web build/wiki $W/have
  rm $W/cc-$k-* $W/c$k.gold.jsonl
done

# mixed, without repeats, in parts
$PY - $W ${PARTS-13} <<'END'
import glob, random, re, sys
folder, parts = sys.argv[1], int(sys.argv[2])
kept = {}
for p in sorted(glob.glob(folder + "/[wc]?*.txt")):
    for line in open(p, encoding="utf-8"):
        kept.setdefault(re.sub(r"\W", "", line), line)
lines = list(kept.values())
random.Random(3).shuffle(lines)
for i in range(parts):
    open(f"{folder}/{i:02}.txt", "w", encoding="utf-8").writelines(lines[i::parts])
print(len(lines), "sentences")
END
for i in $(seq -f %02g 0 $((${PARTS-13} - 1))); do
  [ -s $O/$i.jsonl.xz ] && continue
  $PY -c "import json, sys; [print(json.dumps({'t': l.rstrip('\n'), 'g': []}, ensure_ascii=False)) for l in sys.stdin]" < $W/$i.txt > $W/$i.gold.jsonl
  analyzer/target/release/mecari-cli build/analyzer-model.bin $W/$i.txt > $W/$i.rs.jsonl
  $PY gsub/data/other_text.py label build/labelled.jsonl "$DB" $W/$i
  $PY $R/review_apply.py "$DB" build/doubtful.json build/review.json $R/review_answers.json $W/$i.jsonl=$W/$i.round1.jsonl
  PROCS=1 $PY gsub/data/carry_over.py apply build/round1 build/taught $W/$i.round1.jsonl=$W/$i.part.xz
  mv $W/$i.part.xz $O/$i.jsonl.xz
  rm $W/$i.gold.jsonl $W/$i.rs.jsonl $W/$i.jsonl $W/$i.round1.jsonl
done
