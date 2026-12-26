# Network-only font (`rnn-only`)

The light one of the three GSUB fonts. It has no rules: every kanji starts without ruby, and a table worked out with a neural network gives all readings. As in the [network font](../rnn/README.md), **no RNN runs in the font**; it runs on your computer while the table is made.

Against the [rules font](../rule/README.md) it lays text out in about 0.4 times the time and shows fewer wrong rubies, but it leaves more kanji without ruby and is much weaker on names and on words that stand alone. Numbers: [docs/gsub-results.md](../../docs/gsub-results.md) (in Japanese).

## How it works

The network and the table are those of [rnn/](../rnn/README.md#how-it-works), with these differences (the scripts there do this when `ALONE=1` is set):

- **Nothing to correct.** The network is told that no kanji has a reading yet. It learns from all sentences, words and names that the rules font learns from, and from the new sentences of the network font.
- **A larger table.** It covers every kanji (3,272 instead of 2,167), has up to 121 states on each side instead of 65, and may also give the reading of a whole word (服部 はっとり).
- **The font** (`bare_font.py`) has glyphs only for readings the table can give. Of the lookups of the rules font only those are left that keep the ruby of a whole word together, show ruby on both kanji of a two-kanji word or on none, and place the ruby.

It looks at no more than two characters on each side of a kanji. There is no step for numbers: 3本 is read like any other pair of characters.

## Building

You need everything of [../data/README.md](../data/README.md), PyTorch, and the new sentences of [../rnn/README.md](../rnn/README.md#making-the-table). A rules font is not needed. From the root of the repository:

```bash
sh gsub/rnn-only/make_table.sh
```

This writes `build/readings.json`. It takes about 2 hours and 8 GB of memory, most of it for the training. An interrupted run goes on after the last finished step; the training is one step. Then:

```bash
sh gsub/rnn-only/build_font.sh
```

This writes `build/furigana-rnn-only.ttf` and `.woff2` in about 4 minutes, and checks on 1,000 sentences that the font does exactly what the table says.

The recipe was run once from the data alone (December 2026). The font it made is as good as the one measured in [docs/gsub-results.md](../../docs/gsub-results.md), which came from a longer line of experiments; the two are compared there. Another machine or PyTorch version will give slightly different weights, so expect equal quality, not an identical file.

## Files

| File | Contents |
| --- | --- |
| `make_table.sh` | Texts → places → network → table. Uses the programs of [rnn/](../rnn/README.md#files) |
| `build_font.sh` | Table → font |
| `bare_font.py` | The font before the table: all glyphs, no ruby yet. Uses `make_font.py` of [rule/](../rule/README.md) |

**Do not publish the inputs or `readings.json`** before the licenses in [docs/gsub-data.md](../../docs/gsub-data.md) (in Japanese) are settled.
