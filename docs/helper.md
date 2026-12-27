# 補助プログラム（任意）の導入方法

Chrome などで、送りがなに合った読みを出しやすくするための**補助**。試作。

整理した版は `main` の [gsub/helper/](https://github.com/21d4e/furigana-font/tree/main/gsub/helper) にある（2026-12-27 に取り込み）。直すときはそちらを直す。この文書と `prototype/design/helper/` は試作の記録。

**ふりがなフォントは、これを入れなくても動く。** フォントだけで完結させる方針（[direction.md](direction.md)）は変わらない。補助は、使いたい人だけが足す。

## 要るかどうか

| 使うもの | 補助 |
| --- | --- |
| Chrome、Edge などの Chromium 系 | **効果がある** |
| Safari（Mac、iPhone） | 要らない。1 行まるごとフォントに渡るので、フォントだけで読める |
| Firefox | 切り分け方は Chromium と似ているので効く見込みだが、試していない |

Chromium は文を漢字とかなに切り分けてからフォントに渡す。「行った」の「行」だけが届くので、フォントからは送りがなが見えない。補助は、前後のかなを見て「この漢字は何番目の読み」という印をページの表示に付ける。文の文字は変えない。

漢字を含む語の誤り / ルビなし（人が付けた読みとの比較。計算値）：

| | 補助なし | 補助あり |
| --- | ---: | ---: |
| ウェブの文 | 2.3 / 6.8% | 1.9 / 1.8% |
| ニュース・ブログ | 2.7 / 6.8% | 2.2 / 2.0% |

## 用意するもの

手渡しの `furigana-helper-trial.zip`。フォントと表は公開していないので、このリポジトリには入っていない（作り方は下）。

| ファイル | 中身 |
| --- | --- |
| `FuriganaTrial.ttf` | 読みを番号で選べるようにしたフォント。名前は「Furigana Trial」 |
| `使い方.html` | 説明と、ブックマークレットのボタン |
| `furigana.user.js` | ユーザースクリプト |

## 1. フォントを入れる

1. `FuriganaTrial.ttf` を開き、「インストール」を押す。
2. ブラウザーをいったん終了して、開き直す。

補助は、この「Furigana Trial」という名前のフォントを探して使う。**ほかの版のふりがなフォントでは動かない**（番号で読みを選ぶ仕組みがないため）。

## 2. どちらか 1 つを入れる

両方は入れない。両方が動くと、ブックマークレットを押したときに、自動で付いたふりがなが消える。

### ブックマークレット：押したページだけに付ける

まず試すならこちら。拡張機能は要らない。

1. `使い方.html` を Chrome で開く。
2. 「ふりがな」のボタンを、ブックマークバーへドラッグする。バーが見えないときは、Mac は `⌘ + Shift + B`、Windows は `Ctrl + Shift + B`。
3. 読みたいページで、そのブックマークを押す。もう一度押すと元に戻る。

ページを読み込み直すと消えるので、そのつど押す。

### ユーザースクリプト：開いたページに自動で付ける

[Tampermonkey](https://www.tampermonkey.net/) のような、ユーザースクリプトを管理する拡張機能が要る。**登録した状態での動きは、まだ確かめていない**（同じプログラムをページに直接入れて試した）。

1. Tampermonkey を入れる。
2. ユーザースクリプトを許可する。Chrome 138 以降は、Tampermonkey のアイコンを右クリック →「拡張機能を管理」→「ユーザー スクリプトを許可する」をオンにする。それより前の版は、`chrome://extensions` の「デベロッパー モード」をオンにする（[Tampermonkey の説明](https://www.tampermonkey.net/faq.php?q=Q209)、[Chrome の説明](https://developer.chrome.com/blog/chrome-userscript)）。
3. Tampermonkey で新しいスクリプトを作り、最初から入っている文を消して、`furigana.user.js` の中身を全部貼り付けて保存する。
4. 日本語のページを開き直す。

**すべてのサイトで動く**（`@match *://*/*`）。特定のサイトだけにするには、ファイルの上のほうの `@match` を、たとえば `https://example.com/*` に書き換える。

プログラムは外と通信しない。読みの表もファイルの中に入っている。

## 動いているかを確かめる

`使い方.html` の見本で、次のように出ればよい。

| 文 | 読み |
| --- | --- |
| 祭りに行った / 祭りは…行われ | い / おこな |
| 来ていた / 来ない | き / こ |
| 階段を下りる / 荷物を下ろす | お / お |
| 細い道 / 細かい字 | ほそ / こま |

## うまくいかないとき

| 様子 | 見るところ |
| --- | --- |
| 何も変わらない | フォントを入れたあと、ブラウザーを開き直したか。フォントの名前が「Furigana Trial」か |
| ユーザースクリプトだけ動かない | 手順 2 の許可がオンか |
| ふりがなの付かない漢字がある | 読みに自信がないときは出さない仕様。故障ではない |
| 入力欄やコードに付かない | わざと外している |
| ページの表示や操作がおかしい | ブックマークレットはもう一度押す。ユーザースクリプトは、そのサイトで止める |

## 分かっている制限

- 漢字を要素（`<furi-n>`）で囲むので、React などで作られたページでは、表示や操作がおかしくなるおそれがある。
- 語の途中で改行すると、読みが変わることがある。
- ふりがなのために行の高さが変わり、ページの縦の長さが変わることがある。

## やめるとき

ブックマークを消す、またはスクリプトを Tampermonkey から消す。フォントは残しても害はない。ページの元のデータは変えていないので、読み込み直せば元に戻る。

## 作り方（開発する人向け）

`prototype/` で実行する。元のフォント（`build/furigana.ttf`）の作り方は [prototype/README.md](../prototype/README.md)。

番号で読みを選べるフォントを作る（約 1 分半）：

```bash
.venv/bin/python design/helper/number_font.py build/furigana.ttf build/furigana-num.ttf
```

インストール用の名前を付ける：

```bash
mkdir -p build/helper && .venv/bin/python design/helper/install_font.py build/furigana-num.ttf "Furigana Trial" build/helper/FuriganaTrial.ttf
```

学習の文から、読みの表を作る（約 3 分）。`CODE` は `claude/gsub-rules` のチェックアウト、`T` は規則の学習に使った文のフォルダー：

```bash
.venv/bin/python design/helper/pairs.py build/furigana-num.ttf CODE build/pairs.json T/cc.jsonl T/wikipedia.jsonl T/novel-taught.jsonl T/labelled.jsonl:130000
```

ブックマークレットとユーザースクリプトにまとめる：

```bash
.venv/bin/python design/helper/pack.py build/pairs.json "Furigana Trial" build/helper
```

フォントを入れた環境の Chromium で確かめる：

```bash
mkdir -p build/helper-shots && node design/helper/check_page.js build/helper build/helper-shots
```

番号はフォントごとに決まるので、**フォントを作り直したら表も作り直す**。フォントと表は公開のリポジトリに入れない（[datasets.md](datasets.md) のライセンスの確認が済んでいない）。

仕組みと測定の結果は [design-stateful.md](design-stateful.md) の記録 65。
