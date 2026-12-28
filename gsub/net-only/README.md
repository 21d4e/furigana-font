# Network-only font (`net-only`)

The light one of the three GSUB fonts. It has no rules: every kanji starts without ruby, and a table worked out with a neural network gives all readings. **No network runs in the font**; it runs on your computer while the table is made.

Against the [rules font](../rule/README.md) it lays text out in about 0.4 times the time and shows fewer wrong rubies, but it leaves more kanji without ruby and is weaker on names and on words that stand alone. Numbers: [docs/gsub-results.md](../../docs/gsub-results.md) (in Japanese).

## How it works

1. **The network** (`train.py`) looks at four characters on each side of a kanji. Each of them adds its weights, one set for each place, to 128 hidden numbers. Sums below 0 become 0, and the score of a reading is a weighted sum of the rest. The idea comes from [A font can run code](https://arman.wtf/writing/a-font-can-run-code) by Arman Khan, where a font adds by counting glyphs. Letting our font do these sums itself gave the right answers, but took 7 to 17 ms for one line.
2. **The table** (`to_table.py`): so the network's answers are written down instead. The one or two characters on a side become one of up to 121 *states*; contexts that lead to the same readings share a state. A pair of states, left and right, gives the reading.
3. **The answers** (`finish.py`): pairs of states that are common in the texts are decided mostly by counting there, rare ones by the network. A reading is shown if it is right three times out of four. Each left state has a default, and only pairs that differ from it are written. That keeps answers for pairs hardly ever met without making the table much larger.
4. **The font** (`bare_font.py`, `../rnn/correct.py`) has glyphs only for readings the table can give. It looks up the left state, the right state and the answer. Of the lookups of the rules font only those are left that keep the ruby of a whole word together, show ruby on both kanji of a two-kanji word or on none, and place the ruby.

The table looks at no more than two characters on each side of a kanji. There is no step for numbers: 3本 is read like any other pair of characters.

Until December 2026 this font used the network of [rnn/](../rnn/README.md), and the folder was called `rnn-only`.

## Building

You need everything of [../data/README.md](../data/README.md), PyTorch, and the new sentences of [../rnn/README.md](../rnn/README.md#making-the-table). A rules font is not needed. From the root of the repository:

```bash
sh gsub/net-only/make_table.sh
```

This writes `build/readings.json`. It takes about 1.5 hours and 8 GB of memory, most of it for the training. An interrupted run goes on after the last finished step, and an interrupted training after its last finished epoch. Then:

```bash
sh gsub/net-only/build_font.sh
```

This writes `build/furigana-net-only.ttf` and `.woff2` in about 4 minutes, and checks on 1,000 sentences that the font does exactly what the table says.

The font measured in [docs/gsub-results.md](../../docs/gsub-results.md) was trained from nothing (December 2026). Its sentences had two more rounds of corrected readings than [../data/README.md](../data/README.md) describes; more corrections have changed the scores very little so far. Another machine or PyTorch version will give slightly different weights, so expect equal quality, not an identical file.

## Files

| File | Contents |
| --- | --- |
| `make_table.sh` | Texts → places → network → table. The places are made by programs of [rnn/](../rnn/README.md#files) |
| `train.py` | The network and its training |
| `to_table.py` | Network → states, and how sure the network is for each pair of states |
| `finish.py` | States and counts in the texts → the finished table |
| `build_font.sh` | Table → font |
| `bare_font.py` | The font before the table: all glyphs, no ruby yet. Uses `make_font.py` of [rule/](../rule/README.md) |

**Do not publish the inputs or `readings.json`** before the licenses in [docs/gsub-data.md](../../docs/gsub-data.md) (in Japanese) are settled.
