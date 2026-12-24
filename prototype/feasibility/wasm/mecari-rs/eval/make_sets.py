"""Writes the test sets of docs/feasibility-2-wasm-shaper.md (2f-2q) as text files, one sentence a line.

usage: python3 make_sets.py jpn_sentences.tsv.bz2 mecari-rs.bin outdir

- eval, num2000, money900, datetat58: Tatoeba sentences, by the IDs in sets/ (Tatoeba's text is CC BY 2.0 FR, so
  only the IDs are kept here). A sentence deleted from Tatoeba since 2026-12-18 is left out, with a warning.
- stress: every kanji of the main block, a sample of the rarer ones, symbols and compatibility characters (㍿ ㋀ ｶﾞ),
  and lines that are hard to keep in step with their ruby. For check_text.py: the readings mean nothing.
- time1000, date1000: generated (seeded) sentences with times of day, and with fractions and dates. time1000 draws
  time zones from section TZON of the converted model, so it needs the model.

The IDs were taken from Tatoeba's Japanese export of 2026-12-18: eval is 1,000 sentences of the distillation
corpus (build/labelled.jsonl, shuffled with Random(7)); num2000 is 2,000 sentences with numbers, money900 every
sentence with an amount of money (up to 120 characters), datetat58 every sentence with a fraction or date
pattern, each shuffled with seed 7 and kept apart from the sets before it.
"""
import bz2
import os
import random
import struct
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))


def tatoeba(path):
    text = {}
    for line in bz2.open(path, 'rt', encoding='utf-8'):
        p = line.rstrip('\n').split('\t')
        if len(p) >= 3:
            text.setdefault(int(p[0]), p[-1])
    return text


def from_ids(text, name):
    out = []
    for line in open(os.path.join(HERE, 'sets', name + '.ids')):
        i = int(line)
        if i in text:
            out.append(text[i])
        else:
            print(f'{name}: sentence {i} is no longer in the export', file=sys.stderr)
    return out


def zones_of(model):
    b = open(model, 'rb').read()
    n = struct.unpack_from('<I', b, 4)[0]
    for i in range(n):
        name, o, l = struct.unpack_from('<4sII', b, 8 + 12 * i)
        if name == b'TZON':
            return [x.split('\t')[0] for x in b[o:o + l].decode().split('\n') if x]
    raise SystemExit('the model has no TZON section')


def time1000(zones):
    random.seed(11)
    fw = lambda s: s.translate(str.maketrans('0123456789:', '０１２３４５６７８９：'))

    def tm():
        h = random.choice([random.randint(0, 23), random.randint(0, 12), random.randint(24, 40)])
        m = random.choice([random.randint(0, 59), 0, 30, 15, 45, random.randint(60, 99)])
        hs = str(h) if random.random() < .7 else '%02d' % h
        s = '%s:%02d' % (hs, m)
        if random.random() < .2:
            s += random.choice([':', ':', '.']) + '%02d' % random.choice([random.randint(0, 60), random.randint(61, 99)])
        return s
    pre = ['', '', '午前', '午後', 'ごぜん', 'ごご', '朝', '夜の', '毎日']
    amp = ['a.m.', 'p.m.', 'am', 'pm', 'AM', 'PM', 'a.m', 'P.M.', 'a m']
    post = ['に起きた。', 'から会議です。', 'に出発します。', 'の電車に乗る。', 'まで待った。', 'に閉まる。', 'ごろ電話して。', 'です。', 'にね', '開始']
    out = []
    for _ in range(1000):
        r = random.random()
        t = tm()
        if random.random() < .15:
            t = fw(t)
        if r < .45:
            s = random.choice(pre) + t
        elif r < .6:
            s = t + random.choice(['', ' ']) + random.choice(amp)
        elif r < .68:
            s = random.choice(amp) + random.choice(['', ' ']) + t
        elif r < .85:
            z = random.choice(zones + ['UTC', 'GMT', 'JST', 'UTC', 'GMT'])
            if z in ('UTC', 'GMT') and random.random() < .6:
                z += random.choice(['', '', ' ']) + random.choice(['+', '-']) + str(random.choice([0, 1, 5, 9, 10, 12, 14, 15])) + random.choice(['', '', ':00', ':30', ':45'])
            if random.random() < .1:
                z += 'Z'
            s = t + random.choice(['', ' ']) + z
        elif r < .93:
            s = tm() + random.choice(['-', '〜', ' - ', 'から']) + tm()
        else:
            s = random.choice(['比は', 'スコアは', '聖書の']) + '%d:%d' % (random.randint(0, 99), random.randint(0, 99))
        out.append(s + random.choice(post))
    return out


def date1000():
    random.seed(7)
    eras = 'MTSHR明大昭平令'
    tmpl = [
        lambda: f'{random.randint(1,12)}/{random.randint(1,31)}に{random.choice(["会議","締め切り","発売","出発","面接"])}がある。',
        lambda: f'{random.randint(1990,2030)}/{random.randint(1,12)}/{random.randint(1,31)}に{random.choice(["生まれた","開店した","届いた"])}。',
        lambda: f'{random.randint(1990,2030)}-{random.randint(1,12):02d}-{random.randint(1,31):02d}の記録を見る。',
        lambda: f'{random.randint(1,31)}.{random.randint(1,12)}.{random.randint(1990,2030)}付けの手紙。',
        lambda: f'{random.choice(eras)}{random.randint(1,31)}.{random.randint(1,12)}.{random.randint(1,31)}に施行された。',
        lambda: f'{random.randint(1,12)}/{random.randint(1990,2030)}号の雑誌を読む。',
        lambda: f'{random.randint(1990,2030)}/{random.randint(1,12)}の予定を立てる。',
        lambda: f'約{random.randint(1,9)}/{random.randint(2,12)}が{random.choice(["賛成","反対","欠席"])}した。',
        lambda: f'{random.randint(1,5)} {random.randint(1,7)}/{random.randint(8,16)}インチのねじ。',
        lambda: f'{random.choice("¼½¾⅓⅔⅛")}の確率で当たる。',
        lambda: f'{random.randint(1,9)}{random.choice("¼½¾")}杯の砂糖を入れる。',
        lambda: f'{random.randint(1980,2020)}、{random.randint(1980,2020)}、{random.randint(1980,2020)}年に優勝した。',
        lambda: f'全体の{random.randint(1,99)}/{random.randint(100,999)}にあたる。',
        lambda: f'{random.randint(1,12)}/{random.randint(1,31)}〜{random.randint(1,12)}/{random.randint(1,31)}は休みです。',
        lambda: f'{random.randint(10,99)}.{random.randint(1,12)}.{random.randint(1,31)}が期限だ。',
    ]
    fw = lambda s: s.translate(str.maketrans('0123456789/', '０１２３４５６７８９／'))
    out = []
    while len(out) < 1000:
        s = random.choice(tmpl)()
        if random.random() < 0.2:
            s = fw(s)
        out.append(s)
    return out


def stress():
    blocks = [(range(0x4E00, 0xA000), 1), (range(0x3400, 0x4DC0), 20), (range(0x20000, 0x2A6E0), 200),
              (range(0x21, 0x7F), 1), (range(0xA1, 0x250), 1), (range(0x2010, 0x2C00), 1), (range(0x3001, 0x3100), 1),
              (range(0xF900, 0xFB00), 1), (range(0xFF01, 0xFFF0), 1)]
    out = []
    for block, step in blocks:
        s = ''.join(chr(c) for c in block[::step] if chr(c) not in '"\\')   # shape_json does not escape these
        out += [s[i:i + 40] for i in range(0, len(s), 40)]
    # A character that becomes several words, one by one: in a row (㌘㌙) the words would run across the characters.
    out += [f'昨日{chr(c)}の話' for c in (*range(0x2474, 0x249C), *range(0x3200, 0x3400))]
    out += [f'犬{chr(c)}が好き' for c in range(0x1F000, 0x1FB00) if unicodedata.category(chr(c)) == 'So']
    out += [f'犬{e}が好き' for e in ('❤\ufe0f', '👍\U0001F3FD', '🇯🇵', '🅿\ufe0f', '1\ufe0f\u20e3', '🏴\U000E0067\U000E0062\U000E0065\U000E006E\U000E0067\U000E007F')]
    return out + [
        'ﾊﾟｿｺﾝを使う。', '㍻31年と㋿元年', 'か\u3099くせいが来た', '葛\U000E0100城市の辻\U000E0101さん', '𠮷野家で𩸽を食べる',
        '👨\u200d👩\u200d👧と行く', '東京\u3000都\tに 行く', '、。、。', '漢', '々', '東京' * 1000, 'e\u0301cole の先生',
        '明日ﾞ', '（株）山田', '㈱山田', '山田㍿です。', '１００㎏の荷物', 'ｱｲｳ漢字ｴｵ', '\u200b漢\u200d字', '日本\u2060語']


def main():
    src, model, outdir = sys.argv[1:4]
    os.makedirs(outdir, exist_ok=True)
    text = tatoeba(src)
    sets = {name: from_ids(text, name) for name in ['eval', 'num2000', 'money900', 'datetat58']}
    sets['time1000'] = time1000(zones_of(model))
    sets['date1000'] = date1000()
    sets['stress'] = stress()
    for name, lines in sets.items():
        with open(os.path.join(outdir, name + '.txt'), 'w', encoding='utf-8') as f:
            f.write(''.join(t + '\n' for t in lines))
        print(name, len(lines))


if __name__ == '__main__':
    main()
