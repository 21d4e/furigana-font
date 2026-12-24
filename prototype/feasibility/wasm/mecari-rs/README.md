# mecari-rs

[Mecari](https://github.com/google/mecari)の読みの推論の中核を、標準ライブラリなし（`no_std`）の Rust で書き直したもの。
Mecari のモデル `mecari_readings.bin` を変換したファイルを読み、文を語に区切って読みを付ける。
`hb/` は、これを HarfBuzz の Wasm シェイパーで動かし、読みをルビとして描く入口。
経緯と測った結果は `docs/feasibility-2-wasm-shaper.md` の 2f、2g（数と助数詞）、2h（ルビの置き方）、2i（金額）、2j（時刻と比）。
金額と時刻・比は一度外し（2k）、空白のあとでルビがずれる不具合を直して（2l）から戻した（2m）。分数と日付は一度書いたが（2n）、字間が開きやすいので外した（2o）。算用数字と記号にはルビを付けない（2p）。そのうえで分数と日付を戻した（2q）。使い捨ての試作で、本番のコードではない。

![HarfBuzz の Wasm シェイパーで付けたルビ](ruby.png)

![数と助数詞の読み](ruby-numbers.png)

![算用数字と記号にルビを付けない（2p）](ruby-no-digits.png)

![分数と日付の読み（2q、数字にはルビなし）](ruby-date.png)

![金額の読み](ruby-money.png)

![時刻と比の読み](ruby-time.png)

## 中身

| ファイル | 役割 |
| --- | --- |
| `src/model.rs` | 変換したファイルの区画、flatbuffers の読み取り、Elias-Fano（gloop）、FarmHash32、点数付け（特徴の索引と 8 ビットの重み） |
| `src/dict.rs` | 辞書（語の一覧から前方一致で候補を引く）、読みの符号の展開 |
| `src/unicode.rs` | 文字の性質（ICU の表）、Mecari の文字の種類、正規化（NFKC/NFC、置き換え、書き換え） |
| `src/analyze.rs` | 区切ってよい位置、辞書・数・踊り字・未知語の候補、候補の削除、助数詞の音の変化、特徴と点数、Viterbi |
| `src/semiotic.rs` | 数の範囲を見つけ（漢数字、桁区切り、小数を含む）、読みを作る（整数、数字の棒読み、小数） |
| `src/money.rs` | 金額（100円、＄5.25、3.5億ドル、5千〜1万円）。通貨の記号を探し、単位と補助単位で読む |
| `src/time.rs` | 時刻（19:30、7:15 p.m.、18:00 JST、9:00 UTC+9）と比（3:1）。タイムゾーンの表はモデルの中のものを読む |
| `src/date.rs` | 分数（1/2、1 1/2、½、1¾）と日付（12/25、2026/12/18、H31.4.30、1990、2000）。「1/2」には分数と日付の両方の候補を足し、どちらにするかは点数で決まる |
| `src/suffix.rs` | 助数詞の規則（3本 さんぼん、6人 ろくにん、1日 ついたち など）。Mecari の規則の表をそのまま読む |
| `src/bin/cli.rs` | 1 行 1 文を解析して JSON で出す（`--features std`）。`DEBUG=1` で候補と特徴も出す |
| `hb/` | HarfBuzz の Wasm シェイパー用のモジュール（`shape` だけを公開する） |
| `tools/convert.py` | Mecari のモデルを変換する |
| `tools/dump_dict.cc`, `tools/dump_trie.cc`, `tools/gen_unicode.cc`, `tools/build_tools.sh` | 変換に使う道具（Mecari の辞書、特徴の目印の語と通貨・タイムゾーンの記号、ICU の表を書き出す） |
| `tools/make_font.py` | フォントに `Wasm`・`Mrs `（モデル）・ルビのグリフ（4 つの幅）・`Rby `（かなからルビのグリフへの表）を足す |
| `tools/meter.c` | HarfBuzz の関数の代わりを持つ WAMR の実行器。`shape` 1 回ごとの命令数と時間を測る |
| `tools/compare_tokens.py`, `tools/compare_lattice.py`, `tools/check_features.py` | 移植版（`../mecari/`）との比べ合わせ |
| `eval/` | モデルの入れ替えと検査（`check_model.sh`）、docs の数字の測り直し：測る道具の作り方、文の組、全部の組を動かして比べるスクリプト（`eval/README.md`） |

## 書き直していないもの

Mecari の semiotic のうち数（整数、数字の棒読み、小数）、助数詞、金額、時刻、比、分数、日付は書いた。書いていないのは、
「0x」などの基数つきの数、URL・電話番号などとその特徴、
英字をかなに直す処理（foreign_to_kana）、絵文字、NFKC での未知語の変換、文の中の空白の扱い。
大文字と小文字は、Unicode の完全な変換ではなく小文字化で代えた。
ルビは語ごとに付け、Mecari の読みの割り当てのモデル（漢字 1 字ずつに分けるもの）は使わない。
ルビは漢字と英字に載せ、かな・空白・算用数字・記号・絵文字には載せない（2p。100万 のように数字と漢字が 1 語なら 万 にだけ まん を載せ、
12:00p.m. のように英字と数字だけの語には載せない。大5.9.4 のように元号の字で始まる日付は 大 に たいしょう だけを載せる）。読みが字幅より長いときは、隣の仮名や約物にルビ 1 字分まで掛け、
足りなければ幅を詰めたルビの字形（80%・65%・50%）を使い、それでも足りない分だけ親文字の字間を広げる
（`docs/feasibility-2-wasm-shaper.md` の 2h）。

## モデルの入れ替え

Mecari が新しいモデルを出したら、`eval/check_model.sh` で入れ替える。フォントを作り、本家のプログラムやモデルの形式が変わっていないか、
ルビの文字に誤りがないかを調べる。読みの良し悪しはモデルの責務とし、調べない（`eval/README.md` の「モデルを入れ替える」）。

## 作り方

`prototype/` から。Python の環境（`.venv`、fontTools）は `prototype/README.md` のとおり。モデルは Mecari の配布物を使う。

```bash
curl -sSfL -o build/mecari_readings.bin https://github.com/google/mecari/releases/download/models-20261223/mecari_readings.bin
```

モデルは Mecari の [Releases](https://github.com/google/mecari/releases) の `models-20261223` に固定する。公開デモの URL は中身が予告なく変わるので使わない。
docs と `eval/README.md` の表の数字は、前のモデル（`models-20261217` の `mecari_readings.bin.xz`）で測ったもの。今のモデルとの違いは `eval/README.md` の「新しいモデル」にある。

元にするフォント（さわらび明朝 1.082、Google Fonts の配布物）：

```bash
curl -sSfL -o build/SawarabiMincho-Regular.ttf https://raw.githubusercontent.com/google/fonts/main/ofl/sawarabimincho/SawarabiMincho-Regular.ttf
```

変換の道具（Linux、一度だけ）：

```bash
sudo apt-get install -y libabsl-dev libmarisa-dev libicu-dev
```

```bash
git clone --depth 1 https://github.com/abseil/gloop /tmp/gloop
```

```bash
(cd feasibility/wasm/mecari-rs/tools && GLOOP=/tmp/gloop OUT=/tmp/mecari-tools sh build_tools.sh)
```

```bash
python3 feasibility/wasm/mecari-rs/tools/convert.py build/mecari_readings.bin /tmp/mecari-tools build/mecari-rs.bin
```

ネイティブで解析する：

```bash
(cd feasibility/wasm/mecari-rs && cargo build --release --features std)
```

```bash
feasibility/wasm/mecari-rs/target/release/mecari-cli build/mecari-rs.bin lines.txt > tokens.jsonl
```

HarfBuzz の Wasm とフォント：

```bash
rustup target add wasm32-unknown-unknown
```

```bash
(cd feasibility/wasm/mecari-rs/hb && RUSTFLAGS="-C link-arg=--initial-memory=33554432 -C link-arg=--max-memory=33554432" cargo build --release --target wasm32-unknown-unknown)
```

```bash
.venv/bin/python feasibility/wasm/mecari-rs/tools/make_font.py build/SawarabiMincho-Regular.ttf feasibility/wasm/mecari-rs/hb/target/wasm32-unknown-unknown/release/mecari_hb.wasm build/mecari-rs.bin build/mecari-rs.ttf
```

docs の 2f〜2q の数字を全部の組で測り直すには、`eval/README.md` の手順を使う（測る道具の作り方、文の組、比べ合わせ）。1 つのファイルだけを見るときは、以下のとおり。

命令数と、実物の HarfBuzz での整形（`meter` と `shape_json` は `eval/build_runtime.sh` が `$HOME/mecari-runtime/bin` に作る。`meter` は残りの命令数を返す WAMR にリンクしてある）：

```bash
PERLINE=1 ~/mecari-runtime/bin/meter feasibility/wasm/mecari-rs/hb/target/wasm32-unknown-unknown/release/mecari_hb.wasm build/mecari-rs.bin lines.txt > ruby.jsonl
```

```bash
~/mecari-runtime/bin/shape_json build/mecari-rs.ttf lines.txt 4 > shaped.jsonl
```

移植版との比べ合わせ（移植版の `run` を `TOKENS=1` で動かした出力が正解）：

```bash
python3 feasibility/wasm/mecari-rs/tools/compare_tokens.py gold.jsonl tokens.jsonl
```
