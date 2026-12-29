# 先行例

フォントの中でモデルや計算を動かす試みと、読みを表示するフォントを調べた記録。2026-12-17 に調べた。
ウェブ検索と、各プロジェクトの README（Furifont は設計文書 `docs/design.md` も）を読んだ範囲で書く。
数字は、断りがなければ各プロジェクトが書いている値で、ここでは測り直していない。
2026-12-21 に Hunch と Geist Mono Highlight を足した（3 章）。

## 結論

- 学習したモデルを OpenType の規則にして、ふつうのブラウザで動かす例が 2 つある（Hunch、Geist Mono Highlight）。
  Geist Mono Highlight は、幅 0 のマークに状態を持ち、マークだけを見るパスを左右に重ねる。このプロジェクトのテープと同じ作りである。
  （2026-12-17 の調査では見つけられず、「例は無い」と書いていた。）
- どちらも日本語の読みは扱わない。学習したモデルでふりがなを付けるフォントは見つかっていない。
- ほかのモデルをフォントで動かす例は、HarfBuzz の Wasm シェイパーか、OpenType ではない新しい形式を使う。どちらもふつうのブラウザでは動かない。
- ふりがなを出すフォントは、すでに 2 つ公開されている（Furifont、YomiFont）。どちらも辞書を引くだけで、状態も学習した文脈も持たない。
  読みが決まらない漢字には付けない方針で、このプロジェクト（すべての漢字に、先生の読みを真似た読みを付ける）とは逆である。
- Chromium が漢字と仮名を別々にフォントへ渡す問題には、どのプロジェクトも当たっている。

## 1. Wasm シェイパーで実行する

フォントの `Wasm` テーブルのコードを HarfBuzz が実行する方式（[feasibility-2-wasm-shaper.md](feasibility-2-wasm-shaper.md)）。
どれも `-Dwasm=enabled` でビルドした HarfBuzz が要り、ふつうのブラウザでは動かない。

| 名前 | 中身 |
| --- | --- |
| [llama.ttf](https://github.com/fuglede/llama.ttf)（2024 年） | 1,500 万パラメータの言語モデル（TinyStories）と推論エンジン。フォントは約 60 MB |
| [translate.ttf](https://bjia56.github.io/ai/translate-ttf-a-translation-engine-in-your-font) | 英語の文をドイツ語にして表示する |
| [Handwriter.ttf](https://hn.jakechampion.name/item/41307815) | 小さな RNN で手書きの筆跡を作る。モデルは約 14 MiB、1 字約 0.08 秒（SourcePulse の紹介による） |
| [Bad-Apple-Font](https://github.com/hsfzxjy/Bad-Apple-Font) | 動画をフォントの中で再生する |
| [harfbuzz-wasm-examples](https://github.com/harfbuzz/harfbuzz-wasm-examples) | HarfBuzz 公式の例。電卓、ナスタアリーク体などのシェイパー |

## 2. OpenType ではない形式を作る

| 名前 | 中身 |
| --- | --- |
| [NeuralType](https://typedrawers.com/discussion/5652/neuraltype-a-post-opentype-font-format)（`.ntf`） | GSUB などの表の代わりに、ニューラルネットワークの重みをフォントに持たせる形式。Eli Heuer 個人の独自形式で、規格化はされていない |
| [Nasta'liq Distilled](https://elih.net/blog/nastaliq-distilled/) | 同じ作者が NeuralType で作った事例。OpenType のナスタアリーク体フォントを、136 万パラメータのネットワークに蒸留した |

表示には専用のエンジンが要る。

## 3. OpenType の表だけで計算する

ふつうのブラウザで動く。

### 学習したモデルを載せたもの

| | [Hunch](https://github.com/mattschwen/hunch) | [Geist Mono Highlight](https://geist-mono-highlight.vercel.app/) |
| --- | --- | --- |
| すること | 英語の続きの予測、質問への答え、綴りの直し。行の調子で字の形を変える | コードの色分け |
| モデル | n-gram（約 51,000 文脈）と、隠れ層 12 個のニューラルネットワーク | 字句解析のモデル gpu-lexer を圧縮したもの。前後の両方向を見る |
| 載せ方 | n-gram は GSUB の文脈置換。ネットワークは字幅（HVAR）の和と avar2 | GSUB。幅 0 のマークに状態を持つ |
| スクリプト | n-gram は要らない。ネットワークは、和を軸に書き戻すスクリプトが要る | 要らない |
| 大きさ（WOFF2） | 1.64 MB | 824 KB |
| ライセンス | フォントは OFL、コードは MIT | フォントは OFL、モデルは MIT |

**Geist Mono Highlight の中身**（Shu Ding。配布されている TTF を 2026-12-21 に fontTools と HarfBuzz で調べた。作り方の説明は公開されていないので、役割は表の形からの読み取りである）

- グリフ 48,675 個（うち幅 0 のマーク 10,244 個）、lookup 3,603 個、GSUB 5.2 MB。
- パスは `IgnoreBaseGlyphs` と `UseMarkFilteringSet` でマークだけを見る。左から右の文脈置換と、右から左の逆順の文脈置換（1 回に約 1 万字形）の組が 20 回続く。
- 最後にマークを消す。残ったマークをすべて 1 種類の空のグリフにし、「字 + 空のグリフの並び」を合字で元の字に戻す。整形後のグリフ数は字の数と同じになる。
  このプロジェクトでも試した（[design-stateful.md](design-stateful.md) の測ったこと 21）。
- 速さは HarfBuzz で 1 字約 42 マイクロ秒（この環境で、短いコード 8 行を 50 回ずつ整形した値）。このプロジェクトの語を切るフォントは同じ環境で約 2.4 マイクロ秒。

**2 つに共通する制限**：折り返しのある文では、ブラウザが 1 行ずつフォントに渡すことがあり、行の切れ目で文脈が切れる。
このプロジェクトでも同じことが起きる（[design-stateful.md](design-stateful.md) の測ったこと 22）。

### 学習したモデルではないもの

| 名前 | 中身 |
| --- | --- |
| [Fontemon](https://gizmodo.com/this-game-reimagines-pokemon-as-a-playable-font-where-c-1846520824)（2021 年） | ゲームの論理を GSUB の合字にコンパイルした。約 4,700 画面、43 の選択肢 |
| [Fonts that compute](https://github.com/iarmankhan/fonts-that-compute)（Arman Khan、2026 年、コードは MIT、[解説](https://arman.wtf/writing/a-font-can-run-code)） | 20 桁までの四則演算、並べ替え、5×7 の点で描いた数字の読み取り（35 → 20 → 10 のネット。重みは −7〜7 の整数）。見えない字形 1 つを変数にし、足し算は字形の置き換え、繰り上がりは GSUB タイプ 8（右から左）、掛け算は九九の表と桁ずらし、割り算は引き算の繰り返し。著者の測定で足し算 約 0.4 ms、数字 1 つの読み取り 約 1.9 ms |
| [Addition Font](http://litherum.blogspot.com/2019/03/addition-font.html)（Litherum、2019 年） | GSUB で足し算をする。lookup の再帰とグリフ列を記憶に使えば GSUB はチューリング完全だと論じている |
| [The Terrible Secret of OpenType Glyph Substitution](https://ansuz.sooke.bc.ca/entry/131) | GSUB は前にしか進まないので、チューリング完全になるのは条件付きだと論じている |
| [Sans Bullshit Sans](https://pixelambacht.nl/2015/sans-bullshit-sans/)（2015 年） | 単語の一覧を合字にして置き換える |

Addition Font の議論は lookup の再帰に頼っている。HarfBuzz は再帰の深さを制限しており、
[HN の議論](https://news.ycombinator.com/item?id=19358255)によれば実験にはシェイパーの手直しも要った。
実際の環境では、パスの数はビルドのときに決まる（[gsub-constraints.md](gsub-constraints.md) の 13）。

## 4. 読みを表示するフォント

| | 対象 | 方式 | 状態、学習 | 公表している成績 | 大きさ |
| --- | --- | --- | --- | --- | --- |
| [Mengshen pinyin font](https://github.com/MaruTama/Mengshen-pinyin-font) | 中国語のピンイン | 多音字を `rclt` の文脈置換で切り替える。IVS で手動でも選べる | なし | — | — |
| [Wing Font](https://awesome.ecosyste.ms/projects/github.com%2Fchunlaw%2Fwing-font-generator) | 広東語のローマ字 | 語の文脈で読みを選ぶ（`ccmp`） | なし | — | — |
| [Furifont](https://github.com/antfu/furifont)（2026 年 10 月公開） | 日本語のふりがな | 漢字の並びを辞書と最長一致させ、語を合字にする | なし | — | WOFF2 約 4.75 MB |
| [YomiFont](https://github.com/dongho-jung/yomifont) | 日本語のふりがな | 読みが辞書で 1 つに決まる語だけに付ける | なし | 付けた読みの正しさ 99.96%、付いた漢字 79.1%（Chrome では 49.0%） | 20.2 MB（Web 版 3.9 MB） |

### Furifont

- Source Han Sans JP、Source Han Serif JP に、読み付きのグリフと `rclt` の規則を足して作る。グリフの持ち方は Mengshen にならっている。
- 規則は漢字の並び（Han run）だけを見る。最初の試作で、Chromium、Firefox、WebKit のどれもが漢字と仮名を別々に渡すと分かり、
  品詞から作る送り仮名の規則をやめた。
- 1 字の漢字は、Tatoeba での使われ方で 1 つの読みが 8 割以上を占めるときだけ読みを付ける（約 1,700 字。人、生、出は付けない）。
- 語に含まれない漢字が別の漢字のあとに来たら、接尾辞として読む（的、化など約 700 字）。
- 送り仮名で読みが変わる動詞（来ない、来ます）は、ブックマークレットとユーザースクリプトの JavaScript が IVS を挿して補う。
  フォントだけでは解けないことを、設計文書がはっきり書いている。
- 縦書き用のフォントも作っている。

### YomiFont

- 方針は「確実に決まる読みだけを付け、曖昧なら付けない」。曖昧な並びには、読みを出さずに並びを消費する規則を置き、短い語の規則が代わりに当たるのを防ぐ。
- 読みは頻度では選ばない。JMdict の項目が 1 つなら付け、2 つ（市場：しじょう／いちば）なら付けない。
- 語全体を入力にした文脈置換で、語の最初の字を「読みのグリフ + 字」に置き換える。読みのグリフは送り幅 0 で、位置を輪郭の中に持つので、GPOS を使わない。
  読みのグリフを「(仮名, 大きさ, 横のずれ)」で共有して、規則 325,492 本をグリフ 63,053 個に収めている。
- Chromium の区切りをまたぐ文字を 30 種類（結合子、異体字セレクタ、私用領域など）試し、どれも効かなかったと書いている。
- 採点の基準は UniDic。HarfBuzz と CoreText で 271 の整形テストを持つ。

### yurigana（フォントではない）

[yurigana](https://github.com/blankiekun/yurigana) は、文の中の読みを実行時に決める Python のライブラリである（Sudachi、規則、小さな読みのモデル）。
書籍に印刷されたルビを正解にして、MeCab、Sudachi、GiNZA などと比べた表を公開している（現代の書籍で yurigana が 95.5%）。
Mecari 自身を人の読みで採点するときの比較の参考になる。

## このプロジェクトとの違い

| | このプロジェクト | Furifont、YomiFont |
| --- | --- | --- |
| 読みを付ける漢字 | すべて | 読みが決まるものだけ |
| 読みの決め方 | 先生（Mecari）の読みを、前後の字を見る規則に蒸留する | 辞書を引く |
| 状態 | 見えないマスに持つ（数の機械、語を点数で切る仕組み） | なし |
| 数字の意味 | すべての漢字で、先生と同じ読みを出した割合 | YomiFont は付けた読みが UniDic と同じ割合と、付いた割合 |

数字の意味が違うので、成績はそのまま比べられない。比べるなら、同じ文を、同じ人の読みで採点する必要がある。

## 未決事項に関係すること

- **ライセンス**：辞書データから作ったフォントの扱いが分かれている。
  YomiFont はフォント全体を CC BY-SA 4.0 で配り、OFL の条件も守るとしている。
  Furifont はフォントを OFL、辞書データとそこから作った規則を CC BY-SA 4.0 としている。
  [direction.md](direction.md) の「CC BY-SA 4.0 のデータから作った規則を OFL のフォントに入れて配れるか」を決めるときの参考になる。
- **駅名のデータ**：Furifont は Desktop Tetsu の JR 駅名と Japan Post の郵便番号データをクレジットに挙げている。
  このプロジェクトは、Desktop Tetsu のデータは再利用の条件が書かれていないので、測定にだけ使うと決めている（[direction.md](direction.md)）。
- **送り仮名**：フォントだけでは解けないという点で、3 つのプロジェクトの結論が一致している。
  Furifont の「JavaScript が IVS を挿す」方式は、[feasibility-3-distill.md](feasibility-3-distill.md) の「IVS を挿入する変換ツールで補う」案と同じ形である。

## Glyphs と Neuron.ttf（2026-12-29 に調べた）

[Glyphs](https://github.com/M4cs/Glyphs)（glyphs.maxbridgland.com のソース）と [Neuron.ttf](https://github.com/M4cs/Neuron.ttf)（学習とフォントへの変換）。言葉から絵を描く拡散モデルを、`GSUB`・`GPOS`・`COLR` だけで動かす。サイトはこの環境から開けないので、2 つの公開リポジトリの文書を読んだ。フォントは動かしていない。2 つともライセンスのファイルが見当たらないので、考え方だけを参考にし、コードは使わない。

**骨組みはこのプロジェクトと同じ**：ネットは PC で学習し、入力の組み合わせを全部計算して表に写し、フォントは表を引くだけ（作者も「ブラウザは PyTorch を動かさない」と書いている）。字形 3〜6 万、lookup 約 2,600〜4,900、TTF 19〜76 MB、WOFF2 は公開版で 10〜33 MB。

| 使っている工夫 | ふりがなに使えるか |
| --- | --- |
| **見直しの段**：全部の場所を決めたあと、決まった隣の値を見て、確かな所だけもう一度決め直す（つなぎ目の乱れ 22.65 → 20.02 ポイント。組む時間は約 2 倍） | **試した。効かないので採用しない**（design-stateful.md の 85）。試す前の考え：1 回目に出た隣の漢字の読みを見て、ルビなしや食い違う読みを決め直す。今の段は、隣の字は見るが、隣の決まった読みは見ていない。ただし、近い考え（直前の漢字が音読みか訓読みかを左から運ぶ）は、規則の表では効かなかった（design-stateful.md の 14）。違いは、両隣を見ることと、読みそのものを見ること |
| **共通の見本帳**：条件ごとに別の見本を持たず、全部で 1 つにする（同じ大きさで画素の正しさ 93.58 → 96.77%） | 漢字ごとの状態の一部を漢字どうしで共有すれば、表が小さくなり、空いた分を名前に回せるかもしれない |
| 内積を、組に分けて先に計算し、部分の和を足す | 足し算の速さは 66 で測った（遅い）。読みの成績が上がる見込みもない |
| 拡散（乱数で少しずつ描く） | 使えない。読みは 1 つに決めるもので、乱数はいらない |

入力は長い 1 行を区切らずに渡す前提で、Chromium が漢字とかなを分けて渡す問題の答えにはならない。

## 調べられなかったこと

- この環境の GitHub の権限では上のリポジトリを API で読めなかったので、README と Furifont の設計文書を直接取得して読んだ。
  YomiFont の `docs/` は読んでいない。
- Fontemon、Wing Font、Handwriter.ttf の細部は、紹介記事や一覧サイトによる。
- Firefox、Windows、Word での動作は、ふりがなのフォントではどれも確かめていないか、書いていない。Hunch は Firefox で確かめたと書いている（Windows は未確認）。
- gpu-lexer のページ（gpu-lexer.vercel.app）は、この環境のネットワークから開けなかった。
