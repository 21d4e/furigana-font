# How ruby looks and where it goes

Both fonts draw ruby alike: the same size, height and line height. The GSUB font chooses its place among shapes made in advance; the Wasm font works the place out from the free space in each line.
The numbers are in `ruby_style.py`; change them there and build both fonts again.

Lengths are parts of an em, the size of the text.

## In both fonts

- **The text never moves.** Ruby does not change the width of a line. If it is too wide, the ruby gives way.
- **Size:** kana are half the size of the text and stand 0.94 above its baseline. The line height above the baseline becomes 1.4, so that lines have room for them.
- **Ruby wider than its characters** (three or more kana over one kanji) reaches over the neighbours and is made narrower (not lower), in the order below. Two rubies never meet.
- **Ruby narrower than its characters** stands in the middle. Over several characters (今日 きょう) the kana move apart to fill the width, but no further than 1.6 times their own width from one to the next.

Which characters get ruby, and which reading, is each font's own business.

## How far long ruby reaches

| | GSUB font: a fixed distance | Wasm font: what is free |
| --- | --- | --- |
| In which order | Reaches first; what still does not fit is made narrower | Is first made narrower, down to 80%, so that it reaches less far; then reaches; what still does not fit is made narrower again |
| Over kana, punctuation, digits | 0.25 | As much as it still needs, up to 0.5 (one kana of ruby) |
| Over a kanji without ruby, or with ruby of one kana | 0.25 | Up to 0.25 |
| Over characters with longer ruby | 0 | 0 |
| Past the end of what the font sees | 0.0625 to the left, 0.1875 to the right | The same |
| One side has too little room | The other side stays as it is | The other side gives more, so the ruby moves off the middle |
| Two long rubies want the same space | Each has its 0.25 | They share it, and leave 0.125 between them if there is room |
| Long ruby over several characters | Stays over its characters | Reaches like any other |
| Readings that are rare in the training text | Stay over their kanji: the font has no glyph numbers left for more shapes | Reach like any other |

The code is `gsub/common/ruby_layout.py`, and `reaches` in `wasm/src/lib.rs`. A shaper cannot make a glyph narrower, so the Wasm font holds each kana in 46 widths, from 100% down to 10% in steps of 2%.

The Wasm font puts one ruby over a whole word (学校 がっこう), unless the word mixes kanji and kana; the GSUB font puts one over each kanji (がっ, こう).

## Checking

```bash
.venv/bin/python ruby/check.py build/furigana.ttf build/furigana-wasm.ttf build/check eval num2000 stress
```

Where both fonts show the same reading over the same characters, it has to have the same size and height, and may be narrower in the Wasm font only down to those 80%.
The check also fails if the Wasm font changes the width of a line, or if two of its rubies meet, or one reaches too far or without having become narrower first.
`wasm/check/check_model.sh` prepares `build/check` and runs this too if `build/furigana.ttf` is there. For the GSUB font alone there is `gsub/check/ruby_check.py`.
