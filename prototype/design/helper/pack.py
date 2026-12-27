"""usage: pack.py pairs.json font-full-name outdir    -> outdir/furigana.user.js, outdir/使い方.html (with the bookmarklet as a link to drag)"""

import html
import os
import re
import sys

pairs, name, out = sys.argv[1:]
here = os.path.dirname(os.path.abspath(__file__))
helper = open(here + "/furigana-helper.js", encoding="utf-8").read()
helper = helper[: helper.index("export function fontReader")] + helper[helper.index("export function createHelper") :]  # the page needs no HarfBuzz
code = helper.replace("export ", "") + open(here + "/page.js", encoding="utf-8").read()
code += f'furiganaPage({{ table: {open(pairs, encoding="utf-8").read()}, name: "{name}" }})\n'
os.makedirs(out, exist_ok=True)
with open(out + "/furigana.user.js", "w", encoding="utf-8") as f:
    f.write(f"""// ==UserScript==
// @name         ふりがな（試作）
// @namespace    furigana-font
// @version      0.1
// @description  日本語のページをふりがなフォントで表示し、送りがなに合わせて読みを選ぶ
// @match        *://*/*
// @grant        none
// @noframes
// @run-at       document-idle
// ==/UserScript==
(() => {{
{code}}})()
""")
short = "\n".join(re.sub(r"(^|\s)// .*$", "", line).strip() for line in code.split("\n"))
short = re.sub(r"\n+", "\n", short)
url = "javascript:" + ("(()=>{" + short + "})()").replace("%", "%25").replace("\n", "%0A").replace("#", "%23")
open(out + "/bookmarklet.txt", "w", encoding="utf-8").write(url)  # for check_page.js
with open(out + "/使い方.html", "w", encoding="utf-8") as f:
    f.write(f"""<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>ふりがなフォントの補助プログラム（試作）</title>
<style>body{{font:17px/1.8 system-ui,sans-serif;max-width:42em;margin:32px auto;padding:0 16px;color:#222;background:#fff}}
a.go{{display:inline-block;padding:6px 16px;border:2px solid #2a5db0;border-radius:8px;color:#2a5db0;text-decoration:none;font-weight:bold}}
section{{margin:32px 0;padding:8px 20px;border:1px solid #ccc;border-radius:8px}}</style>
<h1>ふりがなフォントの補助プログラム（試作）</h1>
<ol><li><b>フォントを入れる。</b> FuriganaTrial.ttf を開いてインストールし、ブラウザーを開き直します。</li>
<li><b>どちらか 1 つを使う。</b>
<ul><li>ブックマークレット：<a class="go" href="{html.escape(url)}">ふりがな</a> をブックマークバーへドラッグします。読みたいページで押すと付き、もう一度押すと消えます。</li>
<li>ユーザースクリプト：Tampermonkey などに furigana.user.js を登録します。開いたページに自動で付きます。</li></ul></li></ol>
<p>上のボタンは、このページでもそのまま押せます。</p>
<section><p>昨日、友人と祭りに行った。祭りは川の近くで行われ、多くの人が来ていた。まだ来ない人もいた。</p>
<p>階段を下りると、荷物を下ろす人がいた。窓を開けてから、細い道で細かい字を読んだ。苦い薬は苦しい。</p></section>
</html>""")
print(*(f"{n} {os.path.getsize(out + '/' + n)} bytes" for n in sorted(os.listdir(out))), sep="\n")
