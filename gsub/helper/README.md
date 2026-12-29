# Helper for Chromium (optional, trial)

The GSUB fonts work without this. The helper is an extra for people who read in Chrome, Edge or another Chromium browser and want readings that fit the okurigana.

Chromium cuts a line where kanji and kana meet and hands the font each piece by itself. Of 行った the font sees only 行, so it cannot know whether to show い or おこな. No font can change this. The helper is a small program in the page: it looks at the kana around a kanji and tells the font which of its readings to show. **No character of the text changes**, so copying and searching get the same text.

Safari hands the font whole lines and needs no helper. How to install it: [docs/helper.md](../../docs/helper.md) (in Japanese).

## How well it reads

Share of the words that contain kanji, wrong ruby / no ruby, against readings by people, with the [mixed font](../rule-ml/README.md) in Chromium (computed):

| | Without the helper | With the helper | Whole lines (Safari) |
| --- | ---: | ---: | ---: |
| Web pages (KWDLC) | 2.3 / 6.8% | 1.9 / 1.8% | 1.7 / 1.1% |
| News and blogs (GSD) | 2.7 / 6.8% | 2.2 / 2.0% | 2.1 / 1.5% |

Measured with the mixed font of 26 December 2026; the present one has not been measured with the helper yet. The other two fonts, and what was measured in a real Chromium: [docs/gsub-results.md](../../docs/gsub-results.md) (in Japanese).

## How it works

1. **The font** (`number_font.py`) gets one more lookup, before all others. `font-feature-settings: "salt" 3` on one kanji shows the third entry of its list: 1 is no ruby, 2 and up are its readings. Without the feature the font reads as before.
2. **The table** (`pairs.py`) says which numbers a run of kanji needs before which kana. It is made from the font's own answers: the training sentences are read whole and cut as Chromium cuts them, and an entry is kept where the two differ and the kana settle it. About 9,000 entries, 123 KB.
3. **The program** (`helper.js`) puts those kanji in a `<furi-n>` element with the number. `page.js` sets a page in the installed font, watches for text added later, and removes everything again. In Safari it only sets the font.
4. **The packages** (`pack.py`): a bookmarklet for the page you are on, and a userscript for every page.

## Building

You need a font with its `.names.json`, as `build_font.sh` of any version leaves it, and the sentences of [../data/README.md](../data/README.md). From the root of the repository:

```bash
sh gsub/helper/build.sh
```

This takes the mixed font, `build/furigana-rule-ml.ttf`; give another font as the argument. It writes to `build/helper/` in about 5 minutes:

| File | Contents |
| --- | --- |
| `FuriganaTrial.ttf` | The font with numbered readings, named "Furigana Trial" |
| `furigana.user.js` | The userscript |
| `使い方.html` | The bookmarklet as a link to drag, with short instructions |
| `pairs.json` | The table |

**The numbers belong to one font.** When the font changes, build all of it again. The font and the table are made from the training text, so they are not in this repository; see [docs/gsub-data.md](../../docs/gsub-data.md).

## Checks

The numbers, the font without them, and the table on 2,000 sentences it was not made from (about a minute):

```bash
.venv/bin/python gsub/helper/check/check_font.py build/helper/FuriganaTrial.ttf build/furigana-rule-ml.ttf build/helper/pairs.json build/labelled.jsonl:130000:132000
```

The bookmarklet and the userscript in Chromium, once the font is installed:

```bash
node gsub/helper/check/check_page.js build/helper build/helper/shots
```

## Known limits

- Not tried: a userscript manager such as Tampermonkey (its script was put into pages directly), and Firefox.
- The helper wraps kanji in elements. Pages that manage their own text, such as those made with React, may misbehave.
- A line that breaks inside a word can still change a reading.
- A few kanji have more readings than numbers (255), and 17 readings of rare kanji cannot be chosen by number.
