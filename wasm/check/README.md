# Replacing the model, and the checks

Only the analyzer is maintained; Mecari's updates are followed by replacing the model. Whether a reading is good is the model's business and is not checked here.
What is checked is that the analyzer has not fallen behind Mecari's program, and that there are no mistakes in the letters.

## Preparation

In addition to the preparation in [wasm/README.md](../README.md#building-the-font), build once the HarfBuzz (with the Wasm shaper) and the instruction counter that the checks use.
This needs git, cmake, ninja, meson and a C/C++ compiler, and takes a few minutes.

```bash
sh wasm/check/build_runtime.sh
```

It goes into `build/runtime` (`PREFIX` changes that). This HarfBuzz is only for the checks and has no `hb-view`; to try the font by hand, see [Enabling the Wasm shaper in HarfBuzz](../README.md#enabling-the-wasm-shaper-in-harfbuzz).
The comparison with the public demo also needs Playwright for Node.js and Chromium.

## Running the checks

```bash
sh wasm/check/check_model.sh
```

This builds `build/furigana-wasm.ttf` with the model of the newest release and checks it (about a minute and a half). Add a name such as `models-20261223` to use that model.
The exit code is 1 if any check fails.

| Check | Fails when | What to do |
| --- | --- | --- |
| Mecari's program | A file in `analyzer/check/upstream.txt` has changed since the commit the analyzer follows. Prints the commits and files | Read the changes, follow them in the analyzer (or leave it, if they do not matter), and move the commit in `upstream.txt` |
| Model format | The model has fields the analyzer does not know, or another feature version. Stops here | Make the analyzer follow the new format, and update `FIELDS` and `FEATURE_VERSION` in `convert.py` |
| Letters | The text changed, a reading contains something other than kana, a kanji lost its ruby, ruby is over the wrong characters or over digits, symbols or emoji, or ruby collides | Fix the analyzer or the way the font is made |
| Ruby | Only if the GSUB font `build/furigana.ttf` is there: the same ruby has another size or height or is narrower, reaches too far or meets another, or the text changed its width | Fix the placement: [ruby/README.md](../../ruby/README.md) |
| Public demo | Of 300 sentences read one at a time, words are split differently, or words of kanji and digits read differently | The analyzer does something other than Mecari. Fix it |

If the demo runs another model, the two cannot be compared; the check says so and fails.
Changes in the libraries Mecari uses (gloop, subako_nlp, ICU) are not watched. If they affect the readings, the comparison with the demo shows it.

## Sets of sentences

| Set | Sentences | Contents |
| --- | --- | --- |
| eval | 1,000 | Sentences from Tatoeba |
| num2000 | 2,000 | Tatoeba sentences with numbers |
| money900 | 900 | Every Tatoeba sentence with an amount of money (up to 120 characters) |
| datetat58 | 58 | Every Tatoeba sentence with the form of a fraction or date |
| time1000 | 1,000 | Generated: times, seconds, a.m./p.m., time zones, offsets, ranges, ratios |
| date1000 | 1,000 | Generated: fractions, dates, eras, lists of years |
| stress | 3,559 | Rows of kanji and symbols, squared characters such as ㍿ and ㌘, variant forms, emoji, spaces, long sentences |

Tatoeba's sentences are under CC BY 2.0 FR, so only their IDs are kept here (`sets/`), and the text is taken from Tatoeba's download. The IDs come from the Japanese download of 2026-12-18.
Sentences deleted from Tatoeba since then are skipped with a warning. The generated sentences use a fixed random seed, so they are always the same.

## Files

| File | Role |
| --- | --- |
| `check_model.sh` | Runs all the checks above |
| `check_text.py`, `ruby.py` | Look in the shaped text for ruby that is missing, misplaced or colliding, and for damage to the text |
| `make_sets.py`, `sets/` | Write out the sets of sentences |
| `build_runtime.sh` | Builds WAMR 2.4.3 and HarfBuzz at the commits the [measurements](../../docs/wasm-experiments.md) were made with |
| `shape_json.c` | Shapes sentences with the font and prints the glyphs |
| `meter.c` | Runs the font's Wasm without HarfBuzz and prints the ruby's positions, instruction counts and time |
