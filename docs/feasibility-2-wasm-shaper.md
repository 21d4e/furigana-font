# 実現性の調査 2: Mecari を HarfBuzz の Wasm シェイパーで動かせるか

2026-12-16 に調べた。結論は「技術的には動かせる見込みだが、配布するフォントの手段にはならない」。
Mecari そのものの移植は試していない。仕組みと上限を小さな Wasm で確かめ、Mecari の大きさと速さを公開デモで測った。

## 確かめたこと

### 2a: Wasm シェイパーは動く

HarfBuzz（2026-12-14 の `388729d`）を wasm-micro-runtime 2.4.3 と組み合わせて `-Dwasm=enabled` でビルドした。
`prototype/feasibility/wasm/shaper.c`（libc なしの C、5.7 KB）を試作フォントの `Wasm` テーブルに入れた。

- このシェイパーは、入力の文字列を控え、通常の OpenType の処理を呼び、そのあと送り仮名を見て読みのグリフを選ぶ。
- 「手を上げる。山に上る。川を下る。」で、`上(あ)`・`上(のぼ)`・`下(くだ)` が出た。
- 速さは、最初の呼び出しが 4.9 ms、2 回目からは 1 回 0.04 ms（通常の処理は 0.001 ms）。

### 2b: モデルの大きさは収まる

| もの | 大きさ |
| --- | --- |
| 公開デモの Wasm（`mecari_wasm_wrapper.wasm`） | 3.9 MB |
| 読みのモデル（`mecari_readings.bin`） | 17.3 MB（xz で 15.0 MB） |
| 字ごとの割り当てのモデル（`mecari_pron_aligner.bin`） | 0.56 MB |

読みのモデルをそのまま `Mdl ` テーブルに入れたフォント（18.4 MB）を作り、Wasm から読み込んで全バイトに触れた。
最初の呼び出しは 153 ms で成功し、2 回目からは 0.04 ms だった（読み込んだ表は呼び出しをまたいで残る）。

### 2c: 実行の上限

HarfBuzz はフォントの Wasm を信用しないので、上限を設けている（`docs/wasm-shaper.md` と `src/hb-limits.hh`）。

| 上限 | 値 | 15 字の文での実測 |
| --- | --- | --- |
| 命令数（1 回の呼び出し） | 約 1.34 億 + 1 字あたり約 400 万。インタプリタだけで実行 | 1,000 万回のループは成功（61 ms）。5,000 万回は失敗（約 265 ms で打ち切り） |
| メモリ | 32 MiB + フォントの 2 倍 + バッファの 128 倍 | 17 MB の表は読めた |
| スタック | 32 KiB | 測っていない |

次のモジュールは、そもそも実行されない。

- 開始関数を持つ、または `__wasm_call_ctors` などを公開している。
- `malloc` と `free` の両方を公開している。

### 2d: Mecari と同じ形の処理の命令数（2026-12-18 に追記）

Mecari を移植する前に、同じ形の処理を小さな Wasm で書き、HarfBuzz と同じ数え方で命令数を測った
（`prototype/feasibility/wasm/lattice.c`、`gen_lattice.py`、`meter.c`、出力の控えは `lattice.out`）。

- 処理：位置ごとに、そこから始まる辞書の語（8 字まで）をハッシュで引く。候補ごとに、語と周りの字から特徴を作り、
  16 MB の重みの表から特徴の数だけ重みを足す（線形の点数付け）。接続の点数は持たず、いちばん安い道をたどる。
  重みは乱数で、読みは選ばない。
- 辞書：JMdict の表記と読み 353,755 語（2〜8 字）。JMnedict の名前を足すと 864,185 語。
- 数え方：HarfBuzz が使うのと同じ libiwasm 2.4.3（命令数の計測つき）で、`work()` が最後まで動く最小の上限を二分探索した。
- 文：Tatoeba の文をつないだもの。

| 候補 1 つの特徴の数 | 1 字の命令数（4,000 字） | 上限に対する割合（4,000 字） | 1 字の時間（インタプリタ） |
| --- | --- | --- | --- |
| 0（辞書を引くだけ） | 406 | 0.08% | 1.3 µs |
| 16 | 1,144 | 0.2% | 5.7 µs |
| 32 | 1,843 | 0.3% | 7.5 µs |
| 64 | 3,241 | 0.6% | 12.5 µs |
| 128 | 6,036 | 1.1% | 22.8 µs |
| 256 | 11,626 | 2.2% | 49.0 µs |

- 上限は 1 回の呼び出しで約 1.34 億 + 1 字約 400 万命令で、約 21 億（32 ビットの整数）で頭打ちになる。4,000 字の行ではその頭打ちの値と比べた。
- JMnedict の名前を足しても、1 字の命令数はほとんど変わらない（特徴 32 で 1,868、128 で 6,069）。
- 特徴 1 つにつき、1 字約 44 命令増える。上限まで使うには、候補 1 つに数万の特徴が要る計算になる。

実物の HarfBuzz（`55bf903`、`-Dwasm=enabled`）で、このコードと表（辞書 4 MB、重み 16 MB、特徴 32）を入れたフォント（24.6 MB）を整形した。

| 文の長さ | 最初の呼び出し | 2 回目から | 通常の処理（`ot`） |
| --- | --- | --- | --- |
| 10 字 | 15.5 ms | 0.026 ms | 0.001 ms |
| 100 字 | 13.3 ms | 0.28 ms | 0.003 ms |
| 1,000 字 | 18.6 ms | 4.3 ms | 0.029 ms |
| 4,000 字 | 42.2 ms | 25.8 ms | 0.11 ms |

- 最初の呼び出しの約 15 ms は、20 MB の表をフォントから写す時間。2 回目からは、1 字約 4〜6 µs。
- C の `memset` と `memcpy` に当たるループは、clang が呼び出しに変える。これは HarfBuzz が許さない取り込みになり、
  フォントの Wasm が実行されない（`HB_DEBUG_WASM` の出力「it imports a function of the runtime's」）。自前の実装を置いて避けた。

この形の処理は、命令数の上限の 1〜2% しか使わない。下の壁 3 の心配は、処理の形からは当たらない。
残るのは、Mecari の C++ の実装そのもの（読みを選ぶ部分、文字列の扱い、スタック）がどれだけ重いかで、それは移植しないと分からない。

## Mecari を載せるときの壁

1. **公開デモの Wasm はそのまま使えない**（実測）。JavaScript 側の関数を 71 個（embind、例外、ファイル操作など）取り込み、
   `malloc`・`free`・`__wasm_call_ctors` を公開している。HarfBuzz はこの形を実行しない。単体で動く形にビルドし直す必要がある。
2. **ビルドが重い**（README による）。Bazel、Clang 22 以上、libc++ 22 以上が要る。この環境は Clang 18 で、試していない。
   C++ の静的な初期化を `shape` の中から呼ぶ形に変える必要もある。
3. **命令数の上限に収まるかは際どい**（推測）。デモは Chromium の JIT で、表示込みで 1 字あたり約 130 マイクロ秒だった。
   上限は 1 字あたり約 400 万命令で、この環境のインタプリタでは約 5 ms に当たる。
   インタプリタが JIT の 40 倍より遅ければ、長い文で打ち切られる。インタプリタでの Mecari の速さは測れていない。
   **追記（2d）**：同じ形の処理なら上限の 1〜2% で収まった。残る不確かさは、Mecari の実装そのものの重さ。
4. **スタックが 32 KiB**。C++ の深い呼び出しが収まるかは分からない。

## 載せても残る問題

- **既定では無効**。Wasm シェイパーは `-Dwasm=enabled` でビルドした HarfBuzz だけが持つ。ふつうのブラウザや OS では、
  フォントは `Wasm` テーブルを無視して通常の処理をする。
- **見えるのは 1 区間の文字だけ**。Wasm に渡る API には、区間の前後の文字を得る関数が無い（`hb-wasm-api.h` に該当なし）。
  呼び出し側が漢字とひらがなを別の区間に分けるなら、送り仮名は Wasm からも見えない。Wasm 対応のブラウザが無いので、実際の分け方は確かめていない。
- **フォントが約 22 MB になる**。

## 副産物

- Mecari の読みは、試作の 9 文でほぼ正しかった（`prototype/feasibility/wasm/demo_probe.out`）。
  試作が誤った「下りる（お）」「生える（は）」「下手（へた）」「人（ひと）」「入る（はい）」「一日（ついたち）」は正しく出た。
  誤りは 1 つで、「六本」が「ろっぼん」になった。
- 公開デモは、この環境の Chromium から自動で動かせる（`demo_probe.js`）。Mecari をビルドしなくても、方法 3 の「先生」にできる。

## 結論

- 方法 2 は、llama.ttf のような実演としては作れる見込みがある。ただし移植の作業が大きい。
  命令数の上限は、同じ形の処理なら余裕がある（2d）。Mecari の実装そのものが収まるかは未確認。
- できても動く環境がほぼ無く、送り仮名の問題も残る。配布するフォントの手段としては採らない。

## 再現

`prototype/feasibility/wasm/` の `gen_table.py`、`shaper.c`、`embed.py`、`drive.c`、`demo_probe.js` を使う。
HarfBuzz と wasm-micro-runtime は、`docs/wasm-shaper.md` の手順でビルドする（`-DWAMR_BUILD_INSTRUCTION_METERING=1` と `-Dwasm=enabled`）。

2d は次のとおり（`prototype/` から。`meter` と `drive` は libiwasm と、Wasm つきでビルドした libharfbuzz にリンクする）。

```bash
.venv/bin/python feasibility/wasm/gen_lattice.py build/dic.bin build/mdl.bin 16 23
clang --target=wasm32 -nostdlib -O2 -Wl,--no-entry -Wl,--strip-all -Wl,--allow-undefined -Wl,--initial-memory=33554432 -DMETER -o feasibility/wasm/lattice-meter.wasm feasibility/wasm/lattice.c
gcc -O2 -I/opt/wamr/include feasibility/wasm/meter.c -L/opt/wamr/lib -liwasm -o meter
./meter feasibility/wasm/lattice-meter.wasm build/dic.bin build/mdl.bin text.txt 32 10 100 1000 4000
```
