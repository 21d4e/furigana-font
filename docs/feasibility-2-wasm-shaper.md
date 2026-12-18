# 実現性の調査 2: Mecari を HarfBuzz の Wasm シェイパーで動かせるか

2026-12-16 に調べた。結論は「技術的には動かせる見込みだが、配布するフォントの手段にはならない」。
仕組みと上限を小さな Wasm で確かめ、Mecari の大きさと速さを公開デモで測った。

**2026-12-18 追記（2e）**：公開デモの Wasm を作り替えて、Mecari 本体をフォントの中で動かした。
HarfBuzz の Wasm シェイパーで、Mecari の読みをルビのグリフとして描けた。命令数・メモリ・禁止事項の上限にはすべて収まった。
「配布するフォントの手段にはならない」という結論は変わらない。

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

### 2e: Mecari 本体をフォントの中で動かした（2026-12-18 に追記）

公開デモ（google.github.io/mecari）の `mecari_wasm_wrapper.wasm` を作り替え、HarfBuzz の Wasm シェイパーで動かした。
Mecari をビルドし直してはいない。Bazel は依存ライブラリの取得が、このセッションの GitHub の権限で止まった。
コードは `prototype/feasibility/wasm/mecari/`、出力の控えは `mecari.out`、描いた画像は `ruby.png`。

![HarfBuzz の Wasm シェイパーで Mecari が付けたルビ](../prototype/feasibility/wasm/mecari/ruby.png)

**作り替えたこと**

- **JavaScript の代わりを Wasm で書いた**（`shim.c`）。デモは 79 個の関数を取り込んでいる。そのすべてを Wasm の中に実装し、
  binaryen の `wasm-merge` でデモと 1 つのモジュールにした。取り込みは HarfBuzz の関数だけになる。
  - embind：デモは C++ のクラスと関数を JavaScript に登録する。その登録を表に控え、JavaScript と同じ受け渡しの形で呼ぶ。
    受け渡しの形は、デモの JavaScript（`mecari_wasm_wrapper.js`）と逆アセンブルから読み取った。
  - C++ の例外：デモは JavaScript を通して例外を扱う（`invoke_*`）。ここでは直接呼び、例外が出たら止める。
  - ファイル、時計、メモリの拡張：どれも「無い」と答える。
- **公開する関数を絞った**。`malloc`・`free`・`__wasm_call_ctors` を外し、`shape` などだけにした。C++ の初期化は `shape` の中から呼ぶ。
- **ヒープの上限を固定した**。WAMR は、HarfBuzz が表を写すためのヒープをメモリの末尾に足す。
  デモの `sbrk` はメモリの末尾まで自分の領域だと思うので、そのヒープを上書きしてしまう。
  `sbrk` の中の `memory.size` を最初の大きさの定数に書き換え、メモリを 1,152 ページ（72 MiB）に固定した。
- **モデルを無圧縮の xz に詰め直した**（`store_xz.py`）。デモはモデルを xz の展開器からしか読まない。
  元の xz は 64 MiB の辞書を要し、展開の命令数も多い。LZMA2 の「無圧縮のかたまり」だけの xz にすると、展開はコピーになる。
- **読み込みを 4 段に分けた**。1 回の呼び出しに収まる段だけを進める。読み終わるまでは、ルビなしで通常どおり整形する。
- **ルビのグリフを足した**（`make_font.py`）。さわらび明朝のかな 178 字を半分の大きさで行の上に描き、cmap に載せない別のグリフにした。
  `shape` は、通常の整形のあとで、読みのかなのグリフを本文のグリフの上に中央ぞろえで置く。送り幅は 0 にした。

**つまずいたこと**（同じ作業をする人のため）

- このデモの libc++ の `std::vector` は {先頭, 要素数, 容量} の並びで、一般的な {先頭, 末尾, 容量の末尾} ではない。
- 引数として渡す文字列のバッファは C++ 側が解放する。呼んだ側も解放すると二重解放になる。
- `StatusOr<std::vector<...>>` から値を取り出す embind の関数は、壊れた値を返した。`StatusOr` の中のベクタを直接読んで避けた。原因は調べていない。

**測ったこと**（`mecari.out`）

| もの | 値 |
| --- | --- |
| 読み込みの命令数 | 段 0（C++ の初期化）1.31 億、段 1（xz の展開）53 万、段 2（モデル）1.28 億、段 3 は 9 千 |
| 解析の命令数 | 1 字あたり 29〜46 万、平均 35 万（20 文 365 字）。上限の 1 字約 419 万の 1 割未満 |
| 解析の時間 | 1 字あたり約 1.1〜1.4 ms（インタプリタ）。デモの Chromium（JIT、表示込み）は約 0.13 ms |
| 読み込みの時間 | 段 0 と段 2 でそれぞれ約 0.2〜0.3 秒 |
| メモリ | モジュール 72 MiB（読み込みに要るのは約 68 MiB）と、表の写しのヒープ |
| フォント | TTF 25.4 MB、WOFF2 18.0 MB（モデル 17.2 MB、Wasm 3.9 MB、割り当て 0.56 MB） |

- 命令数は WAMR 2.4.3 のインタプリタ（HarfBuzz と同じ）で数えた。WAMR は残りの命令数を外に返さないので、
  返すように 1 行足した WAMR で数えた（`run.c` の頭に書いた）。
- 読み込みの各段は、1 回の呼び出しの上限（最低 1.34 億 + 1 字 419 万）に収まる。段 0 は 1 字の区間でぎりぎり（1.38 億まで）。
  1 字の区間でも 15 字の区間でも、2 回目の呼び出しで読み込みが終わり、そこからルビが付いた。
- 実物の HarfBuzz（`55bf903`、`-Dwasm=enabled`）でこのフォントを整形した。読み込み後は 15 字の文で約 25〜50 ms。

**先生との一致**：`build/labelled.jsonl`（先生の Chromium 版で付けた読み）から 1,000 文を選び、同じ Mecari の出力と比べた（`compare.py`）。

| 単位 | 一致 |
| --- | --- |
| 漢字（読みと、ルビの区切り） | 5,196 / 5,202（99.88%） |
| 文（ルビの区切り・読み・語の頭の印がすべて同じ） | 983 / 1,000（98.3%） |

食い違った 17 文の多くは、表示の違いだった。

- 数の読みを空白で区切るかどうか（先生は「じゅう よん」、こちらは「じゅうよん」）。
- 英字の読みの表記（先生は「ナトー」、こちらは「なとー」）。
- 先生は文を何十文かまとめて 1 回で解析した。前後の文の影響で、「年とともに」の「年」（先生は「ねん」、こちらは「とし」）などが変わる。

### 2f: Mecari の推論の中核を Rust で書き直した（2026-12-18 に追記）

2e はデモの Wasm をそのまま使ったので、中を直せず、デモの更新にも弱い。そこで、Mecari のモデルファイルを読む推論の中核を、
標準ライブラリなし（`no_std`）の Rust で書き直した。Mecari（github.com/google/mecari）と subako-nlp のソースを読んで写した。
コードは `prototype/feasibility/wasm/mecari-rs/`、詳しくはその `README.md`。

![HarfBuzz の Wasm シェイパーで Rust 版が付けたルビ](../prototype/feasibility/wasm/mecari-rs/ruby.png)

**作ったもの**

- **モデルの変換**（`tools/convert.py`）。点数付けの部分（特徴の索引と重み、9.5 MB）は Mecari のままの形で入れる。
  辞書（marisa-trie と gloop の配列）は、ソートした語の一覧（16 語ずつの前方一致圧縮）に詰め直す。
  Unicode の性質（ICU）は、文字の範囲ごとの表にして入れる。合わせて 20.5 MB（元のモデルは 17.2 MB）。
- **推論**（`src/`）。正規化、区切ってよい位置、辞書の候補、未知語の候補、特徴と点数、Viterbi。
  特徴のキーの作り方とハッシュ（FarmHash32）は Mecari と同じにした。Mecari の癖（文頭の 2 字で一部の特徴を作らない）も写した。
- **HarfBuzz の入口**（`hb/`）。`shape` だけを公開する。メモリは最初の大きさの中に固定の領域（24 MiB）を取り、そこで割り当てるので、
  メモリを広げず、HarfBuzz のヒープとぶつからない。モデルは最初の呼び出しで読み込む。
  ルビは語ごとに付け、語の中のかな（抱き上げ の き）で読みを区切る。区切れないときは、語の両端のかなだけを除く。

**書き直さなかったもの**：数・日付・金額など（semiotic）、助数詞の数の読み、英字をかなに直す処理、URL などの特徴、
ダッシュの特徴、絵文字、NFKC での未知語の変換、文の中の空白の扱い。大文字と小文字は、Unicode の完全な変換ではなく小文字化で代えた。

**移植版（2e）との一致**：2e と同じ 1,000 文で比べた。

| 比べたもの | 一致 |
| --- | --- |
| 語の区切りと読み（ネイティブ版） | 940 / 1,000 文。数字を含まない 856 文はすべて一致 |
| 区切り | 992 / 1,000 文 |
| 特徴と点数（50 文で、移植版が点数を付けた候補すべて） | 2,187 / 2,187 候補（点数の差は最大 0.01、表示の丸め） |
| フォントが描いたルビのかな（両方が描いた 984 文） | 916 文。数字を含まない 842 文では 841 文 |

- 食い違いは、ほぼすべて数と助数詞（書き直していない部分）。例：「一月」が いちつき（移植版は いちがつ）、「14」に読みが付かない。
- 数字を含まない文で残った 1 文は、移植版が「ＮＡＴＯ」にも読みを付けたこと。Rust 版は漢字にだけ付ける。
- ルビの置き方は違う。移植版は Mecari の割り当てのモデルで漢字 1 字ずつに分ける（こく|ない）。Rust 版は語ごと（こくない）。
- 移植版は 16 文でルビを 1 つも描かなかった。HarfBuzz が実体を作り直すと、4 段の読み込みをやり直し、その間はルビが付かないため。
  Rust 版は 1 回目の呼び出しで読み込みを終えるので、1,000 文すべてに描いた。

**測ったこと**

| もの | Rust 版 | 移植版（2e） |
| --- | --- | --- |
| 読み込み | 1 回目の呼び出しの中で 5,500 万命令（その呼び出しの上限の 27%）、約 90 ms | 4 段で計 2.6 億命令、2 回目の呼び出しから |
| 解析の命令数 | 1 字あたり平均 21 万。最も重い文でも上限の 4.0% | 1 字あたり平均 35 万 |
| 実物の HarfBuzz での時間（1,000 文） | 1 字あたり 424 µs、文の中央値 7.0 ms、最大 33 ms | 1 字あたり 1,420 µs、中央値 17.4 ms |
| ネイティブ（参考） | 1 字あたり 24 µs、読み込み 8〜10 ms | — |
| Wasm | 85 KB | 3.9 MB |
| フォント | TTF 24.3 MB、WOFF2 14.6 MB | TTF 25.4 MB、WOFF2 18.0 MB |

- 命令数は、HarfBuzz の関数の代わりを持つ WAMR の実行器（`tools/meter.c`、2e の `run.c` と同じ数える WAMR）で数えた。
- 時間は 2e と同じく、`-Dwasm=enabled` の HarfBuzz（`55bf903`）で `shape_json` を使った。

**分かったこと**

- Mecari の推論の中核は、ソースを読めば Rust で写せる。数を含まない文では、語の区切りと読みが移植版と完全に一致した。
- インタプリタでも 1 字約 0.4 ms で、移植版の約 3 倍速い。フォントは 3.4 MB 小さい（WOFF2）。
- 中を直せるようになった。次に詰めるなら、数と助数詞（Mecari の semiotic、約 6,900 行）と、特徴のキーを作る部分の速さ。

## Mecari を載せるときの壁

1. **公開デモの Wasm はそのまま使えない**（実測）。JavaScript 側の関数を 71 個（embind、例外、ファイル操作など）取り込み、
   `malloc`・`free`・`__wasm_call_ctors` を公開している。HarfBuzz はこの形を実行しない。単体で動く形にビルドし直す必要がある。
   **追記（2e）**：ビルドし直さず、取り込む関数を Wasm で書いて結合し、公開する関数を絞って越えた（数え直すと取り込みは 79 個）。
2. **ビルドが重い**（README による）。Bazel、Clang 22 以上、libc++ 22 以上が要る。この環境は Clang 18 で、試していない。
   C++ の静的な初期化を `shape` の中から呼ぶ形に変える必要もある。
   **追記（2e）**：Bazel の依存の取得は、このセッションの GitHub の権限で止まった。ビルドし直さずに済んだので、試していない。
3. **命令数の上限に収まるかは際どい**（推測）。デモは Chromium の JIT で、表示込みで 1 字あたり約 130 マイクロ秒だった。
   上限は 1 字あたり約 400 万命令で、この環境のインタプリタでは約 5 ms に当たる。
   インタプリタが JIT の 40 倍より遅ければ、長い文で打ち切られる。インタプリタでの Mecari の速さは測れていない。
   **追記（2d）**：同じ形の処理なら上限の 1〜2% で収まった。残る不確かさは、Mecari の実装そのものの重さ。
   **追記（2e）**：Mecari 本体の解析は 1 字約 35 万命令で、上限の 1 割未満だった。重いのは読み込み（計 2.6 億）で、4 段に分けて収めた。
4. **スタックが 32 KiB**。C++ の深い呼び出しが収まるかは分からない。
   **追記（2e）**：収まった。C++ のスタックの大部分はメモリの中に取るので、32 KiB の上限には当たらなかった。

## 載せても残る問題

- **既定では無効**。Wasm シェイパーは `-Dwasm=enabled` でビルドした HarfBuzz だけが持つ。ふつうのブラウザや OS では、
  フォントは `Wasm` テーブルを無視して通常の処理をする。
- **見えるのは 1 区間の文字だけ**。Wasm に渡る API には、区間の前後の文字を得る関数が無い（`hb-wasm-api.h` に該当なし）。
  呼び出し側が漢字とひらがなを別の区間に分けるなら、送り仮名は Wasm からも見えない。Wasm 対応のブラウザが無いので、実際の分け方は確かめていない。
- **フォントが約 22 MB になる**。**追記（2e）**：実際には TTF で 25.4 MB、WOFF2 で 18.0 MB だった。
- **遅い**（2e で実測）。インタプリタで 1 字約 1 ms かかる。通常の整形（1 字約 0.03 µs）の数万倍で、長い文書では目に見える。
  読み込みに最初の数回の整形で計 0.5 秒ほどかかり、その間はルビが付かない。

## 副産物

- Mecari の読みは、試作の 9 文でほぼ正しかった（`prototype/feasibility/wasm/demo_probe.out`）。
  試作が誤った「下りる（お）」「生える（は）」「下手（へた）」「人（ひと）」「入る（はい）」「一日（ついたち）」は正しく出た。
  誤りは 1 つで、「六本」が「ろっぼん」になった。
- 公開デモは、この環境の Chromium から自動で動かせる（`demo_probe.js`）。Mecari をビルドしなくても、方法 3 の「先生」にできる。

## 結論

- 方法 2 は、llama.ttf のような実演としては作れる見込みがある。ただし移植の作業が大きい。
  命令数の上限は、同じ形の処理なら余裕がある（2d）。Mecari の実装そのものが収まるかは未確認。
- **追記（2e）**：実演は作れた。Mecari 本体がフォントの中で読みを付け、ルビを描いた。先生との一致は漢字で 99.88%。
  移植は、デモの Wasm に JavaScript の代わりを結合する方法で、ビルドし直さずに済んだ。
- **追記（2f）**：Mecari の推論の中核を no_std の Rust で書き直し、フォントで動かした。数を含まない文では移植版と同じ読みを出し、
  約 3 倍速く、読み込みも 1 回目の呼び出しで終わる。数と助数詞は未対応。
- できても動く環境がほぼ無く、送り仮名の問題も残る。配布するフォントの手段としては採らない。

## 再現

`prototype/feasibility/wasm/` の `gen_table.py`、`shaper.c`、`embed.py`、`drive.c`、`demo_probe.js` を使う。
HarfBuzz と wasm-micro-runtime は、`docs/wasm-shaper.md` の手順でビルドする（`-DWAMR_BUILD_INSTRUCTION_METERING=1` と `-Dwasm=enabled`）。

2e は次のとおり（`prototype/` から）。binaryen（version_129）の `wasm-merge`・`wasm-dis`・`wasm-as`、wasm32 を出せる clang と wasm-ld、
HarfBuzz の Wasm シェイパーを使う。`run` は libiwasm に、`shape_json` は Wasm つきでビルドした libharfbuzz にリンクする。

```bash
curl -sSfLO https://google.github.io/mecari/mecari_wasm_wrapper.wasm
curl -sSfL -o build/mecari_readings.bin.xz https://google.github.io/mecari/models/mecari_readings.bin.xz
curl -sSfL -o build/mecari_pron_aligner.bin https://google.github.io/mecari/models/mecari_pron_aligner.bin
python3 feasibility/wasm/mecari/store_xz.py build/mecari_readings.bin.xz build/mecari_readings.store.xz
python3 feasibility/wasm/mecari/build.py mecari_wasm_wrapper.wasm build/mecari-run.wasm --memory-pages 1152
python3 feasibility/wasm/mecari/build.py mecari_wasm_wrapper.wasm build/mecari-hb.wasm -DHB --memory-pages 1152
.venv/bin/python feasibility/wasm/mecari/make_font.py build/SawarabiMincho-Regular.ttf build/mecari-hb.wasm build/mecari_readings.store.xz build/mecari_pron_aligner.bin build/mecari.ttf
```

```bash
gcc -O2 -I/opt/wamr/include feasibility/wasm/mecari/run.c -L/opt/wamr/lib -liwasm -o run
./run build/mecari-run.wasm build/mecari_readings.store.xz build/mecari_pron_aligner.bin lines.txt > out.jsonl
python3 feasibility/wasm/mecari/compare.py gold.jsonl out.jsonl
```

```bash
./shape_json build/mecari.ttf lines.txt 4 > shaped.jsonl
.venv/bin/python feasibility/wasm/mecari/render_svg.py build/mecari.ttf shaped.jsonl ruby.svg
```

`build.py` は、2026-12-18 に公開されていたデモ（3,898,491 バイト）に合わせてある。デモが更新されると、`sbrk` の変数の番地などが合わなくなり、止まる。

2d は次のとおり（`prototype/` から。`meter` と `drive` は libiwasm と、Wasm つきでビルドした libharfbuzz にリンクする）。

```bash
.venv/bin/python feasibility/wasm/gen_lattice.py build/dic.bin build/mdl.bin 16 23
clang --target=wasm32 -nostdlib -O2 -Wl,--no-entry -Wl,--strip-all -Wl,--allow-undefined -Wl,--initial-memory=33554432 -DMETER -o feasibility/wasm/lattice-meter.wasm feasibility/wasm/lattice.c
gcc -O2 -I/opt/wamr/include feasibility/wasm/meter.c -L/opt/wamr/lib -liwasm -o meter
./meter feasibility/wasm/lattice-meter.wasm build/dic.bin build/mdl.bin text.txt 32 10 100 1000 4000
```

2f は `prototype/feasibility/wasm/mecari-rs/README.md` の「作り方」のとおり。
