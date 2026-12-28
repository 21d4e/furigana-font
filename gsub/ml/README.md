# Machine-learning font (`ml`)

The light one of the three GSUB fonts. It has no rules: every kanji starts without ruby, and a table worked out with two small neural networks gives all readings. **No network runs in the font**; it runs on your computer while the table is made.

Against the [rules font](../rule/README.md) it lays text out in about 0.4 times the time and shows fewer wrong rubies, but it leaves more kanji without ruby and is weaker on names and on words that stand alone. Numbers: [docs/gsub-results.md](../../docs/gsub-results.md) (in Japanese).

## How it works

1. **The networks** (`train.py`) look at four characters on each side of a kanji, and turn each side into 128 numbers. The two sides are added, sums below 0 become 0, and the score of a reading is a weighted sum of the rest. There are two such networks, trained apart, and the mean of their scores counts:
   - In the *counting network* each character adds its own weights, one set for each place. The idea comes from [A font can run code](https://arman.wtf/writing/a-font-can-run-code) by Arman Khan, where a font adds by counting glyphs. Letting our font do these sums itself gave the right answers, but took 7 to 17 ms for one line.
   - In the *Transformer* the numbers of a side come from one small attention layer over the kanji and the characters there. It makes fewer mistakes in sentences, but knows fewer names and single words.
2. **The table** (`to_table.py`): so the networks' answers are written down instead. The mean of two such networks is one network with 256 numbers, so the table is made as if there were only one. The one or two characters on a side become one of up to 121 *states*; contexts that lead to the same readings share a state. A pair of states, left and right, gives the reading.
3. **The answers** (`finish.py`): pairs of states that are common in the texts are decided mostly by counting there, rare ones by the networks. Counting includes 2.7 million sentences only Mecari has read; the sentences a person has checked weigh three times as much. A reading is shown if it is right three times out of four. Each left state has a default, and only pairs that differ from it are written. That keeps answers for pairs hardly ever met without making the table much larger.
4. **The font** (`bare_font.py`, `../rule-ml/correct.py`) has glyphs only for readings the table can give. It looks up the left state, the right state and the answer. Of the lookups of the rules font only those are left that keep the ruby of a whole word together, show ruby on both kanji of a two-kanji word or on none, and place the ruby.

The table looks at no more than two characters on each side of a kanji. There is no step for numbers: 3本 is read like any other pair of characters.

Until 28 December 2026 this font was made with an RNN (FastGRNN): [how to make that version again](#the-earlier-version-with-fastgrnn).

## Building

You need everything of [../data/README.md](../data/README.md) and PyTorch (`uv pip install --python .venv/bin/python torch`). A rules font is not needed. From the root of the repository:

```bash
sh gsub/ml/make_table.sh
```

This writes `build/readings.json`. It takes about 5 hours on four processor cores and 10 GB of memory, most of it for the training. An interrupted run goes on after the last finished step, and an interrupted training after its last finished epoch. Then:

```bash
sh gsub/ml/build_font.sh
```

This writes `build/furigana-ml.ttf` and `.woff2` in about 4 minutes, and checks on 1,000 sentences that the font does exactly what the table says.

The networks of the font measured in [docs/gsub-results.md](../../docs/gsub-results.md) were trained in three steps: 16 rounds from nothing without the 2.7 million sentences, then with them, 6 rounds (the counting network 4) at 0.3 times the learning rate, then 3 rounds on further corrected readings at 0.15 times (`FROM` and `GENTLY` of `train.py`). `make_table.sh` trains 16 rounds from nothing with all sentences instead. That single run has not been tried to the end; its steps have, and from the saved networks this code makes the same table. Another machine or PyTorch version will give slightly different weights, so expect equal quality, not an identical file.

## The earlier version with FastGRNN

Its code is commit `5d4495a`, where this folder is called `gsub/rnn-only`. It used the programs of `gsub/rnn` (later `rule-ml/`) with `ALONE=1`: the same FastGRNN halves, but told that no kanji has a reading yet, and trained for 32 rounds with 4,096 places at a time. How FastGRNN works, and how the two versions compare: [docs/gsub-architecture.md](../../docs/gsub-architecture.md#fastgrnn-とは) and [docs/gsub-results.md](../../docs/gsub-results.md) (in Japanese).

```bash
git worktree add ../furigana-fastgrnn 5d4495a
```

In that folder, with `.venv/` and `build/` set up as its own `gsub/README.md` says, there are three ways back:

| From | Do | Result |
| --- | --- | --- |
| The saved table `readings.json` | `sh gsub/rnn-only/build_font.sh readings.json` (4 minutes) | The same font; only the time stamp differs |
| The saved weights `net.pt`, with `numbering.npz` and the places (`texts.npz`, `words.npz`, `dev.npz`) in `build/net-only/` | `sh gsub/rnn-only/make_table.sh` (4 minutes) | The same table, byte for byte |
| Nothing but the texts | The same command with an empty `build/net-only/` (about 2.5 hours) | Equal quality, not the same file |

The first two were tried on 28 December 2026. The saved files are not in this repository, because they are made from texts whose licenses are not settled.

## Files

| File | Contents |
| --- | --- |
| `make_table.sh` | Texts → places → networks → table. The places are made by programs of [rule-ml/](../rule-ml/README.md#files) |
| `train.py` | The two networks and their training |
| `to_table.py`, `merge.py` | Networks → states, and how sure they are for each pair of states. The mixed font uses them too |
| `finish.py` | States and counts in the texts → the finished table |
| `build_font.sh` | Table → font |
| `bare_font.py` | The font before the table: all glyphs, no ruby yet. Uses `make_font.py` of [rule/](../rule/README.md) |

**Do not publish the inputs or `readings.json`** before the licenses in [docs/gsub-data.md](../../docs/gsub-data.md) (in Japanese) are settled.
