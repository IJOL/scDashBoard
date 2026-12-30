"""The overlay's line of the way back to a saved spot (2026-12-30, user).

One line under the orders, in both layouts and both modes, while there is a spot to go back
to, and for some seconds after one of its keys: its name, the heading, how far it is and how old
that is (helpers.services.saved_spots.Line, which the overlay puts on the state as `way`). The
heading is for the compass of the game's own HUD: the telemetry's stays still for minutes. It is
made of panel.py's own pieces, and what gets shorter in a short room is the name.
"""

from .panel import A, AMBER, CYAN, DIM, GREEN, TEXT, WAY_H, fit

LEFT, RIGHT, APART = 25, 12, 10
SIZE = 12
COLOURS = {"way": (TEXT, TEXT), "here": (TEXT, GREEN), "wait": (DIM, AMBER), "note": (AMBER, AMBER)}  # of the name, and of the right


def draw(c, S, y, width):
    """The line, with its top at `y`."""
    line, base = S.way, y + 15.5
    name, right = COLOURS[line.tone]
    c.line(10, y + 1, width - 10, y + 1, A(CYAN, 0.22), 1)
    if line.tone in ("way", "here"):
        c.rect(1, y + 2, width - 2, WAY_H - 2, A(CYAN, 0.08))
    c.poly([(14, base - 9.5), (18, base - 4), (14, base + 1.5), (10, base - 4)], A(GREEN if line.tone == "here" else CYAN), None, 1, True)
    edge = width - RIGHT
    for words, colour in ((line.right, right), (line.middle, CYAN)):
        if words:
            words = fit(c, words, SIZE, (width - LEFT - RIGHT) * 0.6, 700)
            c.text(edge, base, words, SIZE, A(colour), "r", 700)
            edge -= c.text_width(words, SIZE, 700) + APART
    c.text(LEFT, base, fit(c, line.name, SIZE, edge - LEFT, 600), SIZE, A(name), "l", 600)
