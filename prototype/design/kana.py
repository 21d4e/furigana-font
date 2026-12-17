"""One spelling for long vowels, so that とうきょう and とーきょー compare equal."""
import re

ROWS = ("あかがさざただなはばぱまやらわぁゃ", "いきぎしじちぢにひびぴみりぃ", "うくぐすずつづぬふぶぷむゆるぅゅ", "えけげせぜてでねへべぺめれぇ", "おこごそぞとどのほぼぽもよろをぉょ")
LONG = {"あ": (0,), "い": (1, 3), "う": (2, 4), "え": (3,), "お": (4,)}


def canon(s):
    s = "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s if not c.isspace())
    out = ""
    for c in s:
        row = next((i for i, r in enumerate(ROWS) if out and out[-1] in r), None)
        out += "ー" if row in LONG.get(c, ()) else c
    return re.sub("ー+", "ー", out)
