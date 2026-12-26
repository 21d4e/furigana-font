"""places.py without a font: the rules' reading is always "none".  usage: plain_places.py base.ttf numbering.npz out.npz name=texts.jsonl[:first[:last]] ..."""
import sys
sys.path.insert(0,'gsub/corrections')
import places
from fontTools.ttLib import TTFont
from rules import BARE, is_han
have=set(map(chr,TTFont(sys.argv[1]).getBestCmap()))
places.reader=lambda font:(lambda t:[BARE if is_han(c) and c in have else None for c in t],)
places.main(*sys.argv[1:])
