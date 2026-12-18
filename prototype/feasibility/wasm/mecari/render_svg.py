# Draws shape_json.c's output as an SVG: each line's glyphs at the positions HarfBuzz gave (font units).
# usage: render_svg.py font.ttf shaped.jsonl out.svg
import json, sys
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen

font = TTFont(sys.argv[1])
gs, order = font.getGlyphSet(), font.getGlyphOrder()
upem = font['head'].unitsPerEm
lines = [json.loads(l) for l in open(sys.argv[2])]
size, lead = 48, 2.0                      # px per em, line height in em
paths, width = [], 0
for row, line in enumerate(lines):
    x, base = 0, (row + 1) * lead * upem
    for gid, adv, dx, dy in line['g']:
        pen = SVGPathPen(gs)
        gs[order[gid]].draw(pen)
        d = pen.getCommands()
        if d:
            paths.append(f'<path transform="translate({x + dx},{base - dy}) scale(1,-1)" d="{d}"/>')
        x += adv
    width = max(width, x)
s = size / upem
w, h = (width + upem) * s, (len(lines) * lead + 0.6) * upem * s
open(sys.argv[3], 'w').write(
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" viewBox="{-upem / 2} 0 {width + upem} '
    f'{(len(lines) * lead + 0.6) * upem}"><rect x="{-upem / 2}" width="100%" height="100%" fill="white"/>'
    f'<g fill="black">{"".join(paths)}</g></svg>')
