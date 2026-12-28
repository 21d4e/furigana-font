# ネットをフォントの中で動かす実験

`docs/design-stateful.md` の 69 の道具。学習したネットを表に書き出すのではなく、注意（attention）をフォントの中で計算する。

| ファイル | すること |
| --- | --- |
| `nets.py` | 2 つのネットの学習。`pick`：頭ごとに周りの字を 1 つだけ選ぶ注意（GSUB 用）。`small`：1 層の小さな Transformer（Wasm 用） |
| `discrete.py` | `pick` の注意を「順番に試す規則」に直す。漢字・字・点数を少ない段階に丸める |
| `tables.py` | 選んだ字 → 状態、状態の組 → 読み、の表を作る（`gsub/ml` の作り方を使う） |
| `to_font.py` | 規則と表を GSUB に書く。フォントと表の答えが同じかも調べる |
| `build_attend.sh` | `discrete.py` からルビの配置までを通しで動かす |
| `heads.py` | 頭がどの字を見ているかを数える |
| `engine/`、`export.py` | `small` を 8 ビットと 4 ビットの整数で計算する Rust のプログラムと、その重みのファイル |
| `build_wasm.sh` | `engine/` を HarfBuzz の Wasm シェイパーに入れたフォントを作る |
| `bits.py` | 重みを何ビットまで縮められるかを測る |
| `score.py`、`compare.py`、`wasm_check.py` | 採点、速さ、フォントとエンジンの一致 |

`claude/gsub-rules` のツリー（`TREE`。`ML` はその `gsub/ml`）と、その `build/`、学習用の `*.npz`（`PLACES`）が要る。
重み・表・フォントは入れていない。

人の読みとの比較（記録 70）：`people.py`（Mecari、Transformer、フォントを並べる）、`second.py`（Mecari の読みを Transformer で確かめる場合の計算）。どちらも `../other_text.py` の形のファイルを読む。
