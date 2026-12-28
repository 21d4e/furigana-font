# GSUB font

A font that shows furigana by itself, in ordinary browsers. The rules that choose the readings are in the font's GSUB table: no program, no neural network and no dictionary runs when text is shown.

**Not released yet.** The code is complete, but the licenses of the training data must be settled before a font is distributed ([docs/gsub-data.md](../docs/gsub-data.md), in Japanese). The training text and the built font are therefore not in this repository.

There are three fonts, kept apart:

| | Rules font | Network font | Network-only font |
| --- | --- | --- | --- |
| Folder | [rule/](rule/README.md) | [rnn/](rnn/README.md) | [net-only/](net-only/README.md) |
| How readings are chosen | About 630,000 rules | The same rules, then a table of corrections worked out with a neural network (an RNN) | Only a table worked out with two small neural networks |
| Good for | The simplest to build and to understand | **The best readings; use this one if in doubt** | Speed, and few wrong rubies; more kanji stay without ruby |
| Made by | `rule/build_font.sh` | `rnn/build_font.sh`, from a rules font and the table | `net-only/build_font.sh`, from its table |
| File | `build/furigana.ttf` | `build/furigana-corrected.ttf` | `build/furigana-net-only.ttf` |
| Glyphs (the limit is 65,535) | 60,527 | 60,637 | 43,540 |
| Kanji with readings | 3,277 | 3,277 | 3,275 |
| WOFF2 | 5.04 MB | 5.87 MB | 5.34 MB |
| Time to lay out text | 1 | about 1.17 | about 0.4 |

The folders `rnn/` and `net-only/` are named after the networks that make their tables: an RNN for the network font, two others for the network-only font. **They run on your computer, never in a font.** The network font contains the rules too: to build it you need a rules font first. When text is shown, no font needs another. The [introduction page](https://21d4e.github.io/furigana-font/) describes the network font.

## How it works

1. **On your computer:** Mecari ([analyzer/](../analyzer/README.md)) reads about 480,000 sentences. From its readings, rules of the form "this kanji between these characters → this reading" are learned. A rule sees at most three characters on each side, four in all. Rules expected to be right less than 75% of the time show no ruby.
2. **In the font:** every kanji has one glyph per reading. Ten GSUB lookups choose between them: four carry numbers to the counters after them (3本 さんぼん), two hold the rules, and four place the ruby.
3. **Network font:** a neural network, which runs only while the font is made, learns where the rules err. What it learned becomes a table in the font, looked up by four more lookups.
4. **Network-only font:** another network learns to read without the rules. The font has its table, but no rules and no steps for numbers.

Details and diagrams: [docs/gsub-architecture.md](../docs/gsub-architecture.md) (in Japanese).

## How well it reads

Web pages with readings by people (KWDLC), share of the words that contain kanji, wrong ruby / no ruby:

| | Rules font | Network font | Network-only font |
| --- | ---: | ---: | ---: |
| The browser hands over whole lines (Safari) | 1.9 / 1.4% | 1.7 / 1.1% | 1.2 / 2.5% |
| Chromium, which hands over kanji and kana separately | 2.6 / 6.7% | 2.3 / 6.8% | 1.6 / 9.7% |

The corrections of the network font hide a few more rubies in short, conversational sentences. The network-only font reads 86% of common words right when they stand alone, the others 98%.

Optional, for Chromium only: [helper/](helper/README.md), a bookmarklet or userscript that looks at the kana around a kanji and tells the font which reading to show. With it the network font shows 1.9 / 1.8% on the same pages. The fonts work without it.

More results and the decisions behind the design: [docs/gsub-results.md](../docs/gsub-results.md) (in Japanese).

## Building the fonts

Run everything from the root of the repository. You need Python 3.12 or later and [uv](https://docs.astral.sh/uv/) (or pip).

```bash
uv venv .venv && uv pip install --python .venv/bin/python fonttools brotli uharfbuzz numpy
```

Make the inputs once, as described in [data/README.md](data/README.md). Then:

```bash
sh gsub/rule/build_font.sh
```

This writes the rules font, `build/furigana.ttf` and `.woff2`. It takes about 70 minutes and 7 GB of memory. The same inputs give the same font, except for the time stamp in it.

For the network font, make its table as described in [rnn/README.md](rnn/README.md), then:

```bash
sh gsub/rnn/build_font.sh
```

This writes `build/furigana-corrected.ttf` and `.woff2`.

The network-only font needs no rules font: [net-only/README.md](net-only/README.md).

## Checking the font

Does the rules font do what the rules say? This must report no difference (the two others are checked by their `build_font.sh`):

```bash
.venv/bin/python gsub/rule/check/check_rules.py build/furigana.ttf build/furigana-rules.json build/number_table.json build/labelled.jsonl
```

Compare a new font with an earlier one: names, single words, where the ruby lands, line breaks in the real Chromium, and speed (about 2 minutes; needs Linux, Node.js and Playwright's Chromium):

```bash
sh gsub/check/check_font.sh build/before.ttf build/furigana.ttf
```

## Files

| Path | Contents |
| --- | --- |
| [rule/](rule/README.md) | The rules font: text with readings → rules → font |
| [rnn/](rnn/README.md) | The network font: the network, its table, and the table → font |
| [net-only/](net-only/README.md) | The network-only font: its network, its table, and the table → font. It uses some programs of `rnn/` |
| `common/` | Used by all: `rules.py` (what a rule is), `views.py` (how browsers cut a line), `kana.py` (spelling of long vowels), `forked.py` (parallel work), `ruby_layout.py` (the last step of every font: ruby as glyphs of its own; long ruby leans over its neighbours. The numbers are in [ruby/](../ruby/README.md)) |
| [data/](data/README.md) | Makes the inputs: sentences, dictionary words, names |
| `data/review/` | Doubtful readings of the teacher and what a person decided about them |
| `check/` | Checks and measurements for any of them |

| Check | Measures |
| --- | --- |
| `rule/check/check_rules.py` | The rules font against its rules |
| `rnn/check/check_corrections.py` | The network font and the network-only font against their tables |
| `check/check_font.sh` | Two fonts side by side: names, words, ruby, Chromium and speed |
| `check/score_text.py` | The font and the teacher against readings by people |
| `check/compare_texts.py`, `lone_split.py` | Several fonts on the same texts; where two fonts differ |
| `check/names_check.py`, `words_check.py` | Whole names, single dictionary words |
| `check/ruby_check.py` | Size of the ruby, and whether two rubies meet |
| `check/wrap_check.py` | Readings in the real Chromium, on one line and wrapped |
| `check/chromium_ab.js` | Line widths and layout time of two fonts in Chromium |

## History

The experiments that led here are on the branch [`claude/vigilant-dirac-xahm93`](https://github.com/21d4e/furigana-font/tree/claude/vigilant-dirac-xahm93) (`prototype/design/`, `docs/design-stateful.md`).
