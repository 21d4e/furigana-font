"""usage: embed.py in.ttf shaper.wasm out.ttf [model.bin] -- put a Wasm shaper (and a stand-in model table) in a font"""
import sys
from fontTools.ttLib import TTFont, newTable
f = TTFont(sys.argv[1])
t = newTable("Wasm"); t.data = open(sys.argv[2], "rb").read(); f["Wasm"] = t
if len(sys.argv) > 4:
    m = newTable("Mdl "); m.data = open(sys.argv[4], "rb").read(); f["Mdl "] = m
f.save(sys.argv[3])
