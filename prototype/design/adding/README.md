# フォントの中で足し算をする試作

「左の文脈の点数 + 右の文脈の点数」を、フォント（GSUB）の中で足し算表を引いて足し、いちばん高い読みを選ぶ。試作だけで、既定のフォントではない。結果は [design-stateful.md](../../../docs/design-stateful.md) の 82。

順番（`gsub` は `claude/gsub-rules` の `gsub/`、材料は `gsub/ml/common/networks.sh` が作るもの）：

| | すること |
| --- | --- |
| `speed.py` | 足し算の仕組みだけを、でたらめな点数で試す |
| `contexts_all.py` | 漢字ごとの文脈に番号を付ける（ネットの答えが変わる文脈だけ） |
| `count_all.py` | その番号で、教材の読みを数える |
| `fit.py`（`R=6 RATE=0.1`、14 周） | 足し合わせる点数を学習する。6 つ目は「その他の読み」 |
| `round.py`（段階 12、`STEP=0.55`、差 2） | 点数を整数にする |
| `except.py` | 数えた読みと足し算の答えが違う組み合わせを、例外として書き出す |
| `score.py` | フォントにする前に、今の表と比べる |
| `add_font.py` | フォントにする（`list` → `bare_font.py` → `font` → `ruby_layout.py`） |
| `check_font.py` | フォントの答えが計算どおりかを 1 字ずつ比べる |
