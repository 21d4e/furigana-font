# データセット

フォント作りと試験に使ったデータの一覧。読みがなを誰が振ったか、元のデータのライセンスは何か、配布の前に何を決めるか。
2026-12-24 時点。件数は `prototype/design/datasets.py`（結果は `datasets.out`）で数えた。データは Git に入れていない（`prototype/build/`）。作り方は [prototype/README.md](../prototype/README.md)。

ライセンスの読み方はこのプロジェクトでの整理で、法律の助言ではない。

## 読みがなを振ったもの

元のデータに読みが無いか、あっても使わず、こちらで読みを振ったもの。振ったのはすべて Mecari で、読みを漢字ごとに分けてある。人は確かめていない。

| ファイル（`build/`） | 元の文・語 | 行 | 漢字 | 使い道 |
| --- | --- | --- | --- | --- |
| `labelled.jsonl` | Tatoeba の文 | 149,911 | 784,559 | 先頭 13 万文を学習、残りは試験 |
| `wikipedia.jsonl` | Wikipedia（wiki40b）の文 | 117,096 | 1,926,075 | 学習 |
| `cc.jsonl` | Common Crawl（ABEJA CC JA）の文 | 118,377 | 1,184,245 | 学習（試作中、既定のフォントには未使用） |
| `cc-words.jsonl` | 同、54 万ページのうち 8 ページ以上に出る語と続く仮名 | 89,476 | 346,379 | 同上 |
| `cc-test.jsonl` | 同、取り分けた文 | 7,881 | 79,721 | 試験 |
| `genre/news-sites.jsonl` | 同、新聞社・通信社などのページ | 5,801 | 87,856 | 試験 |
| `genre/web-novels.jsonl` | 同、ネット小説のサイト | 849 | 7,415 | 試験 |

`labelled.jsonl` は Mecari の公開デモ（手元のブラウザで動く）、ほかは同じモデルの Rust 移植版で読んだ。漢字ごとに分けるときに KANJIDIC2 の読みを使う。

## もとから読みがあるもの

| ファイル（`build/`） | 元のデータ | 行 | 読みの扱い |
| --- | --- | --- | --- |
| `words-all.jsonl` | JMdict、SudachiDict、Mozc の語 | 329,072 | Mecari にも読ませ、**辞書の読みと一致した語だけ**を学習 |
| `names-all.jsonl` | SudachiDict、Mozc の地名・人名など | 270,775 | 同上 |
| `jmnedict.jsonl` | JMnedict の名前 | 533,376 | **辞書の読みをそのまま**使い、規則の補正に使用。別に 13,368 件を試験用に分けた |
| `web.jsonl` | KWDLC（ウェブの文） | 15,399 | 試験。人の読みと Mecari の読みの両方と比べる |
| `wiki.jsonl` | Wikipedia Annotated Corpus | 10,316 | 同上 |
| `genre/news-pud.jsonl` | UD_Japanese-PUD のニュース | 478 | 同上 |
| `genre/news-gsd.jsonl` | UD_Japanese-GSD | 7,844 | 同上 |
| `genre/novels.jsonl` | 青空文庫 | 5,957 | 同上。人の読みは本のルビだけで、作者の当て読みは採点しない |

語の一覧の出どころ（先に見つかった辞書に数える）：

| | JMdict | Sudachi small | Sudachi core / notcore | Mozc |
| --- | --- | --- | --- | --- |
| `words-all` | 142,791 | 48,174 | 37,628 | 100,479 |
| `names-all` | 481 | 48,443 | **173,749**（うち 128,493 は JMnedict にもある表記） | 48,102 |

## ライセンス

「確認」は、2026-12-24 に何を読んだか。公式＝配布物や公式のリポジトリにある文、検索＝検索結果の要約だけ、未＝今回は確かめていない。

| データ | ライセンス | 求められること | 確認 |
| --- | --- | --- | --- |
| さわらび明朝（元の書体） | SIL OFL 1.1 | 改変したフォントも OFL で配る。著作権表示と OFL の文を付ける。予約されたフォント名は無い | 公式 |
| Mecari のコードとモデル | Apache-2.0 | 学習データは非公開だが、モデルは Apache-2.0 と明記 | 公式 |
| Tatoeba | CC BY 2.0 FR（一部 CC0） | Tatoeba とライセンスの表示 | 検索 |
| Wikipedia（wiki40b） | CC BY-SA 3.0 | 表示、同じライセンスでの配布 | 未 |
| JMdict、JMnedict、KANJIDIC2（jamdict-data 1.5、JMnedict は 2020-05-29 版） | **CC BY-SA 3.0**（同梱の文。いまの版は 4.0 とされる） | 表示、EDRDG へのリンク、同じライセンスでの配布。ファイルから作ったデータにも及ぶと書かれている。商用は可で、使うソフト自体はオープンソースでなくてよい | 公式の写し（4.0 は検索） |
| SudachiDict small | Apache-2.0。UniDic の部分は BSD | 著作権表示と条件の文を付ける | 公式 |
| SudachiDict core / notcore | 上に加えて **NEologd の一部** | Apache-2.0 で配られているが、中身に **はてなキーワード**（権利ははてな）の表記と読みを含む | 公式。はてなの条件は未 |
| Mozc の辞書 | IPAdic（NAIST）、ICOT、沖縄辞書、Google の BSD | 著作権表示と無保証の文を付ける | 公式（IPAdic と ICOT） |
| ABEJA CC JA | Common Crawl の利用規約 | 文の権利は各ページの持ち主にある | 登録情報は公式、規約は未 |
| KWDLC | ライセンスの記載なし | 文の権利者の許諾は得ていない、自然言語処理の研究のために公開、と明記 | 公式 |
| Wikipedia Annotated Corpus | CC BY-SA 4.0 | 表示、同じライセンス | 公式 |
| UD_Japanese-PUD / GSD | CC BY-SA 3.0 / 4.0 | 表示、同じライセンス。文そのものの権利は主張も保証もしていない | 公式 |
| 青空文庫 | 著作権の切れた作品は自由に複製・再配布できるとされる | 許諾を受けて公開されている作品（252 ファイル）は別の条件。**試験からは除いた** | リポジトリの説明は公式、規準は検索 |

## 用途ごとの整理

**試験だけに使うもの**（KWDLC、Wikipedia Annotated Corpus、UD、青空文庫、cc-test など）はフォントに入らない。文を公開しなければ、フォントの配布には影響しないと考える。

**読みを振ったファイルを配る場合**は、元の文のライセンスに従う。

| ファイル | 配れるか |
| --- | --- |
| `labelled`（Tatoeba） | 表示を付ければ配れそう。漢字への分け方に KANJIDIC2 を使った点は残る |
| `wikipedia` | CC BY-SA で配れそう |
| `words-all`、`names-all`、`jmnedict` | 辞書ごとの条件が混ざる。配るなら辞書ごとに分ける |
| `cc`、`cc-words`、`cc-test`、`news-sites`、`web-novels`、`web` | **配らない**（文の権利が各ページの持ち主にある） |

**フォントを配る前に決めること**

1. **CC BY-SA と OFL の両立。** 元の書体から作ったフォントは OFL で配る必要がある。一方、JMdict、JMnedict、Wikipedia は、改変したものを同じ CC BY-SA で配るよう求める。学んだ規則が「改変したもの」に当たるかが分かれ目。先行のフォントは扱いが分かれている（[prior-art.md](prior-art.md)）。いちばん直接に効くのは、読みをそのまま使う JMnedict。
2. **はてなキーワード。** SudachiDict の core / notcore 経由で、名前 173,749 件、語 37,628 件に混ざっている可能性がある（NEologd 由来の行だけを見分ける印は無いので、上限の数）。はてなの条件を読むか、small だけに替える。
3. **Common Crawl の文を学習に使うか。** 試作の結果が良くても、規約を読むまで既定のフォントには入れない。
4. **表示。** どれを使うにしても、フォントに添える出典の一覧が要る。

条件の緩いものだけで作るなら、Tatoeba、SudachiDict small、Mozc、Mecari。この組み合わせの成績は測っていない。漢字への分け方に使う KANJIDIC2 の置き換えも要る。

公式ページ（edrdg.org、tatoeba.org、commoncrawl.org、aozora.gr.jp、developer.hatena.ne.jp）は、この作業環境のネットワークからは開けなかった。配布の前に読むこと。
