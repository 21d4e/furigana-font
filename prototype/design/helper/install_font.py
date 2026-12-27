"""num.ttf under a name of its own, to install beside other versions.  usage: install_font.py num.ttf "Furigana Trial" out.ttf"""

import sys

from fontTools.ttLib import TTFont

src, name, out = sys.argv[1:]
f = TTFont(src)
for n in f["name"].names:
    if n.nameID in (1, 3, 4):
        n.string = name
    elif n.nameID == 6:
        n.string = name.replace(" ", "")
f.save(out)
