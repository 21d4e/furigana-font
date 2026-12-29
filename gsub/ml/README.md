# Machine-learning font (`ml`)

The light one of the three GSUB fonts. It has no rules: every kanji starts without ruby, and tables worked out with machine learning give all readings. **No network runs in the font**; it runs on your computer while the tables are made.

Against the [rules font](../rule/README.md) it lays text out in about 0.8 times the time and shows fewer wrong rubies, but it leaves more kanji without ruby and is weaker on names of people and on words that stand alone. Place names of Japan it reads best of the three, because it holds a list of them. Numbers: [docs/gsub-results.md](../../docs/gsub-results.md) (in Japanese).

## One folder for each model

| Folder | How a reading is chosen | Wrong / no ruby, whole lines | The same in Chromium | WOFF2 | Unknown names, right / wrong |
| --- | --- | ---: | ---: | ---: | ---: |
| [adding/](adding/README.md) **(the default)** | The font adds points of the left and the right side; common exceptions and 70,000 place names are written down | 0.7 / 3.6% | 2.1 / 11.5% | 5.83 MB | 33 / 12% |
| [count-transformer/](count-transformer/README.md) | An answer for every pair of sides; contexts the two networks read alike are treated alike | 1.0 / 3.6% | 2.2 / 11.9% | 5.60 MB | 30 / 11% |
| [vq/](vq/README.md) | The same, but which contexts are treated alike is learnt from the texts | 0.9 / 3.2% | 2.1 / 11.6% | 3.85 MB | 33 / 13% |
| [fastgrnn/](fastgrnn/README.md) | A small RNN. Only instructions: the code is in an earlier commit | 1.2 / 5.3% | 2.2 / 13.2% | 5.72 MB | 28 / 13% |

`adding` is the default because it makes the fewest mistakes in sentences and knows by far the most place names. Of place names no model was taught, it reads 34.8% right and 13.5% wrong (`count-transformer` 31.6 / 12.6%, `vq` 33.2 / 14.3%). The other two lay text out about 2 times as fast. `vq` makes the smallest font and leaves the fewest kanji bare.

Wrong and missing rubies are counted in the 1,499 sentences described in [../README.md](../README.md#how-well-it-reads). The `fastgrnn` font was also taught fewer and less corrected sentences, so not all of the difference is due to the model.

[common/](common) holds what the models share. The [mixed font](../rule-ml/README.md) uses the networks and the states of `count-transformer/`.

## How the font works

With `adding`, the one or two characters on each side of a kanji give points to its readings. The font adds the points of the two sides with an addition table and shows the winner, if its lead is large enough: [how the font adds](adding/README.md#how-the-font-adds).

With the other models, they become a number, the *state* of that side, at most 121 a side. A pair of states, left and right, gives the reading. So the font looks up three things: the left state, the right state and the answer.

Of the lookups of the rules font only those are left that keep the ruby of a whole word together, show ruby on both kanji of a two-kanji word or on none, and place the ruby.

There is no step for numbers: 3本 is read like any other pair of characters.

## Building

You need everything of [../data/README.md](../data/README.md) and PyTorch (`uv pip install --python .venv/bin/python torch`). A rules font is not needed. From the root of the repository:

```bash
sh gsub/ml/adding/make_table.sh
```

This writes `build/readings.pkl`. The first run takes about 5 hours on four processor cores and 10 GB of memory, most of it for training the two networks. An interrupted run goes on after the last finished step, and an interrupted training after its last finished epoch. Then:

```bash
sh gsub/ml/build_font.sh
```

It also needs `build/place-names.jsonl` ([step 9](../data/README.md#9-place-names) of the inputs). This writes `build/furigana-ml.ttf` and `.woff2` in about 6 minutes, and checks on thousands of sentences and names that the font does exactly what the table says.

For another model, name its table and a font of its own. The networks are not trained again:

```bash
sh gsub/ml/vq/make_table.sh
```

```bash
sh gsub/ml/build_font.sh build/readings-vq.json build/furigana-ml-vq.ttf
```

`count-transformer/make_table.sh` writes `build/readings-count-transformer.json`.

The networks of the fonts measured in [docs/gsub-results.md](../../docs/gsub-results.md) were trained in three steps: 16 rounds from nothing without the 2.7 million sentences, then with them, 6 rounds (the counting network 4) at 0.3 times the learning rate, then 3 rounds on further corrected readings at 0.15 times (`FROM` and `GENTLY` of `train.py`). `networks.sh` trains 16 rounds from nothing with all sentences instead. That single run has not been tried to the end. From the saved networks, `adding/make_table.sh` made its table again almost exactly (3 of 517,904 contexts and 1 of 137,675 exceptions differ by a rounding step), and `count-transformer/make_table.sh` byte for byte; about `vq`, see [its page](vq/README.md#what-can-be-repeated-exactly). Another machine or PyTorch version will give slightly different weights, so expect equal quality, not an identical file.

## Files

| File | Contents |
| --- | --- |
| `make_table.sh` in the folder of each model | Texts → networks → table of that model |
| `build_font.sh` | Table of any model → font |
| `common/networks.sh` | Texts → places → the two trained networks. The places are made by programs of [rule-ml/](../rule-ml/README.md#files) |
| `common/train.py` | The two networks and their training |
| `common/contexts.py`, `merge.py` | Networks → the contexts worth telling apart, and those from which the networks decide alike |
| `common/finish.py` | States and counts in the texts → the finished table (`count-transformer`, `vq`) |
| `common/bare_font.py` | The font before the table: all glyphs, no ruby yet. Uses `make_font.py` of [rule/](../rule/README.md) |

**Do not publish the inputs or the tables** before the licenses in [docs/gsub-data.md](../../docs/gsub-data.md) (in Japanese) are settled.
