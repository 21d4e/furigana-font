# 試作（使い捨て）

小学 1 年の漢字 80 字で、ルビ付きフォントの作り方を確かめるための試作。本番のコードではない。

```bash
uv venv .venv && uv pip install --python .venv/bin/python fonttools uharfbuzz jamdict jamdict-data
.venv/bin/python data.py build/data.json                              # KANJIDIC2 と JMdict から読みと語を抜き出す
.venv/bin/python build.py build/data.json <元フォント.ttf> build/proto-fit.ttf fit      # widen も同様
.venv/bin/python shape.py build/proto-fit.ttf sample.txt              # HarfBuzz が選んだ読み（shaped.txt）
node shot.js                                                          # Chromium での表示（compare.png）
```

元フォントは Sawarabi Mincho（SIL OFL 1.1）を使った。辞書は KANJIDIC2 と JMdict（EDRDG、使った 2020 年版は CC BY-SA 3.0）。

## GSUB 版のフォント（いまの既定）

2026-12-28 から、既定のフォントは `claude/gsub-rules` の `gsub/` で作る。下は、その前の既定（2026-12-26）の作り方。

ふつうの文（Tatoeba、Wikipedia、ウェブ、青空文庫の小説。怪しい読みは人が確かめた）と語（JMdict、SudachiDict、Mozc）で学んだ規則に、地名・人名を足し、ネットで作った表で直したもの（2026-12-26 から）。ネットそのものは入っていない。仕組みと成績は [design-stateful.md](../docs/design-stateful.md)。
すべて `prototype/` で実行する。`build/` は Git に入れていない。

```bash
sh design/build_font.sh build/rules.ttf    # 規則だけのフォント。約 70 分、メモリ 7 GB
B=build/rules sh design/side_font.sh new r6/a5.pkl   # ネットの表を重ねて build/new.ttf と .woff2（2026-12-26 の既定）。約 4 分
NAMES= sh design/build_font.sh build/small.ttf   # 地名・人名なし
WIKI= sh design/build_font.sh build/tatoeba.ttf  # Tatoeba の文だけ
```

`r6/a5.pkl` は手渡しの書庫 `furigana-net-table.tar.xz` の中にある（[handoff.md](../docs/handoff.md)）。表は、同じ入力から作った規則のフォントに合わせて作ってある。

入力の作り方（一度だけ）。`mecari-cli` と `build/mecari-rs.bin` は [mecari-rs の README](feasibility/wasm/mecari-rs/README.md) の手順で作る。

```bash
uv venv .venv && uv pip install --python .venv/bin/python fonttools brotli uharfbuzz
curl -sSfL -o build/SawarabiMincho-Regular.ttf https://raw.githubusercontent.com/google/fonts/main/ofl/sawarabimincho/SawarabiMincho-Regular.ttf

# 文：Tatoeba の先頭 15 万文を Mecari の公開デモに読ませる（時間がかかる）
curl -sSfL -o build/jpn_sentences.tsv.bz2 https://downloads.tatoeba.org/exports/per_language/jpn/jpn_sentences.tsv.bz2
bzcat build/jpn_sentences.tsv.bz2 | cut -f3 | head -150000 > build/sentences.txt
node feasibility/distill/teacher.js build/sentences.txt build/labelled.jsonl
.venv/bin/python design/number_machine.py build/labelled.jsonl build/number_table.json

# JMdict の語：jamdict-data 1.5（PyPI）を展開した jamdict.db から
CLI=feasibility/wasm/mecari-rs/target/release/mecari-cli
.venv/bin/python design/dictionary.py --list jamdict.db build/jm.txt && $CLI build/mecari-rs.bin build/jm.txt > build/jm-rs.jsonl
.venv/bin/python design/dictionary.py jamdict.db build/labelled.jsonl build/jm-rs.jsonl build/words.jsonl

# SudachiDict の語：元データ 3 つを RAW/ に展開しておく
#   https://s3.ap-northeast-1.amazonaws.com/sudachi/sudachidict-raw/20261015/{small,core,notcore}_lex.zip
.venv/bin/python design/dictionary.py --list RAW build/su.txt && $CLI build/mecari-rs.bin build/su.txt > build/su-rs.jsonl
KANJIDIC=jamdict.db .venv/bin/python design/dictionary.py RAW build/labelled.jsonl build/su-rs.jsonl build/sudachi.jsonl

# Wikipedia の文：wiki40b（CC BY-SA 3.0、135 MB）から 12 万文。other_text.py の試験の文（build/web.txt、build/wiki.txt）は除く
curl -sSfL -o build/wiki40b https://storage.googleapis.com/tfds-data/datasets/wiki40b/ja/1.3.0/wiki40b-train.tfrecord-00000-of-00016
.venv/bin/python design/wiki_text.py build/wiki40b 120000 build/wikipedia build/web build/wiki
$CLI build/mecari-rs.bin build/wikipedia.txt > build/wikipedia.rs.jsonl
.venv/bin/python design/other_text.py label build/labelled.jsonl jamdict.db build/wikipedia

# ニュースと小説の試験文（学習には使わない）。UD_Japanese-PUD、UD_Japanese-GSD、aozorahack/aozorabunko_text をクローンしておく
mkdir -p build/genre; T=build/labelled.jsonl,build/wikipedia.jsonl
.venv/bin/python design/genre_text.py ud PUD/ja_pud-ud-test.conllu build/genre/news-pud $T n
.venv/bin/python design/genre_text.py ud GSD/ja_gsd-ud-train.conllu,GSD/ja_gsd-ud-dev.conllu,GSD/ja_gsd-ud-test.conllu build/genre/news-gsd $T
PYTHONPATH=design:feasibility/distill .venv/bin/python design/genre_text.py aozora AOZORA 6000 build/genre/novels jamdict.db
PYTHONPATH=design .venv/bin/python design/genre_text.py sites 108 6000 build/genre $T
for p in news-pud news-gsd novels news-sites web-novels; do $CLI build/mecari-rs.bin build/genre/$p.txt > build/genre/$p.rs.jsonl; .venv/bin/python design/other_text.py label build/labelled.jsonl jamdict.db build/genre/$p; done

# 小説を学習に足す。試験に使う作品と、試験の作家の 5 人に 1 人は使わない。本のルビで Mecari の読みを直し、当て読みは使わない
.venv/bin/python design/novel_train.py pick AOZORA jamdict.db build/genre/novels 120000 build/novel-train $T
$CLI build/mecari-rs.bin build/novel-train.txt > build/novel-train.rs.jsonl
.venv/bin/python design/other_text.py label build/labelled.jsonl jamdict.db build/novel-train
.venv/bin/python design/novel_train.py blend jamdict.db build/labelled.jsonl build/novel-train build/novel-taught.jsonl

# 怪しい読みを探し、人が決めた答え（design/review_answers.json）を学習データの写しに反映する
.venv/bin/python design/doubtful.py jamdict.db build/doubtful.json tatoeba=build/labelled.jsonl wikipedia=build/wikipedia.jsonl web=build/cc.jsonl web-words=build/cc-words.jsonl novels=build/novel-taught.jsonl -- build/web build/wiki build/genre/news-pud build/genre/news-gsd
.venv/bin/python design/review_page.py build/doubtful.json design/review_advice.txt build/review.json
mkdir -p build/clean
.venv/bin/python design/review_apply.py jamdict.db build/doubtful.json build/review.json design/review_answers.json build/labelled.jsonl=build/clean/labelled.jsonl build/wikipedia.jsonl=build/clean/wikipedia.jsonl build/cc.jsonl=build/clean/cc.jsonl build/novel-taught.jsonl=build/clean/novel-taught.jsonl

# 2 回目と 3 回目の確認。review2.json、suspects.json、review3.json は、別のフォントとネットが疑った箇所（design-stateful.md の 50）で、作り直しに手間がかかるので書庫に入れてある
mkdir -p build/clean3 build/clean5
.venv/bin/python design/review2_apply.py jamdict.db build/review2.json design/review2_answers.json build/suspects.json $(for x in labelled wikipedia cc novel-taught; do echo build/clean/$x.jsonl=build/clean3/$x.jsonl; done)
.venv/bin/python design/review3_apply.py jamdict.db build/review3.json design/review3_answers.json $(for x in labelled wikipedia cc novel-taught; do echo build/clean3/$x.jsonl=build/clean5/$x.jsonl; done)
# 4 回目の確認。hidden.json は hidden_groups.py で作る（同じ場所を行と文字の位置で引く）
mkdir -p build/clean6
.venv/bin/python design/review4_apply.py jamdict.db build/hidden.json design/review4_answers.json $(for x in labelled wikipedia cc novel-taught; do echo build/clean5/$x.jsonl=build/clean6/$x.jsonl; done)
# 5 回目の確認。newcc・newwiki はネット用の追加文（4 回目まで反映したもの）で、同じフォルダに置く
mkdir -p build/clean7
.venv/bin/python design/taught_patterns.py build/review5-allkinds.json build/clean6/{labelled,wikipedia,cc,novel-taught,newcc,newwiki}.jsonl
.venv/bin/python design/review5_apply.py jamdict.db build/review5-allkinds.json build/review5.json design/review5_answers.json design/review5_places.json design/review5_neighbours.json $(for x in labelled wikipedia cc novel-taught newcc newwiki; do echo build/clean6/$x.jsonl=build/clean7/$x.jsonl; done)

# 合わせる
.venv/bin/python design/merge_words.py build/words.jsonl build/sudachi.jsonl RAW build/words-jc.jsonl build/words-jcn.jsonl build/sudachi-units.txt
grep '"kind"' build/words-jcn.jsonl | grep -v '"kind": "common"' > build/names.jsonl

# Mozc の辞書（IPAdic と、Google が足した複合語）。上の 2 つに無い語だけを足す
git clone --depth 1 --filter=blob:none --sparse https://github.com/google/mozc MOZC && git -C MOZC sparse-checkout set src/data/dictionary_oss
M=MOZC/src/data/dictionary_oss
.venv/bin/python design/dictionary.py --list $M build/moz-all.txt
.venv/bin/python -c "import json; have = {json.loads(l)['t'] for p in ('words', 'words-jcn', 'sudachi') for l in open(f'build/{p}.jsonl')}; print(*[w for w in open('build/moz-all.txt').read().split('\\n') if w not in have], sep='\\n')" > build/moz.txt
$CLI build/mecari-rs.bin build/moz.txt > build/moz-rs.jsonl
KANJIDIC=jamdict.db .venv/bin/python design/dictionary.py $M build/labelled.jsonl build/moz-rs.jsonl build/mozc.jsonl
grep '"same": true' build/mozc.jsonl | grep '"kind": "common"' | cat build/words-jc.jsonl - > build/words-all.jsonl
grep '"same": true' build/mozc.jsonl | grep -v '"kind": "common"' | cat build/names.jsonl - > build/names-all.jsonl

# 名前の本当の読み（JMnedict、CC BY-SA 3.0）。誤って読みやすい所のルビを消すのに使う。1 割は試験用に分ける
.venv/bin/python design/jmnedict.py jamdict.db build/labelled.jsonl \
  build/labelled.jsonl,build/wikipedia.jsonl,build/words-jc.jsonl,build/names.jsonl build/jmnedict.jsonl build/jmnedict-test.json
```

配布の前に、[データとライセンスの一覧](../docs/datasets.md)を見ること。辞書のライセンス（JMdict と KANJIDIC2 は CC BY-SA 3.0、SudachiDict は Apache-2.0、Mozc の辞書は IPAdic の NAIST ライセンスと BSD ほか）と Tatoeba の文（CC BY 2.0 FR）、Wikipedia の文（CC BY-SA 3.0）の扱いを確かめること。
Tatoeba の書き出しは日々変わるので、15 万文は取った日によって少し違う（測ったものは 2026-12-18）。
