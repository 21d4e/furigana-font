# 見直しの段（計算だけの試作、採用しない）

`adding` の 1 回目の答えのあと、隣の漢字の決まった読みを見て決め直す。結果は [design-stateful.md](../../../docs/design-stateful.md) の 85。

| ファイル | すること |
| --- | --- |
| `first.py` | 今の表の答え、差、出す読みを計算する |
| `room.py` | 直せる余地を数える |
| `split.py` | 教材の 4 分の 1 を隠す（`rule-ml/places.py` の出力を分ける） |
| `second.py` | 隠した所から、隣の読みの点数を学ぶ |
| `score.py` | 1 回目だけのときと比べる |

隠した教材で 1 回目の表を作る手順は、`gsub/ml/adding/make_table.sh` と同じ。文脈の番号付けだけは全部の教材で行った。
