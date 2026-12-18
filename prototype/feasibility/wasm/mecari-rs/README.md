# mecari-rs

Mecari（github.com/google/mecari）の読みの推論の中核を、標準ライブラリなし（`no_std`）の Rust で書き直したもの。
Mecari のモデル `mecari_readings.bin` を変換したファイルを読み、文を語に区切って読みを付ける。
`hb/` は、これを HarfBuzz の Wasm シェイパーで動かし、読みをルビとして描く入口。
経緯と測った結果は `docs/feasibility-2-wasm-shaper.md` の 2f。使い捨ての試作で、本番のコードではない。

![HarfBuzz の Wasm シェイパーで付けたルビ](ruby.png)

## 中身

| ファイル | 役割 |
| --- | --- |
| `src/model.rs` | 変換したファイルの区画、flatbuffers の読み取り、Elias-Fano（gloop）、FarmHash32、点数付け（特徴の索引と 8 ビットの重み） |
| `src/dict.rs` | 辞書（語の一覧から前方一致で候補を引く）、読みの符号の展開 |
| `src/unicode.rs` | 文字の性質（ICU の表）、Mecari の文字の種類、正規化（NFKC/NFC、置き換え、書き換え） |
| `src/analyze.rs` | 区切ってよい位置、辞書・踊り字・未知語の候補、特徴と点数、Viterbi |
| `src/bin/cli.rs` | 1 行 1 文を解析して JSON で出す（`--features std`）。`DEBUG=1` で候補と特徴も出す |
| `hb/` | HarfBuzz の Wasm シェイパー用のモジュール（`shape` だけを公開する） |
| `tools/convert.py` | Mecari のモデルを変換する |
| `tools/dump_dict.cc`, `tools/gen_unicode.cc`, `tools/build_tools.sh` | 変換に使う道具（Mecari の辞書と ICU の表を書き出す） |
| `tools/make_font.py` | フォントに `Wasm`・`Mrs `（モデル）・ルビのグリフ・`Rby `（かなからルビのグリフへの表）を足す |
| `tools/meter.c` | HarfBuzz の関数の代わりを持つ WAMR の実行器。`shape` 1 回ごとの命令数と時間を測る |
| `tools/compare_tokens.py`, `tools/compare_lattice.py`, `tools/check_features.py` | 移植版（`../mecari/`）との比べ合わせ |

## 書き直していないもの

数・日付・金額など（Mecari の semiotic）、助数詞の数の読み、英字をかなに直す処理（foreign_to_kana）、URL などの特徴、
ダッシュの特徴、絵文字、NFKC での未知語の変換、文の中の空白の扱い。大文字と小文字は、Unicode の完全な変換ではなく小文字化で代えた。
ルビは語ごとに付け、Mecari の読みの割り当てのモデル（漢字 1 字ずつに分けるもの）は使わない。

## 作り方

`prototype/` から。モデルは 2e と同じく公開デモから取る。

```bash
curl -sSfL -o build/mecari_readings.bin.xz https://google.github.io/mecari/models/mecari_readings.bin.xz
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
python3 feasibility/wasm/mecari-rs/tools/convert.py build/mecari_readings.bin.xz /tmp/mecari-tools build/mecari-rs.bin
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

命令数（`run.c` の頭に書いた、残りの命令数を返す WAMR にリンクする）と、実物の HarfBuzz での整形：

```bash
gcc -O2 -I/opt/wamr/include feasibility/wasm/mecari-rs/tools/meter.c path/to/counting/libiwasm.a -lm -lpthread -ldl -o meter
```

```bash
PERLINE=1 ./meter feasibility/wasm/mecari-rs/hb/target/wasm32-unknown-unknown/release/mecari_hb.wasm build/mecari-rs.bin lines.txt > ruby.jsonl
```

```bash
./shape_json build/mecari-rs.ttf lines.txt 4 > shaped.jsonl
```

移植版との比べ合わせ（移植版の `run` を `TOKENS=1` で動かした出力が正解）：

```bash
python3 feasibility/wasm/mecari-rs/tools/compare_tokens.py gold.jsonl tokens.jsonl
```
