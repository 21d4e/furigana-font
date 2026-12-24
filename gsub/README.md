# GSUB 版

配布を目指すフォント。まだ入っていない。試作は[ブランチ `claude/vigilant-dirac-xahm93` の `prototype/design/`](https://github.com/21d4e/furigana-font/tree/claude/vigilant-dirac-xahm93/prototype/design) で進めている。

入れるときの置き場所：

| 場所 | 中身 |
| --- | --- |
| `gsub/build_font.sh` | フォントを `build/furigana.ttf` に作る |
| `gsub/check/` | 検査と測定 |
| `docs/gsub-*.md` | 設計と、測った結果 |

文と辞書の語に読みを付ける先生には、`analyzer/` の `mecari-cli` と `analyzer/check/ask_demo.js` を使う。Wasm 版の `wasm/` には依存させない。
