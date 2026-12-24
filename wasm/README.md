# Wasm 版

[解析器](../analyzer/README.md)を HarfBuzz の Wasm シェイパーで動かし、読みをルビとして描くフォント。モデルもフォントの中に入れる。
配布するフォントではなく、実演用。`-Dwasm=enabled` でビルドした HarfBuzz だけで動き、ふつうのブラウザでは、ルビのない元のフォントとして表示される。

![HarfBuzz の Wasm シェイパーで付けたルビ](images/ruby.png)

数字を含む文は [ruby-no-digits.png](images/ruby-no-digits.png)、分数と日付は [ruby-date.png](images/ruby-date.png)。
`images/` のほかの画像は[実験の記録](../docs/wasm-experiments.md)のもので、数字にもルビを付けていた頃の形を含む。

## 準備

Linux で、一度だけ。リポジトリのいちばん上で実行する。

```bash
uv venv .venv && uv pip install --python .venv/bin/python fonttools uharfbuzz
sudo apt-get install -y libabsl-dev libmarisa-dev libicu-dev
sh analyzer/tools/build_tools.sh
rustup target add wasm32-unknown-unknown
```

## 作り方

```bash
sh wasm/build_font.sh
```

`build/furigana-wasm.ttf` ができる。モデルと元のフォント（さわらび明朝）は、なければ取ってくる。
モデルは `analyzer/model.txt` に書いたリリースに固定してある。公開デモの URL は中身が予告なく変わるので使わない。

## モデルを入れ替える

```bash
sh wasm/check/check_model.sh
```

いちばん新しいモデルでフォントを作り、検査する。通ったら `analyzer/model.txt` をそのモデルに書き換える。詳しくは [check/README.md](check/README.md)。

## ルビの置き方

- ルビは漢字と英字に載せ、かな・空白・算用数字・記号・絵文字には載せない。100万 のように数字と漢字が 1 語なら 万 にだけ まん を載せ、
  12:00p.m. のように英字と数字だけの語には載せない。大5.9.4 のように元号の字で始まる日付は 大 に たいしょう だけを載せる。
- 読みが字幅より長いときは、隣の仮名や約物にルビ 1 字分まで掛け、足りなければ幅を詰めたルビの字形（80%・65%・50%）を使い、
  それでも足りない分だけ親文字の字間を広げる。

ここに至るまでの経緯と、速さや大きさの数字は [docs/wasm-experiments.md](../docs/wasm-experiments.md) にある。

## 中身

| ファイル | 役割 |
| --- | --- |
| `src/lib.rs` | HarfBuzz の Wasm シェイパー用のモジュール（`shape` だけを公開する） |
| `make_font.py` | フォントに `Wasm`・`Mrs `（モデル）・ルビのグリフ（4 つの幅）・`Rby `（かなからルビのグリフへの表）を足す |
| `build_font.sh` | モデルの変換からフォントまでを通して作る |
| `check/` | モデルの入れ替えと検査 |
