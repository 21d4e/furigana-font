"""Generate the okurigana table for the test shaper from the prototype data."""
import json, sys
d = json.load(open(sys.argv[1]))
GODAN = {"る": "らりるれろっ", "く": "かきくけこいっ", "ぐ": "がぎぐげごい", "す": "さしすせそ", "む": "まみむめもん",
         "ぶ": "ばびぶべぼん", "ぬ": "なにぬねのん", "つ": "たちつてとっ", "う": "わいうえおっ", "い": "いくかけさ"}
rows, seen = [], set()
for c, pairs in d["okuri"].items():
    for stem, oku in pairs:
        for ctx in ([oku[:-1]] if len(oku) >= 2 else list(GODAN.get(oku, oku))):
            if (c, ctx) in seen or len(ctx) > 3: continue
            seen.add((c, ctx))
            cps = [ord(k) for k in ctx] + [0] * (3 - len(ctx))
            rows.append(f"  {{0x{ord(c):X}, {{0x{cps[0]:X}, 0x{cps[1]:X}, 0x{cps[2]:X}}}, {d['readings'][c].index(stem)}}},")
rows.sort(key=lambda r: -sum(x != "0x0" for x in r.split("{")[2].split("}")[0].split(", ")))  # longest context first
print("static const struct rule { unsigned kanji; unsigned ctx[3]; unsigned reading; } RULES[] = {\n" + "\n".join(rows) + "\n};")
