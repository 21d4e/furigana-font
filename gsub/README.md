# GSUB font

A font that shows furigana by itself, in ordinary browsers. The rules that choose the readings are in the font's GSUB table: no program, no neural network and no dictionary runs when text is shown.

**Not released yet.** The code is complete, but the licenses of the training data must be settled before a font is distributed ([docs/gsub-data.md](../docs/gsub-data.md), in Japanese). The training text and the built font are therefore not in this repository.

There are three fonts, kept apart:

| | Rules font | Mixed font | Machine-learning font |
| --- | --- | --- | --- |
| Folder | [rule/](rule/README.md) | [rule-ml/](rule-ml/README.md) | [ml/](ml/README.md) |
| How readings are chosen | About 630,000 rules | The same rules, then a table of corrections worked out with two small neural networks and much more text | Points worked out with the same two networks, which the font adds up, and a list of place names. One folder for each way to do it |
| Good for | The simplest to build and to understand | **The best readings; use this one if in doubt** | The fewest wrong rubies in sentences, and speed; more kanji stay without ruby |
| Made by | `rule/build_font.sh` | `rule-ml/build_font.sh`, from a rules font and the table | `ml/build_font.sh`, from the table of one of its models |
| File | `build/furigana.ttf` | `build/furigana-rule-ml.ttf` | `build/furigana-ml.ttf` |
| Glyphs (the limit is 65,535) | 60,559 | 60,801 | 47,654 |
| Kanji with readings | 3,277 | 3,277 | 3,275 |
| WOFF2 | 4.97 MB | 6.56 MB | 5.83 MB |
| Time to lay out text | 1 | about 1.2 | about 0.8 |

The folders are named after what chooses the readings: `rule/` rules, `ml/` machine learning, `rule-ml/` both. **The neural networks run on your computer, never in a font.** The mixed font contains the rules too: to build it you need a rules font first, and the networks of the machine-learning font. When text is shown, no font needs another. The [introduction page](https://21d4e.github.io/furigana-font/) describes the mixed font.

## How it works

1. **On your computer:** Mecari ([analyzer/](../analyzer/README.md)) reads about 480,000 sentences, and doubtful readings are checked and corrected. From these readings, rules of the form "this kanji between these characters → this reading" are learned. A rule sees at most three characters on each side, four in all. Rules expected to be right less than 75% of the time show no ruby. One kanji is exempt, 描: 描く is read かく or えがく, often with nothing near it to tell which, and either is understood. The rules font and the machine-learning font show the likelier one (`ALWAYS` in [common/rules.py](common/rules.py)).
2. **In the font:** every kanji has one glyph per reading. Ten GSUB lookups choose between them: four carry numbers to the counters after them (3本 さんぼん), two hold the rules, and four place the ruby.
3. **Mixed font:** two neural networks, which run only while the font is made, sort what stands beside a kanji into states. Which reading goes with which states is counted in 2.7 million more sentences, and becomes a table in the font that corrects the rules. Four more lookups read it.
4. **Machine-learning font:** the same networks and sentences, without the rules. The two sides of a kanji give points to its readings, and the font adds them up. 70,000 place names it would misread are written down whole. It has no rules and no steps for numbers.

Details and diagrams: [docs/gsub-architecture.md](../docs/gsub-architecture.md) (in Japanese).

## How well it reads

1,499 sentences (conversation, web, Wikipedia, news, novels) whose readings a person has checked, none of them used to make the fonts. Share of the words that contain kanji, wrong ruby / no ruby:

| | Rules font | Mixed font | Machine-learning font |
| --- | ---: | ---: | ---: |
| The browser hands over whole lines (Safari) | 1.7 / 2.0% | 1.3 / 1.7% | 0.7 / 3.6% |
| Chromium, which hands over kanji and kana separately | 3.2 / 8.5% | 2.6 / 9.7% | 2.1 / 11.5% |

The corrections of the mixed font hide a few more rubies in Chromium. The machine-learning font reads 87% of common words right when they stand alone, the others 97 to 98%.

Optional, for Chromium only: [helper/](helper/README.md), a bookmarklet or userscript that looks at the kana around a kanji and tells the font which reading to show. With it the mixed font of 26 December showed 1.9 / 1.8% instead of 2.3 / 6.8% on web pages; the present one has not been measured with it. The fonts work without it.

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

For the mixed font, make the networks as described in [ml/README.md](ml/README.md) and its table as described in [rule-ml/README.md](rule-ml/README.md), then:

```bash
sh gsub/rule-ml/build_font.sh
```

This writes `build/furigana-rule-ml.ttf` and `.woff2`.

The machine-learning font needs no rules font: [ml/README.md](ml/README.md).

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
| [rule-ml/](rule-ml/README.md) | The mixed font: its table, and the table → font. It uses the networks of `ml/` |
| [ml/](ml/README.md) | The machine-learning font: the two networks, one folder for each model, and the table → font. It uses some programs of `rule-ml/` |
| `common/` | Used by all: `rules.py` (what a rule is), `views.py` (how browsers cut a line), `kana.py` (spelling of long vowels), `forked.py` (parallel work), `ruby_layout.py` (the last step of every font: ruby as glyphs of its own; long ruby leans over its neighbours. The numbers are in [ruby/](../ruby/README.md)) |
| [data/](data/README.md) | Makes the inputs: sentences, dictionary words, names |
| `data/review/` | Doubtful readings of the teacher and what a person decided about them |
| `check/` | Checks and measurements for any of them |

| Check | Measures |
| --- | --- |
| `rule/check/check_rules.py` | The rules font against its rules |
| `rule-ml/check/check_corrections.py` | The mixed font, and the machine-learning font of `ml/count-transformer/` or `ml/vq/`, against their tables |
| `ml/adding/check_font.py` | The machine-learning font of `ml/adding/` against its sums |
| `check/check_font.sh` | Two fonts side by side: names, words, ruby, Chromium and speed |
| `check/score_text.py` | The font and the teacher against readings by people |
| `check/compare_texts.py`, `lone_split.py` | Several fonts on the same texts; where two fonts differ |
| `check/names_check.py`, `words_check.py` | Whole names, single dictionary words |
| `check/ruby_check.py` | Size of the ruby, and whether two rubies meet |
| `check/wrap_check.py` | Readings in the real Chromium, on one line and wrapped |
| `check/chromium_ab.js` | Line widths and layout time of two fonts in Chromium |

## History

The experiments that led here are on the branch [`claude/vigilant-dirac-xahm93`](https://github.com/21d4e/furigana-font/tree/claude/vigilant-dirac-xahm93) (`prototype/design/`, `docs/design-stateful.md`).
