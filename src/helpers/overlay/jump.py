"""The jump under way, drawn in the free half of the own block: where from, how far along the
ship is, and where to, with the destination's planet as a disc.

Design of 2026-12-27 (section 4 of the maps and on-foot design). It is drawn with panel.py's
own pieces, as foot.py is; panel.py asks for it while `S.jump` says that there is one.
"""

from .panel import A, CYAN, DIM, TEXT, fit

X1, X2, Y = 400, 676, 44           # the way, in the full layout
NAMES_DY = 9                       # the names stand so far above it, a little out of its ends
OUT = 4
NAMES_AIR = 12
DISC_X, DISC_R = 706, 17           # its centre is on the way
COMPACT_X, COMPACT_X2, COMPACT_Y = 250, 402, 37
COMPACT_MIN = 60                   # a shorter way says nothing
STATUS_AIR = 14
SHIP = 5                           # where the arrow's tail is; with the nose, all the ship's place
NOSE = 9
STEPS = 2                          # px that the ship moves at a time: each one is a redraw
DISC_SIZE = 2 * DISC_R


def steps(S):
    """How far along the ship is, as the eye sees it: what makes the overlay draw again."""
    return None if S.jump is None else (S.jump.origin, S.jump.to, round(S.jump.gone * (X2 - X1) / STEPS))


def _way(c, x1, x2, y, gone):
    """The line that has gone, the ship, and the dashes that are left, between two marks."""
    first, last = x1 + SHIP + 7, x2 - NOSE - 7  # the ship is never over the marks
    x = first + (last - first) * gone
    if x - SHIP - 1 > x1 + 5:
        c.line(x1 + 5, y, x - SHIP - 1, y, A(CYAN), 2.4)
    dash = x + NOSE + 4
    while dash < x2 - 8:
        c.line(dash, y, dash + 4, y, A(CYAN, 0.5), 1.4)
        dash += 9
    c.circle(x1, y, 3.6, A(CYAN))
    c.circle(x2, y, 4.4, None, A(CYAN), 1.6)
    c.poly([(x + NOSE, y), (x - SHIP, y - 5.5), (x - SHIP + 3, y), (x - SHIP, y + 5.5)], A(TEXT), None, 0, True)


def draw(c, S):
    """The strip of the full layout."""
    jump = S.jump
    _way(c, X1, X2, Y, jump.gone)
    room = X2 - X1 + 2 * OUT - NAMES_AIR
    wants = [c.text_width(name, 11, 600) if name else 0 for name in (jump.origin, jump.to)]
    to = min(wants[1], max(room / 2, room - wants[0]))  # each half of it, or what the other leaves
    if jump.origin:
        c.text(X1 - OUT, Y - NAMES_DY, fit(c, jump.origin, 11, room - to, 600), 11, A(DIM), "l", 600)
    if jump.to:
        c.text(X2 + OUT, Y - NAMES_DY, fit(c, jump.to, 11, to, 600), 11, A(TEXT), "r", 600)
    if getattr(S, "disc", None) is not None:
        c.image(S.disc, DISC_X - DISC_R, Y - DISC_R, DISC_SIZE, DISC_SIZE)


def draw_compact(c, S, words_end):
    """The way alone, after the words of the status line that end at `words_end`; nothing when
    they leave no room for it."""
    x1 = max(COMPACT_X, words_end + STATUS_AIR)
    if COMPACT_X2 - x1 >= COMPACT_MIN:
        _way(c, x1, COMPACT_X2, COMPACT_Y, S.jump.gone)
