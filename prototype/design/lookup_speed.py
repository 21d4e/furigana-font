# Where does the shaping time go? Drop groups of lookups from the feature and time the rest.
# usage (from prototype/): lookup_speed.py font.ttf labelled.jsonl   (font.ttf.fea next to the font; 3,000 test sentences)
import re, io, time, sys
from fontTools.ttLib import TTFont
import uharfbuzz as hb
sys.path.insert(0, "feasibility/distill"); from distill import load
FONT, DATA = sys.argv[1:3]
lines = [t for t, _ in load(DATA, 3000, 130000)]
names = [m.group(1) for m in re.finditer(r"(?m)^(?:  )?lookup ([A-Za-z0-9_.]+) (?:useExtension )?\{", open(FONT + ".fea").read())]
f = TTFont(FONT); g = f["GSUB"].table
assert len(names) == len(g.LookupList.Lookup), (len(names), len(g.LookupList.Lookup))
feat = g.FeatureList.FeatureRecord[0].Feature; full = list(feat.LookupListIndex)
def run(label, keep):
    feat.LookupListIndex = [i for i in full if keep(names[i])]; feat.LookupCount = len(feat.LookupListIndex)
    buf = io.BytesIO(); f.save(buf); font = hb.Font(hb.Face(buf.getvalue()))
    best = 1e9
    for _ in range(3):
        t0 = time.perf_counter()
        for t in lines:
            b = hb.Buffer(); b.add_str(t); b.guess_segment_properties(); hb.shape(font, b, {})
        best = min(best, time.perf_counter() - t0)
    print(f"{label}: {len(feat.LookupListIndex)} lookups, {1e6 * best / sum(map(len, lines)):.2f} us/char", flush=True)
run("everything", lambda n: True)
run("without the reading rules", lambda n: not n.startswith("READINGS"))
run("without the word list", lambda n: not n.startswith("LEX"))
run("without both", lambda n: not n.startswith(("LEX", "READINGS")))
run("expansion only", lambda n: n == "EXPAND")
run("expansion + reading rules", lambda n: n == "EXPAND" or n.startswith("READINGS"))
