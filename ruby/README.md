# How ruby looks and where it goes

The rules both fonts follow. The numbers are in `ruby_style.py`; change them there and build both fonts again.

## The rules

Lengths are parts of an em, the size of the text.

- **The text never moves.** Ruby does not change the width of a line. If it is too wide, the ruby gives way.
- **Size:** kana are half the size of the text and stand 0.94 above its baseline. The line height above the baseline becomes 1.4, so that lines have room for them.
- **Over one kanji:** ruby stands in the middle. Three or more kana are wider than the kanji, so they reach over the neighbours, and what still does not fit is made narrower (not lower).

  | Neighbour | How far ruby may reach |
  | --- | --- |
  | Kana, punctuation, a kanji without ruby or with ruby of one kana | 0.25 |
  | Any character under ruby of two or more kana, or that shares its ruby with another | 0 |
  | None (the end of what the font sees), or one narrower than 0.5, such as a space | 0.0625 to the left, 0.1875 to the right |

  A kanji with ruby of one kana has 0.25 free on each side, so two rubies never meet.
- **Over several characters** (今日 きょう): kana move apart to fill the width, but no further than 1.6 times their own width from one to the next, and stay in the middle.

Which characters get ruby, and which reading, is each font's own business.

## Where the fonts differ

The rules are shared, and so is the drawing of the kana. The placement is written twice, because the fonts work in different ways: the GSUB font can only choose between
finished shapes, so `gsub/ruby_layout.py` draws them in advance; the Wasm font computes positions while it shapes (`wasm/src/lib.rs`), with the numbers `wasm/make_font.py` writes into it.
That leaves these differences:

| | GSUB font | Wasm font |
| --- | --- | --- |
| Long ruby over several characters | Stays over its characters | May reach over the neighbours, as over one kanji |
| Readings that are rare in the training text | Stay over their kanji: the font has no glyph numbers left for more shapes | Reach over like all others |
| 学校 がっこう | Two rubies, がっ and こう, one per kanji | One ruby over the word, unless the word mixes kanji and kana |
| Width of narrow kana | Exact | One of 84 widths, at most 2% of the full width too narrow |

## Checking

```bash
.venv/bin/python ruby/check.py build/furigana.ttf build/furigana-wasm.ttf build/check eval num2000 stress
```

This compares where the two fonts put the same reading over the same characters, and fails if the places differ, if the Wasm font changes the width of a line, or if two of its rubies meet.
`wasm/check/check_model.sh` prepares `build/check` and runs this too if `build/furigana.ttf` is there. For the GSUB font alone there is `gsub/check/ruby_check.py`.
