# 地名の一覧（試作）

`adding` の表が読み違える実在の地名を、丸ごとフォントに持たせる。結果は [design-stateful.md](../../../docs/design-stateful.md) の 86。
地名と読みは [Geolonia 住所データ](https://github.com/geolonia/japanese-addresses)（CC BY 4.0）の `data/latest.csv`。データはこのリポジトリに置かない。

| ファイル | すること |
| --- | --- |
| `addresses.py` | 住所から名前と読みを取り、教えるものと試験用に分ける |
| `listed.py` | 一覧を作る（`EDGE=1`、`CITY=test.json`） |
| `score.py` | 表と一覧の成績を計算する |
| `patch_font.py` | `gsub/ml/adding` のコピーに、一覧をフォントへ書く段を足す（`LIST=list.json`） |
| `exceptions.py` | 重みを変えて例外だけを書き直す（効き目は小さい） |
