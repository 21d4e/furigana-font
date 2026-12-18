# 先行例

フォントの中でモデルや計算を動かす試みと、読みを表示するフォントを調べた記録。2026-12-17 に調べた。
ウェブ検索と、各プロジェクトの README（Furifont は設計文書 `docs/design.md` も）を読んだ範囲で書く。
数字はどれも各プロジェクトが書いている値で、ここでは測り直していない。

## 結論

- 学習したモデル（ニューラルネットワーク、線形モデル、決定木）を GSUB の規則にして、ふつうのブラウザで動かした例は見つからなかった。
- モデルをフォントで動かす例は、どれも HarfBuzz の Wasm シェイパーか、OpenType ではない新しい形式を使う。どちらもふつうのブラウザでは動かない。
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
| [NeuralType](https://typedrawers.com/discussion/5652/neuraltype-a-post-opentype-font-format) | GSUB などの表の代わりに、ニューラルネットワークの重みをフォントに持たせる形式の提案 |
| [Nasta'liq Distilled](https://elih.net/blog/nastaliq-distilled/) | OpenType のナスタアリーク体フォントを、136 万パラメータのネットワークに蒸留した |

どちらも専用のエンジンが要る。

## 3. GSUB だけで計算する

ふつうのブラウザで動くが、学習したモデルではない。

| 名前 | 中身 |
| --- | --- |
| [Fontemon](https://gizmodo.com/this-game-reimagines-pokemon-as-a-playable-font-where-c-1846520824)（2021 年） | ゲームの論理を GSUB の合字にコンパイルした。約 4,700 画面、43 の選択肢 |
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

## 調べられなかったこと

- この環境の GitHub の権限では上のリポジトリを API で読めなかったので、README と Furifont の設計文書を直接取得して読んだ。
  YomiFont の `docs/` は読んでいない。
- Fontemon、Wing Font、Handwriter.ttf の細部は、紹介記事や一覧サイトによる。
- Firefox、Windows、Word での動作は、どのプロジェクトも確かめていないか、書いていない。
