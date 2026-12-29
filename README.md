# furigana-font

Fonts that show furigana (readings) above the kanji in Japanese text. The aim is that choosing the font is enough: the text itself needs no markup.

![The Wasm font](wasm/images/sample.png)

## Two fonts

There are two separate fonts, which find the readings in different ways. The two methods are never combined in one font.

| | Wasm font | GSUB font |
| --- | --- | --- |
| Status | **Available** ([wasm/](wasm/README.md)) | **Code only** ([gsub/](gsub/README.md)); no font is released until the licenses of the training data are settled |
| Purpose | Demonstration | Meant for distribution |
| How it works | Runs the model that decides the readings ([Mecari](https://github.com/google/mecari)) as WebAssembly inside the font | Holds the rules that decide the readings in the font's GSUB table |
| Where it works | Only with a HarfBuzz built with the Wasm shaper; not in ordinary browsers | Ordinary browsers |

## How the Wasm font works

Mecari's model runs as WebAssembly inside the font. When an application shapes text, HarfBuzz runs the program in the font, which decides the readings and places them above the kanji. Nothing is sent over the network.

<img src="wasm/images/architecture.png" width="600" alt="The application passes the text and the font to HarfBuzz. HarfBuzz runs the program inside the font as WebAssembly: it receives the text, runs Mecari's model with the analyzer to decide the readings, calls back to HarfBuzz's OpenType shaper to lay out the text, measures the free space and places the ruby in it, and returns the glyphs and their positions. The application draws them.">

The analyzer is not Mecari's own program but a rewrite of its core in Rust ([analyzer/](analyzer/README.md)). Without the Wasm shaper, as in ordinary browsers, the program does not run and the text appears without ruby.

## Trying the Wasm font

1. Build the font: [Building the font](wasm/README.md#building-the-font).
2. Build a HarfBuzz with the Wasm shaper, which is off by default: [Enabling the Wasm shaper in HarfBuzz](wasm/README.md#enabling-the-wasm-shaper-in-harfbuzz).
3. Draw some text:

   ```bash
   build/harfbuzz/bin/hb-view --font-size=64 --margin=48,16,16,16 -o build/out.png \
     build/furigana-wasm.ttf '今日は東京で美味しい寿司を食べた。'
   ```

## Folders

| Path | Contents |
| --- | --- |
| [analyzer/](analyzer/README.md) | The analyzer (Rust) that splits text into words and gives their readings with Mecari's model, and the converter for that model. Shared by both fonts: the Wasm font contains it, and the GSUB font uses it as the teacher its rules are made from |
| [wasm/](wasm/README.md) | The Wasm font and its checks |
| [gsub/](gsub/README.md) | The GSUB font in three versions: [rule/](gsub/rule/README.md) (rules only), [rule-ml/](gsub/rule-ml/README.md) (rules, corrected by a table made with a neural network) and [ml/](gsub/ml/README.md) (no rules: the font adds up points; light and fast). [helper/](gsub/helper/README.md) is an optional program for Chromium |
| [ruby/](ruby/README.md) | How ruby looks, the same in both fonts, how far it may reach in each, and a check of both |
| [docs/](docs) | Research and measurements (in Japanese) |
| `build/` | Downloads and built fonts; not in Git |

All fonts follow the same layout: `build_font.sh` in `wasm/`, `gsub/rule/`, `gsub/rule-ml/` or `gsub/ml/` builds the font, and `check/` beside it checks it (the fonts of `gsub/ml/` are checked while they are built). `gsub/check/` compares any two GSUB fonts.

## License

- No license has been chosen yet for the repository as a whole.
- `analyzer/` is a rewrite in Rust of parts of Mecari (Copyright Google LLC, Apache License 2.0); see [analyzer/LICENSE](analyzer/LICENSE).
  One part comes from FarmHash (MIT); see [analyzer/LICENSE-farmhash](analyzer/LICENSE-farmhash).
- The built fonts contain Sawarabi Mincho (SIL Open Font License 1.1) and Mecari's model (Apache License 2.0). The Wasm font also contains
  Unicode tables from ICU (Unicode License) and Rust libraries (talc and others, MIT). Include these notices when you distribute a font.
- The GSUB font is made from texts and dictionaries with licenses of their own, which are not settled yet; see [docs/gsub-data.md](docs/gsub-data.md) (in Japanese) before you distribute it.
