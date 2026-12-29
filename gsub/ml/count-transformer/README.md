# Machine-learning font, model `count-transformer`

The default model of the machine-learning font. The table comes from two small neural networks, a counting network and a Transformer. The model [vq/](../vq/README.md) starts from here; the [mixed font](../../rule-ml/README.md) uses the networks and states made here. How to build: [../README.md](../README.md#building).

1. **The networks** (`../common/train.py`) look at four characters on each side of a kanji, and turn each side into 128 numbers. The two sides are added, sums below 0 become 0, and the score of a reading is a weighted sum of the rest. There are two such networks, trained apart, and the mean of their scores counts:
   - In the *counting network* each character adds its own weights, one set for each place. The idea comes from [A font can run code](https://arman.wtf/writing/a-font-can-run-code) by Arman Khan, where a font adds by counting glyphs. Letting our font do these sums itself gave the right answers, but took 7 to 17 ms for one line.
   - In the *Transformer* the numbers of a side come from one small attention layer over the kanji and the characters there. It makes fewer mistakes in sentences, but knows fewer names and single words.
2. **The states** (`to_table.py`): the networks' answers are written down, as a table for contexts of one or two characters on a side. The mean of two such networks is one network with 256 numbers, so the table is made as if there were only one. Contexts from which the networks decide alike share a state.
3. **The answers** (`../common/finish.py`): pairs of states that are common in the texts are decided mostly by counting there, rare ones by the networks. Counting includes 2.7 million sentences only Mecari has read; the sentences a person has checked weigh three times as much. A reading is shown if it is right three times out of four. Each left state has a default, and only pairs that differ from it are written. That keeps answers for pairs hardly ever met without making the table much larger.

More about the networks: [docs/gsub-architecture.md](../../../docs/gsub-architecture.md) (in Japanese).
