# furigana-font

日本語の文の漢字に、ふりがなを表示するフォント。文に手を加えなくても、フォントを選ぶだけで読みが出ることを目指している。

![Wasm 版の見本](wasm/images/ruby.png)

## 2 つのフォント

読みの付け方が違う 2 つのフォントを、別々に作る。1 つのフォントに両方の仕組みは入れない。

| | Wasm 版 | GSUB 版 |
| --- | --- | --- |
| 状態 | **ある**（[wasm/](wasm/README.md)） | **まだ入っていない**（[gsub/](gsub/README.md)）。別のブランチで試作中 |
| 役目 | 実演用 | 配布を目指すフォント |
| 仕組み | 読みを決めるモデル（[Mecari](https://github.com/google/mecari)）を、フォントの中の Wasm で動かす | 読みを決める規則を、フォントの GSUB に入れる |
| 動く所 | Wasm シェイパーを有効にしてビルドした HarfBuzz だけ。ふつうのブラウザでは動かない | ふつうのブラウザ |

## フォルダ

| 場所 | 中身 |
| --- | --- |
| [analyzer/](analyzer/README.md) | Mecari のモデルで文を語に区切り、読みを付ける解析器（Rust）と、そのモデルの変換。2 つのフォントで共用する。Wasm 版はフォントに入れ、GSUB 版は規則を作るときの先生に使う |
| [wasm/](wasm/README.md) | Wasm 版のフォントと、その検査 |
| [gsub/](gsub/README.md) | GSUB 版の場所。まだ空 |
| [docs/](docs) | 調べたことと測った結果 |
| `build/` | ダウンロードしたものと、作ったフォント。Git には入れない |

どちらのフォントも、`<フォルダ>/build_font.sh` で作り、`<フォルダ>/check/` で検査する形にそろえる。

## ライセンス

- このリポジトリ全体のライセンスは、まだ決めていない。
- `analyzer/` は、Mecari（Copyright Google LLC、Apache License 2.0）のプログラムを Rust に書き直したもの。全文は [analyzer/LICENSE](analyzer/LICENSE)。
  一部は FarmHash（MIT）から写した（[analyzer/LICENSE-farmhash](analyzer/LICENSE-farmhash)）。
- 作ったフォントには、さわらび明朝（SIL Open Font License 1.1）と、Mecari のモデル（Apache License 2.0）が入る。Wasm 版には、ICU の Unicode の表（Unicode License）と、
  Rust のライブラリ（talc など、MIT）も入る。フォントを配るときは、これらの表示を付ける。
