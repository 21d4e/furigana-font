# 測り直しの道具

`docs/feasibility-2-wasm-shaper.md` の 2f〜2q の数字（移植版との一致、ルビの重なりと位置、文の幅、命令数）を測り直すための道具と文の組。

| ファイル | 中身 |
| --- | --- |
| `build_runtime.sh` | 測るのに使う WAMR（命令数を数える版も）、Wasm シェイパーつきの HarfBuzz、`shape_json`・`run`・`meter` を作る |
| `make_sets.py` | 文の組を書き出す |
| `sets/*.ids` | Tatoeba の文の組（文の ID だけ） |
| `run_all.sh` | 移植版と Rust 版を全部の組で動かし、結果をフォルダに置く |
| `check.py` | その結果を移植版と比べて数字を出す |

## 文の組

| 組 | 文の数 | 中身 |
| --- | --- | --- |
| eval | 1,000 | 蒸留のコーパス（Tatoeba）から |
| num2000 | 2,000 | 数を含む Tatoeba の文 |
| money900 | 900 | 金額を含む Tatoeba の文すべて（120 字まで） |
| datetat58 | 58 | 分数・日付の形を含む Tatoeba の文すべて |
| time1000 | 1,000 | 作った文：時刻、秒、a.m./p.m.、タイムゾーン、時差、範囲、比 |
| date1000 | 1,000 | 作った文：分数、日付、元号、年の並び |

Tatoeba の文は CC BY 2.0 FR なので、ここには ID だけを置き、文は Tatoeba の配布物から書き出す。ID は 2026-12-18 の日本語の配布物から取った。その後 Tatoeba で消された文は、警告を出して飛ばす。作った文は乱数の種を決めてあるので、毎回同じ文になる。time1000 はタイムゾーンを変換したモデルから取るので、モデルが要る。

## 手順

`prototype/` から。先に `../README.md` の作り方で、`build/mecari-rs.bin`、`build/mecari-rs.ttf`、hb の Wasm、`mecari-cli` を作っておく。移植版（正解）には、docs の 2e の手順で作る `build/mecari-run.wasm`、`build/mecari_readings.store.xz`、`build/mecari_pron_aligner.bin`、`build/mecari.ttf` が要る。

測る道具（git、cmake、ninja、meson、C/C++ のコンパイラが要る。数分かかる）：

```bash
sh feasibility/wasm/mecari-rs/eval/build_runtime.sh
```

`$HOME/mecari-runtime` に入る（`PREFIX` で変えられる）。WAMR は 2.4.3、HarfBuzz は docs の数字を測ったときのコミットに固定してある。命令数を数える版は、呼び出しが戻るときに残りの命令数を書き戻すよう、WAMR に 1 行足したもの。HarfBuzz が使う WAMR は変えていない。

文の組：

```bash
curl -sSfL -o build/jpn_sentences.tsv.bz2 https://downloads.tatoeba.org/exports/per_language/jpn/jpn_sentences.tsv.bz2
```

```bash
python3 feasibility/wasm/mecari-rs/eval/make_sets.py build/jpn_sentences.tsv.bz2 build/mecari-rs.bin build/sets
```

動かす（移植版がいちばん遅く、全部で 1 時間ほど。移植版の結果はフォルダにあれば作り直さない）：

```bash
sh feasibility/wasm/mecari-rs/eval/run_all.sh build/sets build/eval-run
```

比べる：

```bash
.venv/bin/python feasibility/wasm/mecari-rs/eval/check.py build/eval-run
```

エンジンを変えたあとは、別のフォルダに動かし直して、前のフォルダと比べる。漢字からルビが消えた所と、読みが変わった文も出る：

```bash
.venv/bin/python feasibility/wasm/mecari-rs/eval/check.py build/eval-run-new build/eval-run
```

## 2q の数字

2026-12-19 にきれいな clone から上の手順で作り直し、次の数字が出ることを確かめた。

| 組 | 区切りと読み（同じ / 空白だけ違う / ほか） | ルビが移植版と同じ | ぶつかるルビ | 違う字に載るルビ | ルビなしの本文と比べた幅（広がった文） | 1 字の命令数 |
| --- | --- | --- | --- | --- | --- | --- |
| eval | 1,000 / 0 / 0 | 924 / 924 | 0 | 0 / 3,773 | −0.02%（0） | 約 22 万 |
| num2000 | 1,993 / 5 / 2 | 605 / 607 | 0 | 0 / 9,125 | −0.01%（0） | 約 25 万 |
| money900 | 895 / 5 / 0 | 153 / 153 | 0 | 0 / 3,462 | −0.01%（1） | 約 23 万 |
| time1000 | 887 / 113 / 0 | — | 0 | 0 / 1,592 | +0.02%（17） | 約 23 万 |
| date1000 | 1,000 / 0 / 0 | — | 0 | 0 / 1,658 | −0.14%（5） | 約 25 万 |
| datetat58 | 55 / 2 / 1 | — | 0 | 0 / 340 | −0.03%（1） | 約 26 万 |

- 移植版の正解は、作業中に使ったものと全部の組で同じだった。
- 「ルビが移植版と同じ」は、移植版が数字や記号に読みを載せない文だけで比べる。2p から Rust 版は数字と記号にルビを載せないので、それ以外の文は違って当然だから。時刻と分数・日付の組は、どの文も数字を読むので比べる文が無い。
- num2000 の 2 文は、英字の語（Tatoeba）と、背負っ（しょっ）の っ を移植版は漢字の上に載せ、Rust 版は本文にあるので載せない違い。
- 命令数と時間は `run_all.sh` が組ごとに出す（1 回目の呼び出しを除く）。時間は機械の混み具合で ±10% ほどぶれる。

## 新しいモデル（models-20261223）

2026-12-24 に、同じ 6 組の文（5,958 文）を `models-20261217` と `models-20261223` で動かして比べた。エンジンは同じ。
上の表の数字を出し直すには、`models-20261217` の [mecari_readings.bin.xz](https://github.com/google/mecari/releases/download/models-20261217/mecari_readings.bin.xz) を使う（`convert.py` は .xz も読む）。
移植版（正解）は、デモの更新で今は作り直せない（docs の「再現」）。

- **ルビの置き方**：ぶつかるルビ、違う字に載るルビ、ルビが消えた漢字は、どれも 0。幅の広がった文の数（17、5 など）も上の表と同じ。命令数の差は 0.3% 以内。
- **読み**：ルビが変わったのは 60 文。良くなったもの（来ればよかった く→こ、平20.7.17 たいら→へいせい、１日中 なか→じゅう）と、悪くなったもの（沢山 たくさん→さわやま、２日前町かど か まえ→ひのくま、約十分 じゅっぷん→じゅうぶん）がどちらもある。
- **本家との一致**：公開デモ（同じモデル）に 1 文ずつ読ませた 221 文では、漢字の語の読みがすべて同じ。語の区切りは 220 文が同じで、残る 1 文はダッシュ（—）の表記だけの違い。221 文は、まとめて読ませたとき（5,531 文）に食い違ったように見えた文すべてと、ほかから無作為に選んだ 150 文。
- **残る違い**：本家は 21,000 の 1 を いっせん と読むようになったが（2026-12-21 の変更）、こちらは せん のまま。算用数字にルビは付けないので、フォントの見た目には出ない。
