"""Kinds of context where a reading we teach looks wrong, for the fifth review. Unlike hidden_patterns.py the places have a reading now.

usage: taught_patterns.py out.json text.jsonl ...      (from prototype/)
A line of KINDS: word ; reading taught now ; left pattern ; right pattern ; name on the page ; readings, the proposal first; the first line that fits wins."""

import hashlib
import json
import os
import random
import re
import sys
from collections import defaultdict

KINDS = """
主 ; おも ; が$ ; (である|であ|で、|で$|だ|とな|。|で) ; 〜が主である・〜が主だ ; しゅ,おも
秦 ; はた ;  ; (の(始皇|滅亡|将軍|王|とき|時|都)|は[^野]|漢|・|王|軍|州|を|に|が|と|琵琶|代) ; 中国の国の名前の秦 ; しん,はた
仁川 ; にがわ ; (韓国・?|釜山、?|芝罘、?|、)$ ;  ; 韓国の都市（ほかの都市と並ぶ） ; いんちょん,じんせん,にがわ
仁川 ; にがわ ;  ; (アジア|ユナイ|広域|空港|上陸|港|で開催|市|国際|では) ; 韓国の都市（仁川空港など） ; いんちょん,じんせん,にがわ
自重 ; じちょう ;  ; (は[0-9０-９約]|[0-9０-９]|が約|により|によ|など|で(モノ|物|沈|落)|を支) ; ものの重さの自重 ; じじゅう,じちょう
中高 ; なかだか ;  ; (一貫|学部|時代|生|[0-9０-９]|の理科|連携|と|年|校|で|の(?!薤)) ; 中学と高校 ; ちゅうこう,なかだか
傀儡 ; くぐつ ;  ; (師|まわし|廻し|子|女|と遊女) ; 傀儡師・傀儡まわし ; くぐつ,かいらい
傀儡 ; くぐつ ;  ;  ; 人にあやつられる者・政権 ; かいらい,くぐつ
種 ; たね ; (貴重な|類似の|近縁の|近縁な|持つ|固有の|別の|外来の|在来の|絶滅した|同じ|多くの|新しい|異なる|他の|の知的能力を持つ|する|この)$ ; (は|が|に|も|と|の|で) ; 生きものの種類 ; しゅ,たね
柄 ; がら ; (長い|槍の|鎗の|傘の|箒の|斧の|鎌の|鍬の|刺の|杓の|柄杓の|団扇の|ナイフの|ハンマーの|包丁の|庖丁の|刷毛の|筆の|鉈の|匙の)$ ;  ; 道具の持つところ ; え,がら
柄 ; がら ; (刀の|剣の|太刀の|短刀の|脇差の)$ ;  ; 刀の持つところ ; つか,え,がら
側 ; そば ; (の|る|た)$ ; (から(見|みた|いえ|言え|云え|すれ|も|の)|だけ|にのみ|としても|の人|が|は|も) ; 〜の側から見る・〜の側に立つ ; がわ,そば
縁 ; えん ;  ; (取り|取っ|どり|とり|どっ|とっ|飾|石) ; 縁取り ; ふち,えん
縁 ; えん ; (葉の|帽子の|池の|茶碗の|崖の|眼鏡の|器の|皿の|井戸の|寝台の|ベッドの|火鉢の|卵形で、|外側の|花びらの|ふた|穴の|目の|眼の|瞼の)$ ;  ; もののまわりの部分 ; ふち,えん
造 ; づくり ; (三|恵|郎|吉|智|太|助|平|喜|源|善|[一二四五六七八九])$ ; (は|が|さ|を|も|に|の|と|、) ; 人の名前（五郎造・千恵造） ; ぞう,づくり
志 ; こころざし ; (三国|水滸|地|風土|魏|博物)$ ;  ; 三国志など、本の名前 ; し,こころざし
下 ; した ; の$ ; で(学|働|修|育|指導|活動|勉強|研究|暮|生活|仕事|教|訓練|行われ|進め|管理|開発|音楽|剣|絵|稽古) ; 先生の下で学ぶ・〜の下で働く ; もと,した
英国 ; いぎりす ;  ;  ; 英国 ; えいこく,いぎりす
大勢 ; たいせい ; (世界の|時代の|天下の|社会の|政治の|の)$ ; (を見|に(順応|影響|逆|従)|が決|は決|として|を決) ; 世界の大勢・大勢が決まる ; たいせい,おおぜい
大勢 ; たいせい ;  ;  ; 人がたくさん ; おおぜい,たいせい
言う ; ゆう ;  ;  ; 言う ; いう,ゆう
入れ ; はいれ ; (を|に)$ ; (て|た|ま|る|な|ろ) ; 〜を入れて・〜に入れた ; いれ,はいれ
入れる ; はいれる ; (を|考慮に|を先に)$ ;  ; 〜を入れる ; いれる,はいれる
入れる ; はいれる ;  ;  ; そのほかの「入れる」 ; はいれる,いれる
背負っ ; しょっ ;  ;  ; 背負って ; せおっ,しょっ
詩 ; うた ;  ;  ; 詩（この詩は・彼の詩） ; し,うた
開封 ; かいふう ;  ; (に入城|に(都|遷|入)|県|府|城|市|の街) ; 中国の都市の開封 ; かいほう,かいふう
平野 ; ひらの ; (肥沃な|広い|広大な|濃尾|関東|大阪|石狩|仙台|越後|新潟|筑紫|佐賀|岡山|播州|播磨|神辺|の|な|県|る|い|、)$ ; (が広|に(広|位置|あ|出|流)|で(は|あ)|部|北|南|東|西|を流|と山|の中|であ) ; 広く平らな土地 ; へいや,ひらの
古今 ; ここん ;  ; (和歌|集|伝授|』|」|六帖|調) ; 古今和歌集 ; こきん,ここん
果 ; はて ; (冷|実り|なり|花と|青|落|摘)$ ;  ; 冷果・花と果 ; か,はて
角 ; つの ; ((?<!獅子頭)の|に|る|目の|次の)$ ; (を(右|左|曲|まが)|で(左|右|曲)|に(は以前|あ|立|は)|の(店|家|酒|タバコ)) ; 道の角 ; かど,つの
角 ; つの ;  ; が(すべて|全て|直角|等し|９０|90) ; 四角形の角 ; かく,かど,つの
水上 ; みなかみ ;  ; (艦|発電|原子力|ステ|スキー|交通|バス|に浮|機|飛行|生活|警察|バイク|コテ) ; 水の上 ; すいじょう,みなかみ
科 ; しな ; ([0-9０-９]|国|航天|十|の|内|外|種の)$ ;  ; 国科捜・14 科 16 種・科（分類や部門） ; か,しな
呉 ; くれ ; (魏|蜀|魏・|蜀・|魏と|蜀と|孫権が|(?<!馭者)の)$ ; (の(皇帝|国主|使者|孫|将|国|王|都|滅|軍)|と|に(対|降|攻|侵)|を(攻|滅|討|破)|は|が|、) ; 中国の国の名前の呉 ; ご,くれ
呉 ; くれ ;  ; (佩孚|毓麟|謹言|昌|三桂|清源|[一-鿿]{2}（) ; 中国の人の名字（呉佩孚など） ; ご,くれ
兵法 ; びょうほう ; 生$ ;  ; 生兵法 ; びょうほう,へいほう
兵法 ; びょうほう ;  ;  ; 兵法 ; へいほう,ひょうほう,びょうほう
割当 ; わりあ ;  ; [^てっ] ; 割当（あとに「て」が付かない） ; わりあて,わりあ
抱か ; だか ; (疑念|疑問|疑い|不信|感|期待|夢|恐怖|反感|興味|関心|印象|希望|不安|幻想|好意|恨み|念|心|感情|不満)(を|は|も)$ ;  ; 疑問を抱かせる・興味を抱かない ; いだか,だか
辛い ; つらい ;  ; (カレー|鍋|ラーメン|料理|味|物(を|が|は)|もの(が|を)(食|好)|の(が苦手|を食)|ソース|スープ|唐辛子|食べ) ; 食べものの辛い ; からい,つらい
通っ ; とおっ ; (学校|病院|大学|高校|中学|小学校|塾|教室|ジム|医院|道場|幼稚園|スクール|図書館|教会|保育園|予備校)(に|へ|まで|にも)$ ; て ; 学校や病院に通って ; かよっ,とおっ
""".strip("\n").split("\n")
han = re.compile("[一-鿿㐀-䶿々]")
kinds = [k.split(" ; ") for k in KINDS]
assert all(len(k) == 6 for k in kinds), [k for k in kinds if len(k) != 6]
rules = defaultdict(list)
for i, (w, now, a, b, *_) in enumerate(kinds):
    rules[w, now].append((i, re.compile(a) if a else None, re.compile(b) if b else None))


def kind_of(w, now, left, right):
    for i, a, b in rules.get((w, now), ()):
        if (not a or a.search(left)) and (not b or b.match(right)):
            return i


def ident(i):
    return "k" + hashlib.sha1("|".join(kinds[i][:4]).encode()).hexdigest()[:9]


def words(s):
    """(start, word, reading in kana) of a line's words."""
    at, out = 0, []
    for c, r, first in s:
        if first or not out:
            out.append([at, "", ""])
        out[-1][1] += c
        out[-1][2] += r if han.search(c) else c
        at += len(c)
    return out


def main(out, *texts):
    random.seed(7)
    found, rest = defaultdict(list), defaultdict(list)
    names = {k[0] for k in kinds}
    for p in texts:
        for n, line in enumerate(open(p, encoding="utf-8")):
            if not any(w in line for w in names):
                continue
            d = json.loads(line)
            t = d["t"]
            for at, w, now in words(d["s"]):
                if (w, now) in rules:
                    b = at + len(w)
                    i = kind_of(w, now, t[:at], t[b:])
                    (rest[w] if i is None else found[i]).append([os.path.basename(p), n, at, t[max(0, at - 16) : at], t[b : b + 16]])
    rows = []
    for i, (w, now, _, _, name, c) in enumerate(kinds):
        x = found[i]
        c = c.split(",")
        rows.append(dict(i=ident(i), w=w, now=now, n=name, many=len(x), c=c, p=c[0], ex=[y[3:] for y in random.sample(x, min(12, len(x)))]))
    json.dump(dict(rows=[r for r in rows if r["many"]], places={ident(i): [y[:3] for y in x] for i, x in found.items()}), open(out, "w", encoding="utf-8"), ensure_ascii=False)
    for r in rows:
        print(f"{r['w']} {r['now']}→{r['p']} {r['many']} {r['n']}:", " / ".join(a[-8:] + "[]" + b[:7] for a, b in r["ex"][:9]))
    print("no kind:", " ".join(f"{w}{len(x)}" for w, x in rest.items()))


if __name__ == "__main__":
    main(*sys.argv[1:])
