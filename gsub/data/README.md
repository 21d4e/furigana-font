# Inputs of the GSUB font

How to make the files that `gsub/rule/build_font.sh` reads. Run everything from the root of the repository; the results go to `build/`, which is not in Git.

**Do not publish these files** without reading [docs/gsub-data.md](../../docs/gsub-data.md) (in Japanese): most hold other people's text.

| File in `build/` | Contents | Made in step |
| --- | --- | --- |
| `SawarabiMincho-Regular.ttf` | The base font | 1 |
| `taught/{labelled,wikipedia,cc,novel-taught}.jsonl` | Sentences with readings, doubtful ones checked | 2, 4, 6 |
| `number_table.json` | How numbers and counters change each other | 2 |
| `words-all.jsonl`, `names-all.jsonl` | Dictionary words and names that Mecari reads as the dictionary does | 3 |
| `jmnedict.jsonl` | Names with the readings people have | 5 |

## 1. Tools and base font

Build `mecari-cli` and `build/analyzer-model.bin` as described in [analyzer/README.md](../../analyzer/README.md).

`jamdict.db` below is the database in [jamdict-data 1.5](https://pypi.org/project/jamdict-data/1.5/) (JMdict, JMnedict and KANJIDIC2 of 2020). Unpack it anywhere and set `DB` to its path.

```bash
curl -sSfL -o build/SawarabiMincho-Regular.ttf https://raw.githubusercontent.com/google/fonts/main/ofl/sawarabimincho/SawarabiMincho-Regular.ttf
```

The steps below use these variables:

```bash
PY=.venv/bin/python; CLI="analyzer/target/release/mecari-cli build/analyzer-model.bin"; DB=path/to/jamdict.db; L=build/labelled.jsonl
```

## 2. Tatoeba and the number table

The first 130,000 sentences teach, the other 20,000 test. Tatoeba's export changes daily, so the sentences differ a little from the ones used here (2026-12-18). `ask_demo.js` asks Mecari's public demo, which runs in your own browser engine, and takes a long time.

```bash
curl -sSfL -o build/jpn_sentences.tsv.bz2 https://downloads.tatoeba.org/exports/per_language/jpn/jpn_sentences.tsv.bz2
bzcat build/jpn_sentences.tsv.bz2 | cut -f3 | head -150000 > build/sentences.txt
node analyzer/check/ask_demo.js build/sentences.txt $L
$PY gsub/rule/number_machine.py $L build/number_table.json
```

## 3. Dictionary words and names

JMdict, then SudachiDict (unpack the three files of `https://s3.ap-northeast-1.amazonaws.com/sudachi/sudachidict-raw/20261015/{small,core,notcore}_lex.zip` to `build/sudachi-raw/`), then Mozc for what the other two lack. A word is used only if Mecari reads it as the dictionary does.

```bash
export KANJIDIC=$DB
$PY gsub/data/dictionary.py --list $DB build/jm.txt && $CLI build/jm.txt > build/jm-rs.jsonl
$PY gsub/data/dictionary.py $DB $L build/jm-rs.jsonl build/words.jsonl
$PY gsub/data/dictionary.py --list build/sudachi-raw build/su.txt && $CLI build/su.txt > build/su-rs.jsonl
$PY gsub/data/dictionary.py build/sudachi-raw $L build/su-rs.jsonl build/sudachi.jsonl
$PY gsub/data/merge_words.py build/words.jsonl build/sudachi.jsonl build/sudachi-raw build/words-jc.jsonl build/words-jcn.jsonl build/sudachi-units.txt
grep '"kind"' build/words-jcn.jsonl | grep -v '"kind": "common"' > build/names.jsonl
```

```bash
git clone --depth 1 --filter=blob:none --sparse https://github.com/google/mozc build/mozc && git -C build/mozc sparse-checkout set src/data/dictionary_oss
M=build/mozc/src/data/dictionary_oss
$PY gsub/data/dictionary.py --list $M build/moz-all.txt
$PY -c "import json; have = {json.loads(l)['t'] for p in ('words', 'words-jcn', 'sudachi') for l in open(f'build/{p}.jsonl')}; print(*[w for w in open('build/moz-all.txt').read().split('\n') if w not in have], sep='\n')" > build/moz.txt
$CLI build/moz.txt > build/moz-rs.jsonl
$PY gsub/data/dictionary.py $M $L build/moz-rs.jsonl build/mozc.jsonl
grep '"same": true' build/mozc.jsonl | grep '"kind": "common"' | cat build/words-jc.jsonl - > build/words-all.jsonl
grep '"same": true' build/mozc.jsonl | grep -v '"kind": "common"' | cat build/names.jsonl - > build/names-all.jsonl
```

## 4. More sentences

First the texts with readings by people, which are only for testing: clone [ku-nlp/KWDLC](https://github.com/ku-nlp/KWDLC) and [ku-nlp/WikipediaAnnotatedCorpus](https://github.com/ku-nlp/WikipediaAnnotatedCorpus) to `KWDLC` and `WAC`. Their sentences are kept out of the training text.

```bash
label() { $CLI $1.txt > $1.rs.jsonl; $PY gsub/data/other_text.py label $L $DB $1; }   # -> $1.jsonl
$PY gsub/data/other_text.py list KWDLC build/web && label build/web
$PY gsub/data/other_text.py list WAC build/wiki && label build/wiki
```

Wikipedia (wiki40b, 135 MB) and web pages (19 slices of 12 MB from [ABEJA CC JA](https://registry.opendata.aws/abeja-cc-ja/), Common Crawl):

```bash
curl -sSfL -o build/wiki40b.tfrecord https://storage.googleapis.com/tfds-data/datasets/wiki40b/ja/1.3.0/wiki40b-train.tfrecord-00000-of-00016
$PY gsub/data/wiki_text.py build/wiki40b.tfrecord 120000 build/wikipedia build/web build/wiki && label build/wikipedia
```

```bash
for i in $(seq 0 18); do from=$((i * 1700000000 + 500000000)); curl -sSf -r $from-$((from + 11999999)) -o build/cc-part$i https://abeja-cc-ja.s3.ap-northeast-1.amazonaws.com/common_crawl_$i.jsonl; done
$PY gsub/data/wiki_text.py $(seq -f build/cc-part%g -s, 0 18) 120000 build/cc build/web build/wiki && label build/cc
```

News and novels. Clone [UD_Japanese-PUD](https://github.com/UniversalDependencies/UD_Japanese-PUD), [UD_Japanese-GSD](https://github.com/UniversalDependencies/UD_Japanese-GSD) and [aozorahack/aozorabunko_text](https://github.com/aozorahack/aozorabunko_text) to `PUD`, `GSD` and `AOZORA`. The first three commands make test text; the works they use, and every fifth writer among them, are left out of the training text. Ruby printed in the books corrects Mecari's readings.

```bash
mkdir -p build/genre; T=$L,build/wikipedia.jsonl
$PY gsub/data/genre_text.py ud PUD/ja_pud-ud-test.conllu build/genre/news-pud $T n && label build/genre/news-pud
$PY gsub/data/genre_text.py ud GSD/ja_gsd-ud-train.conllu,GSD/ja_gsd-ud-dev.conllu,GSD/ja_gsd-ud-test.conllu build/genre/news-gsd $T && label build/genre/news-gsd
$PY gsub/data/genre_text.py aozora AOZORA 6000 build/genre/novels $DB && label build/genre/novels
$PY gsub/data/novel_train.py pick AOZORA $DB build/genre/novels 120000 build/novel-train $T && label build/novel-train
$PY gsub/data/novel_train.py blend $DB $L build/novel-train build/novel-taught.jsonl
```

## 5. Names as people read them

One name in ten is kept for testing (`jmnedict-test.json`).

```bash
$PY gsub/data/jmnedict.py $DB $L $L,build/wikipedia.jsonl,build/words-jc.jsonl,build/names.jsonl build/jmnedict.jsonl build/jmnedict-test.json
```

## 6. Correcting doubtful readings

Mecari misreads some words. Doubtful readings were collected three times, a person decided the unclear ones, and the answers are in [review/](review). Each round writes a corrected copy of the sentences.

`web-words=build/cc-words.jsonl` is optional: words of 540,000 web pages (`web_words.py`), used only to find doubtful readings.

```bash
R=gsub/data/review; mkdir -p build/round1 build/round2 build/taught
$PY gsub/data/doubtful.py $DB build/doubtful.json tatoeba=$L wikipedia=build/wikipedia.jsonl web=build/cc.jsonl novels=build/novel-taught.jsonl -- build/web build/wiki build/genre/news-pud build/genre/news-gsd
$PY $R/review_page.py build/doubtful.json $R/review_advice.txt build/review.json
files() { for x in labelled wikipedia cc novel-taught; do echo $1/$x.jsonl=$2/$x.jsonl; done; }
$PY $R/review_apply.py $DB build/doubtful.json build/review.json $R/review_answers.json $(files build build/round1)
```

Rounds 2 and 3 correct places that an earlier font and a neural network disagreed with. The lists of those places (`review2.json`, `suspects.json`, `review3.json`) quote the texts, so they are not in this repository. Without them, stop here and copy `build/round1/` to `build/taught/`: the font then lacks these corrections, about 0.1% of the readings.

```bash
$PY $R/review2_apply.py $DB build/review2.json $R/review2_answers.json build/suspects.json $(files build/round1 build/round2)
$PY $R/review3_apply.py $DB build/review3.json $R/review3_answers.json $(files build/round2 build/taught)
```
