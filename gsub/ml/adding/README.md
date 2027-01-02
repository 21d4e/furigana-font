# Machine-learning font, model `adding`

The default model of the machine-learning font. **The font itself does a small sum**: what stands on the left of a kanji gives points to each reading, what stands on the right gives points too, and the reading with the most points wins. How to build: [../README.md](../README.md#building).

[count-transformer/](../count-transformer/README.md) instead writes down an answer for every pair of a left and a right side. For that it must treat many contexts alike, and a pair hardly ever met gets whatever the networks say of it. A sum needs only one row of points for each side, so every context keeps its own.

## How the points are learnt

`make_table.sh` runs these steps. All of it happens on your computer.

1. **Contexts** (`number_contexts.py`): the one or two characters on a side that are worth telling apart, as the two networks of [../common/train.py](../common/train.py) see them. Rare characters are known only by one of 64 groups.
2. **Counting** (`count.py`): how every kanji is read for each pair of contexts, in the same sentences and words as for the other models.
3. **Learning** (`learn.py`): points for six readings of each kanji (if it has more: the five most usual and "any other"), so that the sums give the counted readings. Where little was counted, the networks answer.
4. **Learning again** (`refine.py`): contexts that know the neighbour only by its group learn once more, from 17 million different places of the texts one by one and 4 million places with a neighbour drawn at random. The points of all other contexts stay. **This step brought most of the gain.**
5. **Whole numbers** (`whole_numbers.py`): points from 0 to 11. A reading is shown if it leads by 3; for 描, whatever its lead (`ALWAYS` in `../../common/rules.py`).
6. **Exceptions** (`exceptions.py`): 137,675 pairs for which counting says something else than the sum are written down with their answer. Everything the font needs then goes into one file, `build/readings.pkl`.

## Place names are kept whole

Points learn little from a name that is met once, and Japan has tens of thousands of place names. So names the points misread are written into the font as they are: 福生 is ふっさ, 福島市本町 is ふくしましもとまち. `whole_names.py` picks them when the font is built, from the names of `../../data/place_names.py` (address data of Geolonia, CC BY 4.0: **whoever passes the font on has to name the source**):

- about 42,900 names of cities and towns: those the points misread, alone or in a sentence, and all cities and wards. Only names with one reading; not those written like a common word that is read otherwise, and not those that are mostly something else in the checked sentences.
- about 29,000 more, among them 21,400 of city and town in a row, where the town alone could be read in several ways or is still misread, and longer names that hold a shorter one.
- A name of two characters counts only where no other kanji touches it, except those that go with a place (市, 町, 駅 …).
- The last character of 三春町 (みはるまち) is left to the points before 長, 立 and the like: 三春町長 is みはるちょうちょう.

The base font has no glyphs for some characters, so 1,085 of 71,879 names are left out.

## How the font adds

Behind each kanji stand six invisible glyphs of no width, three for each side. Each holds the points of two readings.

1. The left and the right side write their points into these glyphs.
2. If the text has a name of the list there, the kanji get its readings, and the steps 3 to 5 leave them alone. The longest name wins.
3. If the six glyphs are an exception, its answer is taken.
4. Else a glyph of the left before its partner on the right is replaced by the result: the better of the two readings, its sum and its lead. That is an addition table of 144 × 144 entries, the same for all kanji. Three of these results, compared with each other, leave the winner.
5. The kanji gets the winner's ruby if the lead is enough, or if it is 描.

`check_font.py` does the same outside the font and compares every kanji; `../build_font.sh` runs it.

## Against `count-transformer`

- **Better:** fewer wrong rubies in sentences (0.70 instead of 0.96% of the words, whole lines), more names and single words right, and, thanks to the list, far more place names.
- **Worse:** laying out text takes about twice as long; the font is a little larger; unknown names are read wrong slightly more often, 11.6 instead of 10.7% (place names 13.5 instead of 12.6%).

All numbers: [docs/gsub-results.md](../../../docs/gsub-results.md) (in Japanese).

Tried and left out: more points for rare neighbours (one or several codes for each character). They cost up to 1.3 million more numbers and changed almost nothing.
