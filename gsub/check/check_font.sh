#!/bin/sh
# Every check a new font has to pass, against an earlier one.  usage: sh gsub/check/check_font.sh before.ttf after.ttf
# About 2 minutes. Needs Linux (shuf), Node.js and Playwright's Chromium. Inputs in build/: labelled.jsonl, web.jsonl, sudachi.jsonl, jmnedict-test.json (gsub/data/README.md)
set -e
cd "$(dirname "$0")/../.."
B=$1; A=$2; P=.venv/bin/python; O=build/check; mkdir -p $O
[ -s $O/words.jsonl ] || awk 'NR%8==1' build/sudachi.jsonl > $O/words.jsonl
[ -s $O/web.jsonl ] || { yes | head -c 9000000 > $O/seed; { yes '' | head -130000; shuf --random-source=$O/seed build/web.jsonl; } > $O/web.jsonl; }  # wrap_check.py reads 3,000 texts from line 130,001 on
[ -s $O/lines.json ] || $P -c "import json; json.dump([json.loads(l)['t'] for l in open('build/labelled.jsonl')][130000:132000], open('$O/lines.json', 'w'), ensure_ascii=False)"
$P gsub/check/names_check.py build/jmnedict-test.json:13000:26368 "$B" "$A" > $O/names.out 2>&1 &
$P gsub/check/words_check.py $O/words.jsonl "$B" "$A" > $O/words.out 2>&1 &
$P gsub/check/ruby_check.py "$B" "$A" build/labelled.jsonl build/web.jsonl > $O/ruby.out 2>&1 &
wait
echo "== names not taught by JMnedict (some are in the other dictionaries)"; cat $O/names.out
echo "== dictionary words alone"; cat $O/words.out
echo "== where the ruby lands (width differs must be 0, meet must be 0)"; cut -c1-200 $O/ruby.out
for f in "$B" "$A"; do for t in build/labelled.jsonl $O/web.jsonl; do
  echo "== real Chromium, $f, $t"; $P gsub/check/wrap_check.py "$f" $t | grep "auto-phrase\|^Chromium, 20 em:"
done; done
echo "== time to lay text out, alone on the machine"
for i in 1 2 3; do node gsub/check/chromium_ab.js "$B" "$A" $O/lines.json | tail -1; done
rm -f "${B%.ttf}"-probe.ttf* "${A%.ttf}"-probe.ttf* "$(dirname "$B")/ab.html"
