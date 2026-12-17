A = "var(--accent)"
def box(x, y, w, h, lines, hot=False, sub=None):
    s = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{"var(--tint)" if hot else "none"}" stroke="{A if hot else "currentColor"}" stroke-width="{2 if hot else 1.2}"/>'
    n = len(lines) + (len(sub) if sub else 0)
    y0 = y + h / 2 - (n - 1) * 8.5 + 4.5
    for i, t in enumerate(lines):
        s += f'<text x="{x + w / 2}" y="{y0 + i * 17}" text-anchor="middle" font-size="13" font-weight="600" fill="currentColor">{t}</text>'
    for j, t in enumerate(sub or []):
        s += f'<text x="{x + w / 2}" y="{y0 + (len(lines) + j) * 17}" text-anchor="middle" font-size="11.5" fill="currentColor" opacity=".75">{t}</text>'
    return s
def arrow(x1, y1, x2, y2, label=None, lx=None, ly=None, anchor="start"):
    s = f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="currentColor" stroke-width="1.2" marker-end="url(#ah)"/>'
    if label:
        s += f'<text x="{lx if lx is not None else (x1 + x2) / 2 + 8}" y="{ly if ly is not None else (y1 + y2) / 2 + 4}" text-anchor="{anchor}" font-size="11.5" fill="currentColor" opacity=".8">{label}</text>'
    return s
DEFS = '<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="currentColor"/></marker></defs>'

# ---- figure 1: the build framework on the PC
f1 = DEFS
f1 += box(20, 20, 210, 64, ["文"], sub=["Tatoeba 13 万文"])
f1 += box(250, 20, 210, 64, ["辞書の名前を文にする"], sub=["JMnedict の駅名 8,235 件"])
f1 += box(490, 20, 210, 64, ["関数で書いた機械"], sub=["数と助数詞（Python）"])
f1 += arrow(125, 84, 125, 128) + arrow(355, 84, 355, 128)
f1 += box(20, 130, 440, 60, ["先生（Mecari）が読みを付ける"], sub=["漢字 1 字ごとの読み"])
f1 += arrow(240, 190, 240, 238, "読みの付いた文 146,470")
f1 += box(20, 240, 440, 64, ["学習：語の規則表"], sub=["（左の字, 漢字, 右の字）→ 読み　26,646 本、優先順位つき"])
f1 += arrow(240, 304, 240, 358, "規則")
f1 += arrow(595, 84, 595, 358, "取りうる状態を", 603, 216) + f'<text x="603" y="232" font-size="11.5" fill="currentColor" opacity=".8">すべて関数に通す</text>'
f1 += box(20, 360, 680, 76, ["コンパイラ"], hot=True, sub=["規則 → GSUB の文脈置換（字のクラスにまとめる）", "読みのグリフと、状態を持つ見えないマスのグリフを作る"])
f1 += arrow(360, 436, 360, 478)
f1 += box(150, 480, 420, 64, ["フォント（TTF / WOFF2）"], sub=["語の規則 24,861 本、グリフ 11,071 個、WOFF2 627 KB"])
f1 += arrow(200, 544, 125, 598) + arrow(360, 544, 360, 598) + arrow(520, 544, 595, 598)
f1 += box(20, 600, 210, 76, ["フォント = モデル"], sub=["HarfBuzz で整形", "77,915 / 77,915 字"])
f1 += box(250, 600, 210, 76, ["実物のブラウザで採点"], sub=["Chromium、Safari", "3,742 / 3,742 字"])
f1 += box(490, 600, 210, 76, ["正解のデータで採点"], sub=["JR の駅名 3,770 件", "91.5% が正しい"])

# ---- figure 2: inside the font, on 山3本
def tape(y, glyphs, cells, title, note, hot=()):
    s = f'<text x="20" y="{y - 12}" font-size="13" font-weight="600" fill="currentColor">{title}</text>'
    s += f'<text x="700" y="{y - 12}" text-anchor="end" font-size="11.5" fill="currentColor" opacity=".8">{note}</text>'
    for i, (g, ruby) in enumerate(glyphs):
        x = 20 + i * 230
        h = ("g", i) in hot
        s += f'<rect x="{x}" y="{y}" width="56" height="52" rx="4" fill="{"var(--tint)" if h else "none"}" stroke="{A if h else "currentColor"}" stroke-width="{2 if h else 1.2}"/>'
        s += f'<text x="{x + 28}" y="{y + 40}" text-anchor="middle" font-size="24" fill="currentColor">{g}</text>'
        if ruby:
            s += f'<text x="{x + 28}" y="{y + 15}" text-anchor="middle" font-size="11" fill="currentColor">{ruby}</text>'
        if cells:
            for j, c in enumerate(cells[i]):
                cx = x + 62 + j * 78
                h = (j, i) in hot
                s += f'<rect x="{cx}" y="{y + 10}" width="72" height="32" rx="3" fill="{"var(--tint)" if h else "none"}" stroke="{A if h else "currentColor"}" stroke-width="{2 if h else 1}" stroke-dasharray="{"" if h else "4 3"}"/>'
                s += f'<text x="{cx + 36}" y="{y + 30}" text-anchor="middle" font-size="11" fill="currentColor">{c}</text>'
    return s
f2 = DEFS
f2 += tape(40, [("山", "やま"), ("3", ""), ("本", "ほん")], None, "0. 文字からグリフへ（cmap）", "漢字は既定の読みのグリフになる")
f2 += tape(140, [("山", "やま"), ("3", ""), ("本", "ほん")], [("その他", "その他"), ("3", "数字"), ("本", "本")], "1. 展開", "字のうしろに見えないマスを 2 つ挿す（左→右用、右→左用）")
f2 += tape(240, [("山", "やま"), ("3", ""), ("本", "ほん")], [("その他", "その他"), ("3", "一の位, 本"), ("本", "本")], "2. 右から左へ", "右のマスの状態を読んで、自分のマスを書き換える", hot={(1, 1)})
f2 += f'<line x1="640" y1="298" x2="330" y2="298" stroke="{A}" stroke-width="1.5" marker-end="url(#ah)"/>'
f2 += tape(350, [("山", "やま"), ("3", ""), ("本", "ほん")], [("その他", "その他"), ("最後 = 3", "一の位, 本"), ("直前 = 3", "本")], "3. 左から右へ", "左のマスの状態と、2 で書いたマスを読む", hot={(0, 1), (0, 2)})
f2 += f'<line x1="100" y1="408" x2="560" y2="408" stroke="{A}" stroke-width="1.5" marker-end="url(#ah)"/>'
f2 += tape(460, [("山", "やま"), ("3", "さん"), ("本", "ぼん")], [("その他", "その他"), ("最後 = 3", "一の位, 本"), ("直前 = 3", "本")], "4. 数の読みを出す", "字を、自分のマスに合う読みのグリフに置き換える", hot={("g", 1), ("g", 2)})
f2 += tape(560, [("山", "やま"), ("3", "さん"), ("本", "ぼん")], [("その他", "その他"), ("最後 = 3", "一の位, 本"), ("直前 = 3", "本")], "5. 語の規則", "マスを飛ばして前後の字を見る。4 で決まった字には触らない", hot={("g", 0)})

html = open("template.html").read().replace("%F1%", f1).replace("%F2%", f2)
open("index.html", "w").write(html)
print(len(html))
