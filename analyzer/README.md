# Reading analyzer (mecari-rs)

Splits Japanese text into words and gives their readings, using Mecari's model.
It is a rewrite of the core of [Mecari](https://github.com/google/mecari)'s reading inference in Rust without the standard library (`no_std`).
It reads a file converted from Mecari's model `mecari_readings.bin`, and does not depend on any font.

The analyzer is the only part that needs maintenance: Mecari's updates are followed by replacing the model ([wasm/check/](../wasm/check/README.md)).

## Usage

Run these at the top of the repository. First build the tools that convert the model (Linux, once):

```bash
sudo apt-get install -y libabsl-dev libmarisa-dev libicu-dev
sh analyzer/tools/build_tools.sh
```

Convert the model. `model.txt` names the one to use, from Mecari's [releases](https://github.com/google/mecari/releases).
`wasm/build_font.sh` does the same.

```bash
TAG=$(cat analyzer/model.txt)
curl -sSfL -o build/$TAG.bin https://github.com/google/mecari/releases/download/$TAG/mecari_readings.bin
python3 analyzer/tools/convert.py build/$TAG.bin build/tools build/analyzer-model.bin
```

Give readings to a file with one sentence per line:

```bash
(cd analyzer && cargo build --release --features std)
analyzer/target/release/mecari-cli build/analyzer-model.bin lines.txt > tokens.jsonl
```

## Files

| File | Role |
| --- | --- |
| `src/model.rs` | The sections of the converted file, reading flatbuffers, Elias-Fano (gloop), FarmHash32, scoring (feature index and 8-bit weights) |
| `src/dict.rs` | The dictionary (finds candidates by prefix in the word list) and decoding of the readings |
| `src/unicode.rs` | Character properties (ICU's tables), Mecari's character categories, normalization (NFKC/NFC, replacements, rewrites) |
| `src/analyze.rs` | Where text may be split; candidates from the dictionary, numbers, iteration marks and unknown words; removal of candidates; sound changes of counters; features and scores; Viterbi |
| `src/semiotic.rs` | Finds numbers (including kanji numerals, digit grouping and decimals) and reads them (integers, digit by digit, decimals) |
| `src/money.rs` | Amounts of money (100円, ＄5.25, 3.5億ドル, 5千〜1万円): finds currency symbols and reads units and subunits |
| `src/time.rs` | Times (19:30, 7:15 p.m., 18:00 JST, 9:00 UTC+9) and ratios (3:1). The time zone table comes from the model |
| `src/date.rs` | Fractions (1/2, 1 1/2, ½, 1¾) and dates (12/25, 2026/12/18, H31.4.30, 1990, 2000). "1/2" gets both a fraction and a date as candidates, and the score decides |
| `src/suffix.rs` | Rules for counters (3本 さんぼん, 6人 ろくにん, 1日 ついたち and so on), read directly from Mecari's rule table |
| `src/bin/cli.rs` | Analyzes one sentence per line and prints JSON (`--features std`). `DEBUG=1` also prints candidates and features |
| `tools/convert.py` | Converts Mecari's model. Stops if the model has a format it does not know |
| `tools/dump_dict.cc`, `tools/dump_trie.cc`, `tools/gen_unicode.cc`, `tools/build_tools.sh` | Tools for the conversion: they write out Mecari's dictionary, the salient words of the features, the currency and time zone symbols, and ICU's tables |
| `check/check_upstream.py`, `check/upstream.txt` | Checks whether the parts of Mecari's program that the analyzer was written from have changed |
| `check/check_demo.py`, `check/ask_demo.js` | Checks that the readings match the public demo, which runs Mecari's own program |

## What is left out

Of Mecari's semiotic classes, numbers (integers, digit by digit, decimals), counters, money, times, ratios, fractions and dates are included. Not included are
numbers with a base prefix such as "0x"; URLs, telephone numbers and the like, and their features;
turning Latin letters into kana (foreign_to_kana); emoji; NFKC conversion of unknown words; and the handling of spaces inside a sentence.
Case is handled by lowercasing instead of Unicode's full conversion.
Readings are given per word; Mecari's model that divides a reading among single kanji is not used.

## License

Written in Rust from the source of Mecari (Copyright Google LLC, Apache License 2.0). The head of each file in `src/` and `check/upstream.txt` say which files it follows. The full license is in [LICENSE](LICENSE).
Some parts come from gloop and subako-nlp (both Google, Apache License 2.0), and the hash function in `src/model.rs` from FarmHash (MIT, [LICENSE-farmhash](LICENSE-farmhash)).
