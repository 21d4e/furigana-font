# 試作（使い捨て）

小学 1 年の漢字 80 字で、ルビ付きフォントの作り方を確かめるための試作。本番のコードではない。

```bash
uv venv .venv && uv pip install --python .venv/bin/python fonttools uharfbuzz jamdict jamdict-data
.venv/bin/python data.py build/data.json                              # KANJIDIC2 と JMdict から読みと語を抜き出す
.venv/bin/python build.py build/data.json <元フォント.ttf> build/proto-fit.ttf fit      # widen も同様
.venv/bin/python shape.py build/proto-fit.ttf sample.txt              # HarfBuzz が選んだ読み（shaped.txt）
node shot.js                                                          # Chromium での表示（compare.png）
```

元フォントは Sawarabi Mincho（SIL OFL 1.1）を使った。辞書は KANJIDIC2 と JMdict（EDRDG、CC BY-SA 4.0）。

## GSUB 版のフォント（いまの既定）

ふつうの文と語（Tatoeba、JMdict、SudachiDict）で学んだ規則に、地名・人名を足したもの。仕組みと成績は [design-stateful.md](../docs/design-stateful.md)。
すべて `prototype/` で実行する。`build/` は Git に入れていない。

```bash
sh design/build_font.sh                    # build/furigana.ttf と .woff2。約 8 分、メモリ 12 GB
NAMES= sh design/build_font.sh build/small.ttf   # 地名・人名なし（WOFF2 で約 1.1 MB 小さい）
```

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

# 合わせる
.venv/bin/python design/merge_words.py build/words.jsonl build/sudachi.jsonl RAW build/words-jc.jsonl build/words-jcn.jsonl build/sudachi-units.txt
grep '"kind"' build/words-jcn.jsonl | grep -v '"kind": "common"' > build/names.jsonl
```

配布の前に、辞書のライセンス（JMdict と KANJIDIC2 は CC BY-SA 4.0、SudachiDict は Apache-2.0）と Tatoeba の文（CC BY 2.0 FR）の扱いを確かめること。
Tatoeba の書き出しは日々変わるので、15 万文は取った日によって少し違う（測ったものは 2026-12-18）。
