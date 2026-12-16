# 試作（使い捨て）

小学 1 年の漢字 80 字で、ルビ付きフォントの作り方を確かめるための試作。本番のコードではない。

```bash
uv venv .venv && uv pip install --python .venv/bin/python fonttools uharfbuzz jamdict jamdict-data
.venv/bin/python data.py build/data.json                              # KANJIDIC2 と JMdict から読みと語を抜き出す
.venv/bin/python build.py build/data.json <元フォント.ttf> build/proto-fit.ttf fit      # widen も同様
.venv/bin/python shape.py build/proto-fit.ttf sample.txt              # HarfBuzz が選んだ読み（shaped.txt）
node shot.js                                                          # Chromium での表示（compare.png）
```

元フォントは Sawarabi Mincho（SIL OFL 1.1）を使った。辞書は KANJIDIC2 と JMdict（EDRDG、CC BY-SA 4.0）。
