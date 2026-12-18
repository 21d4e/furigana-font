"""Cumulative shaping time as the feature's lookups are added one by one. usage (from prototype/): speed_prefix.py font.ttf labelled.jsonl  (font.ttf.fea next to the font; 3,000 test sentences)"""
import io, re, sys, time
sys.path.insert(0, "feasibility/distill")
from distill import load
import uharfbuzz as hb
from fontTools.ttLib import TTFont
FONT, DATA = sys.argv[1:3]
names = [m.group(1) for m in re.finditer(r"(?m)^(?:  )?lookup ([A-Za-z0-9_.]+) (?:useExtension )?\{", open(FONT + ".fea").read())]
f = TTFont(FONT); feat = f["GSUB"].table.FeatureList.FeatureRecord[0].Feature; full = list(feat.LookupListIndex)
lines = [t for t, _ in load(DATA, 3000, 130000)]
nchar = sum(map(len, lines))
prev = 0
for k in range(len(full) + 1):
    feat.LookupListIndex = full[:k]; feat.LookupCount = k
    buf = io.BytesIO(); f.save(buf); font = hb.Font(hb.Face(buf.getvalue()))
    best = 1e9
    for _ in range(5):
        t0 = time.perf_counter()
        for t in lines:
            b = hb.Buffer(); b.add_str(t); b.guess_segment_properties(); hb.shape(font, b, {})
        best = min(best, time.perf_counter() - t0)
    us = 1e6 * best / nchar
    print(f"+{names[full[k-1]] if k else '(none)'}: {us:.2f} us/char (+{us - prev:.2f})", flush=True)
    prev = us
