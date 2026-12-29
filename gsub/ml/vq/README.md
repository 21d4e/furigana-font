# Machine-learning font, model `vq`

A smaller alternative to [count-transformer/](../count-transformer/README.md), the default. The networks are the same, and so are the lookups in the font. What differs is **which contexts share a state: that is learnt from how the texts read**, not taken from what the networks answer. How to build: [../README.md](../README.md#building).

VQ stands for vector quantization: many different things are replaced by the nearest of a few numbered examples. Here the things are contexts, such as "nothing on the left, 日 on the right", and the numbers are the states.

## How the states are learnt

1. **Contexts** (`states.py contexts`): the contexts worth telling apart, as the networks see them, together with the states of `count-transformer`.
2. **Counting** (`states.py count`): how every kanji is read for each pair of a left and a right context, in the same sentences and words as for `count-transformer`.
3. **Learning** (`fit.py`): the states of `count-transformer` are first cut into up to 120 a side. Then the two sides take turns, eight times. While the states of one side are held, every context of the other moves to the state whose readings make its own most likely. States left without contexts disappear, so the number of states is learnt as well.
4. **The table** (`states.py table`, `../common/finish.py`): as in `count-transformer`, with one difference: for pairs of states never met, a reading is shown only if the networks are 85% sure, not 75% (`LONE`).

Two settings of `fit.py` matter:

| Setting | Meaning | Value |
| --- | --- | ---: |
| `NET` | How much the networks' expectation counts beside the texts. More helps with unknown names, less with sentences | 3 |
| `SMOOTH` | How strongly every state is drawn towards the usual readings of the kanji. More gives fewer states and a smaller font | 20 |

They were chosen on sentences kept for this, not on the final test.

## Against `count-transformer`

- **Better:** a table a quarter of the size (217,794 answers instead of 934,420), so the font is 3.85 instead of 5.60 MB; slightly fewer missing rubies; more words that stand alone are read right.
- **Worse:** unknown names are read wrong more often, 12.7 instead of 10.7% (and right more often, 33.1 instead of 30.1%). For place names alone: 14.3 instead of 12.6% wrong, 33.2 instead of 31.6% right. That is why it is not the default.

Training the networks together with the states, which is what VQ usually means, was tried too. It was worse than `count-transformer`, so it is not here.

## What can be repeated exactly

- **Table → font:** yes, except for the time stamp.
- **Texts and saved networks → the table of the measured font:** yes, byte for byte, but only if the contexts are picked from the texts that were used then: a tenth of the sentences in `new-cc.jsonl` and `new-wikipedia.jsonl` had been set aside for choosing the settings.
- `make_table.sh` picks the contexts from all sentences. Its table is slightly different (219,861 answers) and as good: against readings by people the font differs by at most 0.1 points, and unknown names are read 33.0% right, 12.4% wrong.
