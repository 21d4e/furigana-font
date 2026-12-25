# GSUB font

The font meant for distribution. It is not here yet; the prototype is in [`prototype/design/` on the branch `claude/vigilant-dirac-xahm93`](https://github.com/21d4e/furigana-font/tree/claude/vigilant-dirac-xahm93/prototype/design).

Where things go when it is added:

| Path | Contents |
| --- | --- |
| `gsub/build_font.sh` | Builds the font as `build/furigana.ttf` |
| `gsub/check/` | Checks and measurements |
| `docs/gsub-*.md` | Design and results |

As the teacher that gives readings to sentences and dictionary words, use `mecari-cli` from `analyzer/` and `analyzer/check/ask_demo.js`. Do not depend on `wasm/`.
