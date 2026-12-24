# 読みの解析器（mecari-rs）

Mecari のモデルで文を語に区切り、読みを付ける解析器。
[Mecari](https://github.com/google/mecari)の読みの推論の中核を、標準ライブラリなし（`no_std`）の Rust で書き直した。
Mecari のモデル `mecari_readings.bin` を変換したファイルを使う。フォントには依存しない。

保守するのはこの解析器だけで、Mecari の更新にはモデルの入れ替えで追いつく（[wasm/check/](../wasm/check/README.md)）。

## 使い方

リポジトリのいちばん上で実行する。モデルを変換する道具を作る（Linux、一度だけ）：

```bash
sudo apt-get install -y libabsl-dev libmarisa-dev libicu-dev
sh analyzer/tools/build_tools.sh
```

モデルを変換する。使うモデルは `model.txt` に書いてある（Mecari の [Releases](https://github.com/google/mecari/releases)）。
`wasm/build_font.sh` も、これと同じことをする。

```bash
TAG=$(cat analyzer/model.txt)
curl -sSfL -o build/$TAG.bin https://github.com/google/mecari/releases/download/$TAG/mecari_readings.bin
python3 analyzer/tools/convert.py build/$TAG.bin build/tools build/analyzer-model.bin
```

1 行 1 文のファイルに読みを付ける：

```bash
(cd analyzer && cargo build --release --features std)
analyzer/target/release/mecari-cli build/analyzer-model.bin lines.txt > tokens.jsonl
```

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
| `tools/convert.py` | Mecari のモデルを変換する。知らない形式のモデルなら止まる |
| `tools/dump_dict.cc`, `tools/dump_trie.cc`, `tools/gen_unicode.cc`, `tools/build_tools.sh` | 変換に使う道具（Mecari の辞書、特徴の目印の語と通貨・タイムゾーンの記号、ICU の表を書き出す） |
| `check/check_upstream.py`, `check/upstream.txt` | Mecari のプログラムのうち、解析器が写した所が変わっていないかを見る |
| `check/check_demo.py`, `check/ask_demo.js` | 公開デモ（本家のプログラム）と読みが同じかを見る |

## 書き直していないもの

Mecari の semiotic のうち数（整数、数字の棒読み、小数）、助数詞、金額、時刻、比、分数、日付は書いた。書いていないのは、
「0x」などの基数つきの数、URL・電話番号などとその特徴、
英字をかなに直す処理（foreign_to_kana）、絵文字、NFKC での未知語の変換、文の中の空白の扱い。
大文字と小文字は、Unicode の完全な変換ではなく小文字化で代えた。
読みは語ごとに付け、Mecari の読みの割り当てのモデル（漢字 1 字ずつに分けるもの）は使わない。

## ライセンス

Mecari（Copyright Google LLC、Apache License 2.0）のプログラムを読み、Rust に書き直した。どのファイルから写したかは
`src/` の各ファイルの先頭と `check/upstream.txt` にある。ライセンスの全文は [LICENSE](LICENSE)。
一部は gloop と subako-nlp（どちらも Google、Apache License 2.0）、`src/model.rs` のハッシュ関数は FarmHash（MIT、[LICENSE-farmhash](LICENSE-farmhash)）から写した。
