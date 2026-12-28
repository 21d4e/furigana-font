# Mixed font (`rule-ml`)

The [rules font](../rule/README.md) plus a table of corrections. **No RNN runs in the font, and the font does not do without the rules:** the rules read first, then the table, which was worked out with an RNN on your computer, corrects them. The font has only GSUB.

The rules read each kanji from at most four characters around it, and the first rule that fits decides alone. A small neural network, trained on the places where the rules go wrong, sees four characters on each side. What it learned is written down as a table, and the table goes into the font.

The [machine-learning font](../ml/README.md) does do without the rules. It has a network of its own, but uses `numbering.py`, `places.py`, `correct.py` and parts of `table.py` and `answers.py` from here.

## How it works

1. **Where the rules err.** A font that was not taught a quarter of the texts reads that quarter, and the finished font reads sentences no font was taught (`hold_out.py`, `places.py`).
2. **The network** (`network.py`): one half reads the characters on the left, the other those on the right, both from the outside in (FastGRNN). Each gives every reading of the kanji a score, without seeing the other side. Its layers, why it was chosen and how it is trained: [docs/gsub-architecture.md](../../docs/gsub-architecture.md#表を作るネットの中身) (in Japanese).
3. **The table** (`contexts.py`, `table.py`): because the halves do not see each other, each becomes a table of its own: *what stands on the left → a state*, *what stands on the right → a state*. A third table says *(reading of the rules, left state, right state) → another reading*. The scores are added while the table is made, so the font adds nothing.
4. **The answers** (`answers.py`): the states come from the network, but what a pair of them reads as is counted anew in texts. An answer stays only if it saves errors by more than chance. It may also hide a ruby.
5. **The font** (`correct.py`): two more invisible cells behind the kanji that have a table hold the states.

## Making the table

You need everything of [../data/README.md](../data/README.md), a finished `build/furigana.ttf`, PyTorch, and sentences that neither the rules nor the tests have seen:

```bash
uv pip install --python .venv/bin/python torch
```

```bash
PY=.venv/bin/python; CLI="analyzer/target/release/mecari-cli build/analyzer-model.bin"; DB=path/to/jamdict.db; L=build/labelled.jsonl; R=gsub/data/review
OLD="build/web build/wiki build/wikipedia build/cc build/genre/news-pud build/genre/news-gsd"
curl -sSfL -r 0-40000000 -o build/wiki40b-new.tfrecord https://storage.googleapis.com/tfds-data/datasets/wiki40b/ja/1.3.0/wiki40b-train.tfrecord-00005-of-00016
for i in $(seq 0 11); do from=$((i * 3100000000 + 900000000)); curl -sSf -r $from-$((from + 9999999)) -o build/cc-new$i https://abeja-cc-ja.s3.ap-northeast-1.amazonaws.com/common_crawl_$i.jsonl; done
$PY gsub/data/wiki_text.py build/wiki40b-new.tfrecord 63000 build/raw-wikipedia $OLD
$PY gsub/data/wiki_text.py $(seq -f build/cc-new%g -s, 0 11) 63000 build/raw-cc $OLD
for x in wikipedia cc; do $CLI build/raw-$x.txt > build/raw-$x.rs.jsonl; $PY gsub/data/other_text.py label $L $DB build/raw-$x; done
$PY $R/review_apply.py $DB build/doubtful.json build/review.json $R/review_answers.json build/raw-wikipedia.jsonl=build/new-wikipedia.jsonl build/raw-cc.jsonl=build/new-cc.jsonl
```

Then:

```bash
sh gsub/rule-ml/make_table.sh
```

This writes `build/corrections.json`. It takes about 3 hours and 7 GB of memory: most of it goes into the font without the quarter and into the training. An interrupted run goes on where it stopped.

## Putting it into the font

```bash
sh gsub/rule-ml/build_font.sh
```

This writes `build/furigana-rule-ml.ttf` and `.woff2`, and checks on 1,000 sentences that the font does exactly what the table says. The same table gives the same font, except for the time stamp.

## What can be repeated exactly

- **Table → font:** yes. This code made the font of 2026-12-26 again from its table; only the time stamp differed.
- **Network → table:** nearly. From the network of that day it made the same table for 2,166 of the 2,167 kanji; for 子 a few contexts got another, equally good state.
- **Training:** no. The network of that day went on from the weights of earlier experiments. `make_table.sh` trains from nothing, so its table is a different and slightly weaker one:

| New web sentences, per kanji, wrong / no ruby | Whole lines | Chromium |
| --- | ---: | ---: |
| Rules font | 0.82 / 0.76% | 1.61 / 5.17% |
| Mixed font of 2026-12-26 | 0.71 / 0.55% | 1.40 / 5.07% |
| `make_table.sh`, 12 rounds of training | 0.77 / 0.67% | 1.39 / 5.30% |
| The same with `EPOCHS=30` (half an hour more) | 0.76 / 0.62% | 1.40 / 5.27% |

`START=net.pt` goes on from a trained network.

So this font, too, can only be brought back exactly from its saved table: `sh gsub/rule-ml/build_font.sh build/furigana.ttf corrections.json`, with the rules font it was made for. Table and weights are kept outside this repository, because they are made from texts whose licenses are not settled.

## Files

| File | Contents |
| --- | --- |
| `make_table.sh` | Runs the steps from `hold_out.py` to `answers.py`. Uses `learn.py` and `make_font.py` of [rule/](../rule/README.md) for the font without the quarter |
| `hold_out.py` | Sets aside a quarter of every text |
| `numbering.py` | Characters and readings as numbers |
| `places.py` | Every kanji with its surroundings, its reading, and what a font shows there |
| `network.py` | The network and its training |
| `contexts.py` | What the network says about every context met |
| `table.py` | Network → table |
| `answers.py` | Counts the answers and writes `corrections.json`; its head describes the format |
| `build_font.sh`, `correct.py` | Table + rules font → mixed font |
| `check/check_corrections.py` | The font against the table |

**Do not publish the inputs or `corrections.json`** before the licenses in [docs/gsub-data.md](../../docs/gsub-data.md) (in Japanese) are settled: like the font, the table is derived from those texts.
