# GSUB font

A font that shows furigana by itself, in ordinary browsers. The rules that choose the readings are in the font's GSUB table: no program, no neural network and no dictionary runs when text is shown.

**Not released yet.** The code is complete, but the licenses of the training data must be settled before a font is distributed ([docs/gsub-data.md](../docs/gsub-data.md), in Japanese). The training text and the built font are therefore not in this repository.

There are two fonts, kept apart:

| | Rules font | Network font |
| --- | --- | --- |
| How readings are chosen | About 630,000 rules | The same rules, then a [table of corrections](corrections/README.md) worked out with a neural network |
| Made by | `build_font.sh` | `correct_font.sh`, from a rules font and a table |
| File | `build/furigana.ttf` | `build/furigana-corrected.ttf` |
| Glyphs (the limit is 65,535) | 60,527 | 60,637 |
| Kanji with readings | 3,277 | 3,277 |
| WOFF2 | 5.04 MB | 5.87 MB |

Neither needs the other when text is shown. The [introduction page](https://21d4e.github.io/furigana-font/) describes the network font.

## How it works

1. **On your computer:** Mecari ([analyzer/](../analyzer/README.md)) reads about 480,000 sentences. From its readings, rules of the form "this kanji between these characters → this reading" are learned. A rule sees at most three characters on each side, four in all. Rules expected to be right less than 75% of the time show no ruby.
2. **In the font:** every kanji has one glyph per reading. Ten GSUB lookups choose between them: four carry numbers to the counters after them (3本 さんぼん), two hold the rules, and four place the ruby.
3. **Network font only:** a neural network, which runs only while the font is made, learns where the rules err. What it learned becomes a table in the font, looked up by four more lookups.

Details and diagrams: [docs/gsub-architecture.md](../docs/gsub-architecture.md) (in Japanese).

## How well it reads

Web pages with readings by people (KWDLC), share of the words that contain kanji, wrong ruby / no ruby:

| | Rules font | Network font |
| --- | ---: | ---: |
| The browser hands over whole lines (Safari) | 1.9 / 1.4% | 1.7 / 1.1% |
| Chromium, which hands over kanji and kana separately | 2.6 / 6.7% | 2.3 / 6.8% |

The corrections cost layout time (about 1.17 times) and hide a few more rubies in short, conversational sentences.

More results and the decisions behind the design: [docs/gsub-results.md](../docs/gsub-results.md) (in Japanese).

## Building the fonts

Run everything from the root of the repository. You need Python 3.12 or later and [uv](https://docs.astral.sh/uv/) (or pip).

```bash
uv venv .venv && uv pip install --python .venv/bin/python fonttools brotli uharfbuzz numpy
```

Make the inputs once, as described in [data/README.md](data/README.md). Then:

```bash
sh gsub/build_font.sh
```

This writes `build/furigana.ttf` and `build/furigana.ttf.woff2`. It takes about 70 minutes and 7 GB of memory. The same inputs give the same font, except for the time stamp in it.

For the network font, make the table as described in [corrections/README.md](corrections/README.md), then run `sh gsub/correct_font.sh`. It writes `build/furigana-corrected.ttf`.

## Checking the font

Does the font do what the rules say? This must report no difference:

```bash
.venv/bin/python gsub/check/check_rules.py build/furigana.ttf build/furigana-rules.json build/number_table.json build/labelled.jsonl
```

Compare a new font with an earlier one: names, single words, where the ruby lands, line breaks in the real Chromium, and speed (about 2 minutes; needs Linux, Node.js and Playwright's Chromium):

```bash
sh gsub/check/check_font.sh build/before.ttf build/furigana.ttf
```

## Files

| Path | Contents |
| --- | --- |
| `build_font.sh` | Runs the three steps below |
| `learn.py` | Step 1: text with readings → rules. Uses `crossfit.py` (how sure is a rule?), `complete.py` (known compounds), `names.py` and `doubt.py` (names) |
| `make_font.py` | Step 2: rules → font. Uses `machine.py` (state machines as GSUB lookups) and `number_machine.py` (numbers and counters) |
| `ruby_layout.py` | Step 3: ruby as glyphs of its own; long ruby leans over its neighbours. The numbers are in [ruby/](../ruby/README.md) |
| `correct_font.sh`, `correct.py` | The network font: puts the table of corrections into a rules font |
| `corrections/` | Makes that table with a neural network |
| `rules.py`, `views.py`, `kana.py`, `forked.py` | Shared: what a rule is, how browsers cut a line, spelling of long vowels, parallel work |
| `data/` | Makes the inputs: sentences, dictionary words, names |
| `data/review/` | Doubtful readings of the teacher and what a person decided about them |
| `check/` | Checks and measurements |

| Check | Measures |
| --- | --- |
| `check_rules.py` | The font against the rules it was made from |
| `check_corrections.py` | The corrected font against its table |
| `score_text.py` | The font and the teacher against readings by people |
| `compare_texts.py`, `lone_split.py` | Several fonts on the same texts; where two fonts differ |
| `names_check.py`, `words_check.py` | Whole names, single dictionary words |
| `ruby_check.py` | Size of the ruby, and whether two rubies meet |
| `wrap_check.py` | Readings in the real Chromium, on one line and wrapped |
| `chromium_ab.js` | Line widths and layout time of two fonts in Chromium |

## History

The experiments that led here are on the branch [`claude/vigilant-dirac-xahm93`](https://github.com/21d4e/furigana-font/tree/claude/vigilant-dirac-xahm93) (`prototype/design/`, `docs/design-stateful.md`).
