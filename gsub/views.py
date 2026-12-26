"""The two ways an application hands a line to the font.

Safari shapes a line of Japanese as a whole. Chromium cuts it where kanji and kana meet and shapes each run by itself, so a rule there
never sees the okurigana. Rules are therefore learned from every sentence twice: whole, and as Chromium's runs.
"""

from rules import is_han


def script(c):
    return "han" if is_han(c) else "kana" if "ぁ" <= c <= "ヿ" else "latin" if c.isalpha() else None


def chromium_runs(text):
    """[(start, end)] as measured in Chromium: common characters go with the script before them (after them at the start)"""
    s = [script(c) for c in text]
    for i in range(len(s)):
        if s[i] is None and i:
            s[i] = s[i - 1]
    nxt = next((x for x in s if x), "han")
    s = [x or nxt for x in s]
    cuts = [0] + [i for i in range(1, len(s)) if s[i] != s[i - 1]] + [len(s)]
    return list(zip(cuts, cuts[1:]))


def views(data):
    """[(text, labels)]: every text whole, then every text as Chromium's runs"""
    return data + [(t[a:b], lab[a:b]) for t, lab in data for a, b in chromium_runs(t) if any(x is not None for x in lab[a:b])]
