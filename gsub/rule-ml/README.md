# Mixed font (`rule-ml`)

The [rules font](../rule/README.md) plus a table of corrections. **No neural network runs in the font, and the font does not do without the rules:** the rules read first, then the table corrects them. The font has only GSUB.

The rules read each kanji from at most four characters around it, and the first rule that fits decides alone. The table knows better in many places, because it is counted from far more text: what stands on the left and on the right of a kanji, together with the reading of the rules, gives the reading to show.

It shares two neural networks with the [machine-learning font](../ml/README.md); they run only on your computer. That font does without the rules.

## How it works

1. **Where the rules err.** A font that was not taught a quarter of the texts reads that quarter, and the finished font reads sentences no font was taught (`hold_out.py`, `places.py`).
2. **The states** (`../ml/count-transformer/to_table.py`). The networks say which contexts lead to the same readings. Those share a *state*: the one or two characters on the left become one of up to 121 states, those on the right as well.
3. **The answers** (`answers.py`). A table says *(reading of the rules, left state, right state) → another reading*. It is counted in the texts, and the networks' own answer weighs only as much as three places. An answer stays only if it saves errors by more than chance. It may also hide a ruby. Pairs of states never met get the networks' answer where they are very sure.
4. **What counts how much.** Sentences whose readings a person has checked weigh 5 to 10 times as much as the 2.7 million others, so where the two differ the checked ones win.
5. **The font** (`correct.py`): two more invisible cells behind the kanji that have a table hold the states.

## Making the table

You need everything of [../data/README.md](../data/README.md), a finished `build/furigana.ttf`, PyTorch, and the networks, which `sh gsub/ml/common/networks.sh` leaves in `build/ml/` ([ml/README.md](../ml/README.md#building)). Then:

```bash
sh gsub/rule-ml/make_table.sh
```

This writes `build/corrections.json`. It takes about 2 hours and 10 GB of memory, most of it for the font without the quarter. An interrupted run goes on where it stopped. The scores it prints at the end are against sentences only Mecari has read, so use them only to see that nothing went wrong.

## Putting it into the font

```bash
sh gsub/rule-ml/build_font.sh
```

This writes `build/furigana-rule-ml.ttf` and `.woff2`, and checks on 1,000 sentences that the font does exactly what the table says. The same table gives the same font, except for the time stamp.

## What can be repeated exactly

- **Table → font:** yes, except for the time stamp.
- **States and counted places → table:** yes. This code made the table of the font of 28 December 2026 again, answer for answer.
- **Everything from the start:** no. The states of that font come from the networks of the machine-learning font before it, trained on fewer sentences. With networks trained further on the 2.7 million sentences the table was no better (wrong + bare / 4 on sentences kept for this: 1.50 against 1.48%), so expect equal quality, not the same file.

To bring that font back exactly, use its saved table and the rules font it was made for: `sh gsub/rule-ml/build_font.sh build/furigana.ttf corrections.json`. Table and weights are kept outside this repository, because they are made from texts whose licenses are not settled.

## The earlier version with FastGRNN

Until 28 December 2026 the table was worked out with another network, a FastGRNN that was told the reading of the rules, and without the 2.7 million sentences. Its code is commit `3069bf4`: this folder had `network.py`, `contexts.py` and `table.py` then.

```bash
git worktree add ../furigana-mixed-fastgrnn 3069bf4
```

In that folder, with `.venv/` and `build/` set up as its own `gsub/README.md` says, `sh gsub/rule-ml/build_font.sh rules.ttf corrections.json` makes the same font from the saved table and rules font of that time, and `sh gsub/rule-ml/make_table.sh` trains anew (about 3 hours; a slightly weaker table, for the saved one went on from earlier experiments). How that network works: [docs/gsub-architecture.md](../../docs/gsub-architecture.md#fastgrnn-とは) (in Japanese).

## Files

| File | Contents |
| --- | --- |
| `make_table.sh` | Runs the steps from `hold_out.py` to `answers.py`. Uses `learn.py` and `make_font.py` of [rule/](../rule/README.md) for the font without the quarter |
| `hold_out.py` | Sets aside a quarter of every text |
| `numbering.py` | Characters and readings as numbers |
| `places.py` | Every kanji with its surroundings, its reading, and what a font shows there |
| `squeeze.py` | The places of many sentences in a tenth of the room |
| `answers.py` | Counts the answers and writes `corrections.json`; its head describes the format |
| `build_font.sh`, `correct.py` | Table + rules font → mixed font |
| `check/check_corrections.py` | The font against the table |

**Do not publish the inputs or `corrections.json`** before the licenses in [docs/gsub-data.md](../../docs/gsub-data.md) (in Japanese) are settled: like the font, the table is derived from those texts.
