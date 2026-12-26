"""How ruby looks, for both fonts, and how far it may reach. In words: README.md. All lengths are parts of an em.

The GSUB font draws every ruby in advance with these functions. The Wasm font draws single kana with them and works out
their places from the free space in each line; wasm/make_font.py writes the numbers into the font, so wasm/src/lib.rs has
none of its own."""

SIZE = 0.5  # of a kana, against the text
BASELINE = 0.94  # above that of the text
ASCENT = 1.4  # the line height above the baseline that this needs
LEAN = 0.25  # how far a long ruby may reach over a neighbour; in the Wasm font, over kanji and letters only
EDGE_LEFT, EDGE_RIGHT = 0.0625, 0.1875  # the same where no neighbour is in sight, or a narrow one; together they fit a space
NARROW = 0.5  # GSUB font: a neighbour narrower than this is narrow
REACH = 0.5  # Wasm font: the furthest a long ruby may reach over anything else: one kana of ruby
GAP = 0.125  # Wasm font: what two long rubies leave free between them, if there is room
SQUEEZE = 0.8  # Wasm font: a long ruby first becomes this narrow, against its full width, and only then reaches over its neighbours
SPREAD = 1.6  # over several characters kana move apart, up to this many times their width


def fit(n, room):
    """the width of each of n kana, so that they fit into `room`"""
    return min(SIZE, room / max(n, 1))


def arrange(n, room, several=False):
    """n kana in the middle of `room` -> width of a kana, distance from one to the next, where the first starts.
    several: over more than one character"""
    k = fit(n, room)
    step = max(k, room / n) if n > 1 else k
    if several:
        step = min(step, SPREAD * k)  # もず on 百舌鳥 stays one word in the middle
    return k, step, (room - (step * (n - 1) + k)) / 2


def put(pen, glyph, k, x, em):
    """one kana, k wide, at x (in font units), as a component of the glyph being drawn"""
    pen.addComponent(glyph, (k, 0, 0, SIZE, round(x), round(BASELINE * em)))


def line_height(font):
    """lets lines have room for the ruby"""
    font["hhea"].ascent = font["OS/2"].sTypoAscender = font["OS/2"].usWinAscent = round(ASCENT * font["head"].unitsPerEm)
