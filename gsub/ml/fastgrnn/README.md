# Machine-learning font, model `fastgrnn`

The model used until 28 December 2026: a small RNN (FastGRNN) instead of the two networks of [count-transformer/](../count-transformer/README.md). **This folder has no code, only the way back to that version.**

Its code is commit `5d4495a`, where the machine-learning font is called `gsub/rnn-only`. It used the programs of `gsub/rnn` (later [rule-ml/](../../rule-ml/README.md)) with `ALONE=1`: the same FastGRNN halves, but told that no kanji has a reading yet, and trained for 32 rounds with 4,096 places at a time. How FastGRNN works, and how the two versions compare: [docs/gsub-architecture.md](../../../docs/gsub-architecture.md#fastgrnn-とは) and [docs/gsub-results.md](../../../docs/gsub-results.md) (in Japanese).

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

The mixed font had a FastGRNN too: [rule-ml/README.md](../../rule-ml/README.md#the-earlier-version-with-fastgrnn).
