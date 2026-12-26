"""News and novels as test text, beside the two corpora of other_text.py. The text is not kept in this repository.

usage: genre_text.py ud file.conllu[,file.conllu...] out-prefix trained.jsonl[,...] [start-of-sent_id]
         UD_Japanese-GSD (news and blogs, CC BY-SA 4.0), UD_Japanese-PUD (sent_id n... = news, CC BY-SA 3.0); readings corrected by people
       genre_text.py aozora folder count out-prefix jamdict.db
         https://github.com/aozorahack/aozorabunko_text ; works out of copyright, in today's spelling only; the ruby in the books is the reading by people;
         readings no dictionary knows (扉 どあ) are the author's own and are not scored; both lists go to prefix.ruby.json
       genre_text.py sites slices count out-folder trained.jsonl|trained.txt[,...]
         pages of news sites and of sites for amateur novels in ABEJA CC JA (Common Crawl), from places web_words.py does not read;
         writes out-folder/news-sites.* and out-folder/web-novels.*; no readings by people
Each writes prefix.txt and prefix.gold.jsonl; mecari-cli and other_text.py label / score go on from there.
"""

import glob
import json
import multiprocessing as mp
import random
import re
import subprocess
import sys
from collections import Counter

HAN = "一-鿿㐀-䶿々"
GOOD = re.compile(rf"[ぁ-ゖァ-ヺー{HAN}、。・「」『』（）()0-9０-９A-Za-zＡ-Ｚａ-ｚ％%.,，．〜～−\-/／：:！？!?…―]+")
hira = lambda s: "".join(chr(ord(c) - 96) if "ァ" <= c <= "ヶ" else c for c in s)  # noqa: E731
rnd = random.Random(1)


key = lambda s: re.sub(r"\W", "", s)  # noqa: E731


def taught(paths):  # sentences of the training text, .jsonl or one a line
    return {key(json.loads(x)["t"] if p.endswith(".jsonl") else x) for p in paths.split(",") for x in open(p, encoding="utf-8")}


def fine(s):
    return 10 <= len(s) <= 100 and re.search(f"[{HAN}]", s) and re.search("[ぁ-ん]", s) and GOOD.fullmatch(s) and s.count("（") == s.count("）") and s.count("「") == s.count("」")


def write(prefix, rows):
    with open(prefix + ".txt", "w", encoding="utf-8") as f, open(prefix + ".gold.jsonl", "w", encoding="utf-8") as g:
        for t, gold in rows:
            f.write(t + "\n")
            g.write(json.dumps({"t": t, "g": gold}, ensure_ascii=False) + "\n")
    print(f"{prefix}: {len(rows)} sentences, {sum(len(re.findall(f'[{HAN}]', t)) for t, _ in rows)} kanji")


def spelled(word, sound):
    """UniDic gives the sound (キズク, ユー); the kana written in the word stay as written, and ず じ may stand for づ ぢ"""
    if not re.search(f"[{HAN}]", word):
        return hira(word) if re.fullmatch("[ぁ-ゖァ-ヺー]+", word) else "?"
    tail = re.search("[ぁ-ゖ]*$", word)[0]
    r = hira(sound)
    if not r or len(r) <= len(tail):
        return "?"
    r = r[: len(r) - len(tail)] + tail
    out = {r, r.replace("ず", "づ"), r.replace("じ", "ぢ")} | ({"い" + r[1:]} if word[0] == "言" and r[0] == "ゆ" else set())
    return "/".join(sorted(out))


def ud(paths, out, trained, start=""):
    rows, seen, known = [], set(), taught(trained)
    for p in paths.split(","):
        for block in open(p, encoding="utf-8").read().split("\n\n"):
            sid, toks = re.search(r"# sent_id = (\S+)", block), []
            if not sid or not sid[1].startswith(start):
                continue
            for line in block.split("\n"):
                f = line.split("\t")
                if len(f) == 10 and f[0].isdigit():
                    info = re.search(r"UnidicInfo=([^|]*)", f[9])
                    info = info[1].split(",") if info else []
                    toks.append([f[1], spelled(f[1], info[4] if len(info) > 4 else "")])
            t = "".join(w for w, _ in toks)
            if t not in seen and key(t) not in known and re.search(f"[{HAN}]", t) and len(t) <= 200 and not re.search(r"\s", t):
                seen.add(t)
                rows.append((t, toks))
    write(out, rows)


OLD = re.compile("[ゐゑヰヱ國會來學體當發對實變點氣聲處證舊與廣澤圖數靜眞壽戀樂藥戰獨應關邊經續讀轉鐵驛]|やう|せう|さう[だで]|だらう|ません?でせ|つた[。、」]|[いてしらま]ふ[。、」と]|かへ|ゐ")
HELD = re.compile("クリエイティブ・コモンズ|著作権存続|著作権者|Creative ?Commons")  # still in copyright, there by permission
RUBY = re.compile(rf"(?:｜([^《》｜]+)|([{HAN}ヶ]+))《([^》]+)》")


def usual(db):
    """-> says whether a dictionary would read the word so. Authors also write readings of their own over a word (扉 どあ, 生命 いのち); those are
    no test of a font. Usual is what JMdict lists for the word, JMnedict for a surname or a place, or KANJIDIC's readings put together."""
    import sqlite3

    import dictionary as D

    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    single = D.kanjidic(c)
    single["来"] |= {"き", "こ"}
    ROWS = ["わいうえお", "かきくけこ", "がぎぐげご", "さしすせそ", "たちつてと", "なにぬねの", "ばびぶべぼ", "まみむめも", "らりるれろ"]

    def stems(r, tail):
        """books put more or less of a word under the ruby than dictionaries do: 見下(みおろ)す, 懐(なつか)しい, 解(わから)ない, 使(つかい)"""
        out = {r + tail[:n] for n in range(len(tail) + 1)}
        end = next((x for x in ROWS if tail and tail[-1] == x[2]), "")
        return out | {r + tail[:-1] + x for x in end}

    for k, r in c.execute("select ch.literal, r.value from reading r join rm_group g on r.gid = g.ID join character ch on g.cid = ch.ID where r.r_type = 'ja_kun'"):
        r, _, tail = hira(r.replace("-", "")).partition(".")
        if r and tail:
            single[k] |= {y for x in stems(r, tail) for y in D.forms(x)}
    listed = set()
    for w, k in c.execute("select k.text, n.text from Kanji k join Kana n on n.idseq = k.idseq"):
        k, body = hira(k), re.sub("[ぁ-ゖ]+$", "", w)
        tail = w[len(body) :]
        listed.add((w, k))
        if tail and body and k.endswith(tail) and len(k) > len(tail):
            listed |= {(body, x) for x in stems(k[: -len(tail)], tail)}
    names = "select k.text, n.text from NEKanji k join NEKana n on n.idseq = k.idseq join NETranslation t on t.idseq = k.idseq join NETransType y on y.tid = t.ID where y.text in ('surname', 'place', 'person')"
    listed |= {(w, hira(k).replace("・", "").replace(" ", "")) for w, k in c.execute(names)}

    def put_together(word, r):
        if not word:
            return not r
        w = word[0]
        if w == "々":
            return any(r.startswith(x) and put_together(word[1:], r[len(x) :]) for x in {r[:n] for n in (1, 2, 3)})
        ways = single.get(w, ()) if re.match(f"[{HAN}]", w) else {"か", "が", "け"} if w in "ヶケ" else {hira(w)}
        return any(x and r.startswith(x) and put_together(word[1:], r[len(x) :]) for x in ways)

    return lambda word, r: 2 if (word, r) in listed else 1 if put_together(word, r) else 0


def read_work(p, known):
    """-> [(sentence, [[piece, reading]])]; None if the work is short, in old spelling or still in copyright. "?" + ruby: the author's own reading"""
    text = open(p, "rb").read().decode("cp932", "ignore").replace("\r", "")
    if HELD.search(text):
        return None
    if text.count("-------------------------------------------------------") >= 2:
        text = text.split("-------------------------------------------------------", 2)[2]
    text = re.sub("［＃[^］]*］", "", text.split("\n底本：")[0])
    if len(text) < 3000 or len(OLD.findall(text)) > len(text) / 5000:
        return None
    got = {}
    for s in re.findall("[^。\n]+。[」』]?", text):
        s = s.lstrip("　 ")
        plain = RUBY.sub(lambda m: m[1] or m[2], s)
        if not fine(plain) or plain in got or not all(re.fullmatch("[ぁ-ゖァ-ヺー]+", m[3]) for m in RUBY.finditer(s)):
            continue
        toks, at = [], 0
        for m in [*RUBY.finditer(s), None]:
            for piece in re.findall("[ぁ-ゖァ-ヺー]+|[^ぁ-ゖァ-ヺー]", s[at : m.start() if m else len(s)]):
                toks.append([piece, spelled(piece, "")])
            if m:
                word, ruby = m[1] or m[2], hira(m[3])
                toks.append([word, ruby if known(word, ruby) else "?" + ruby])
                at = m.end()
        got[plain] = toks
    return list(got.items())


def pick(folder, count, known):
    """the works and sentences of the test -> [(path, writer, [(sentence, pieces)])]"""
    files = sorted(glob.glob(folder + "/cards/*/files/*/*.txt"))
    rnd.shuffle(files)
    chosen, seen, writers = [], set(), Counter()
    for p in files:
        writer = p.split("/cards/")[1].split("/")[0]
        if writers[writer] >= 15:  # works from one writer
            continue
        got = [x for x in read_work(p, known) or () if x[0] not in seen]
        seen.update(t for t, _ in got)
        if len(got) >= 20:
            writers[writer] += 1
            chosen.append((p, writer, rnd.sample(got, 5)))
        if 5 * len(chosen) >= int(count):
            break
    return chosen


def aozora(folder, count, out, db):
    known = usual(db)
    kept, own = Counter(), Counter()
    chosen = pick(folder, count, known)
    works, writers, rows = len(chosen), {w for _, w, _ in chosen}, [x for _, _, got in chosen for x in got]
    json.dump([[p.split("/cards/")[1], len(got)] for p, _, got in chosen], open(out + ".works.json", "w"))
    for _, toks in rows:
        for t in toks:
            if t[1][:1] == "?" and len(t[1]) > 1:
                own[t[0], t[1][1:]] += 1
                t[1] = "?"
            elif t[1] != "?" and re.search(f"[{HAN}]", t[0]):
                kept[t[0], t[1]] += 1
    print(f"{works} works by {len(writers)} writers; ruby on {kept.total()} words kept, {own.total()} left out as the author's own")
    json.dump({"kept": [[*k, n] for k, n in kept.most_common()], "own": [[*k, n] for k, n in own.most_common()]}, open(out + ".ruby.json", "w"), ensure_ascii=False)
    write(out, rows)


NEWS = re.compile(r"//(?!komachi\.|qa\.|chiebukuro\.|blogs?\.)([^/]*\.)?(asahi\.com|mainichi\.jp|yomiuri\.co\.jp|nikkei\.com|sankei\.com|sankeibiz\.jp|jiji\.com|nhk\.or\.jp/news|47news\.jp|afpbb\.com|cnn\.co\.jp|reuters\.com|"
                  r"bbc\.com/japanese|tokyo-np\.co\.jp|chunichi\.co\.jp|kyoto-np\.co\.jp|kobe-np\.co\.jp|nishinippon\.co\.jp|hokkaido-np\.co\.jp|kahoku\.news|news\.yahoo\.co\.jp|news\.livedoor\.com|"
                  r"news\.nifty\.com|news\.mynavi\.jp|oricon\.co\.jp|itmedia\.co\.jp|excite\.co\.jp/news|huffingtonpost\.jp|news24\.jp|cnet\.com|zdnet\.com|response\.jp|nikkansports\.com|sponichi\.co\.jp|"
                  r"hochi\.co\.jp|daily\.co\.jp|jp\.wsj\.com|newsweekjapan\.jp|toyokeizai\.net|ryukyushimpo\.jp|okinawatimes\.co\.jp|shinmai\.co\.jp|minpo\.jp|iwate-np\.co\.jp|topics\.or\.jp)")  # fmt: skip
NOVEL = re.compile(r"//([^/]*\.)?(syosetu\.com|kakuyomu\.jp|alphapolis\.co\.jp/novel|novel18\.|estar\.jp|syosetu\.org|novelup\.plus|maho\.jp)")


def site_piece(job):
    k, at = job
    from web_words import URL

    raw = subprocess.run(["curl", "-sS", "--retry", "3", "-m", "200", "-r", f"{at}-{at + 23_999_999}", URL % k], capture_output=True, check=True).stdout
    out = []
    for line in raw.split(b"\n"):
        try:
            d = json.loads(line)
            kind = 0 if NEWS.search(d["url"]) else 1 if NOVEL.search(d["url"]) else None
            if kind is not None:
                out.append((kind, re.search("//([^/]*)", d["url"])[1], [s for s in re.findall(r"[^。\n]+。[」』]?", d["content"]) if fine(s)]))
        except (ValueError, KeyError, TypeError):
            pass
    return out


def sites(slices, count, folder, trained):
    known = taught(trained)
    jobs = [(i % 18, 1_300_000_000 + (i // 18) * 9_100_000_000 + (i % 18) * 37_000_000) for i in range(int(slices))]
    rows, hosts = ([], []), (Counter(), Counter())
    with mp.get_context("fork").Pool(2) as pool:
        for got in pool.imap_unordered(site_piece, jobs):
            for kind, host, sents in got:
                sents = [s for s in dict.fromkeys(sents) if key(s) not in known]
                known.update(map(key, sents))
                if sents and hosts[kind][host] < 400:
                    hosts[kind][host] += 1
                    rows[kind].extend((s, []) for s in rnd.sample(sents, min(5, len(sents))))
    for kind, name in enumerate(("news-sites", "web-novels")):
        rnd.shuffle(rows[kind])
        print(name, "pages:", sum(hosts[kind].values()), hosts[kind].most_common(12))
        write(f"{folder}/{name}", rows[kind][: int(count)])


if __name__ == "__main__":
    {"ud": ud, "aozora": aozora, "sites": sites}[sys.argv[1]](*sys.argv[2:])
