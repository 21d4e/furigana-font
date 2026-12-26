# Rules font (`rule`)

The readings come from about 630,000 rules of the form "this kanji between these characters → this reading". They are learned from sentences that Mecari has read, and written into the font as GSUB lookups. No neural network takes part.

The [network font](../rnn/README.md) is this font plus a table of corrections. The [network-only font](../rnn-only/README.md) does without the rules.

## Building

Make the inputs as described in [../data/README.md](../data/README.md). Then, from the root of the repository:

```bash
sh gsub/rule/build_font.sh
```

This writes `build/furigana.ttf` and `.woff2` in about 70 minutes, with 7 GB of memory. Beside them it leaves `build/furigana-rules.json` (the rules) and `build/furigana-plain.ttf` (the font before `ruby_layout.py`), which the check and the network font read.

## Files

| File | Contents |
| --- | --- |
| `build_font.sh` | Runs the steps below |
| `learn.py` | Step 1: text with readings → rules. Uses `crossfit.py` (how sure is a rule?), `complete.py` (known compounds), `names.py` and `doubt.py` (names) |
| `make_font.py` | Step 2: rules → font. Uses `machine.py` (state machines as GSUB lookups) and `number_machine.py` (numbers and counters) |
| `../common/ruby_layout.py` | Step 3: ruby as glyphs of its own |
| `check/check_rules.py` | The font against the rules it was made from |

How it works, how well it reads and how to compare two fonts: [../README.md](../README.md).
