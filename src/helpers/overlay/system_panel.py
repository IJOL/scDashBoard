"""The map of the system in the overlay's band: what system_view.py says, drawn from above, with the
list beside it that the map of a planet has (map_panel.py, which asks for this one in space).

Names go by steps, so that it is no wall of words: planets, jump points, stations, and whatever is mine or the
group's, always; the moons, the Lagrange points and the small ones as one goes nearer.
"""

import re

from .map_panel import DOWN, LEFT, MAP_SIZE, NAME_H, NAME_SIZE, NAME_X, RING, SAYS, shape
from .panel import A, AMBER, CYAN, DARK, DIM, GREEN, STATUS_COLORS, TEXT
from .system_view import DRAWN, orbit, place_in

STAR = (255, 190, 90)
CODE = re.compile(r"([A-Z]{3}-L\d) ")  # "HUR-L4 Melodic Fields Station"
WORLD = (90, 140, 170)
ALWAYS = ("contract", "saved", "me", "meet", "pilot", "planet", "jump", "station")
# From how near (metres from top to bottom) each of the others has its name.
NAMED = {"moon": 4e9, "point": 1.5e10, "base": 1.2e9, "cluster": 1.2e9, "array": 6e8}
COLOURS = {"planet": CYAN, "moon": CYAN, "jump": GREEN, "station": GREEN, "contract": AMBER, "me": TEXT, "saved": CYAN, "meet": GREEN}


def short(name) -> str:
    """How it is called on the map, where there is little room: the list has it whole."""
    code = CODE.match(name)
    return code[1] if code else name.removesuffix(" Jump Point")


def _dot(c, item, x, y, near):
    if item.kind in ("planet", "moon"):
        c.circle(x, y, 4 if item.kind == "planet" else 3, A(WORLD), A(CYAN, 0.7), 1)
    elif item.kind in ("jump", "station"):
        c.poly([(x, y - 5), (x + 5, y), (x, y + 5), (x - 5, y)], None, A(GREEN), 1.4, True)
    elif item.kind == "point":
        c.circle(x, y, 2.5, None, A(CYAN, 0.7), 1)
    else:
        c.circle(x, y, 2.2 if near else 1.3, A(DIM, 0.85))


def draw(c, shown, y, width):
    """The map alone, for the band at `y`."""
    top, (wide, tall) = y + DOWN, MAP_SIZE[width]
    c.rect(LEFT, top, wide, tall, A((5, 10, 16), 0.95), None)
    if not shown.body:
        return
    frame = shown.frame

    def at(where):
        found = place_in(frame, where)
        return (LEFT + found[0] * wide, top + found[1] * tall) if found is not None else None
    for circle in shown.orbits:
        for x1, y1, x2, y2 in orbit(*circle, frame):
            c.line(LEFT + x1 * wide, top + y1 * tall, LEFT + x2 * wide, top + y2 * tall, A(CYAN, 0.2), 1)
    star = at((0.0, 0.0))
    if star is not None:
        c.circle(*star, 5, A(STAR))
    if shown.jump is not None:
        x1, y1, x2, y2, _gone = (value * 1e9 for value in shown.jump)
        line = _line(frame, (x1, y1), (x2, y2))
        if line is not None:
            c.line(LEFT + line[0] * wide, top + line[1] * tall, LEFT + line[2] * wide, top + line[3] * tall, A(AMBER), 1.6)
    named = []
    for item in shown.items:
        where = at(item.at) if frame.span <= DRAWN.get(item.kind, 1e99) else None
        if where is not None:
            _dot(c, item, *where, frame.span <= NAMED.get(item.kind, 0))
            if item.kind in ALWAYS or frame.span <= NAMED[item.kind] or item.at == shown.ring:
                named.append((item, *where))
    for item in reversed(shown.marks):  # my contract over the others
        where = at(item.at)
        if where is not None:
            shape(c, item.kind, STATUS_COLORS.get(item.status, DIM) if item.kind == "pilot" else COLOURS[item.kind], *where)
            named.append((item, *where))
    _names(c, named, top, wide, tall)
    ring = at(shown.ring) if shown.ring is not None else None
    if ring is not None:
        c.circle(*ring, RING, None, A(CYAN), 1.6)


def _line(frame, one, other):
    from .system_view import _clipped
    a, b = ((0.5 + (x - frame.x) / (frame.span * 2), 0.5 - (y - frame.y) / frame.span) for x, y in (one, other))
    return _clipped(*a, *b)


def _names(c, named, top, wide, tall):
    """As on a planet's map: at a side, above or below, the first that is free; with none, the list has it."""
    order, taken = {kind: number for number, kind in enumerate(ALWAYS)}, []
    for item, x, y in sorted(named, key=lambda one: order.get(one[0].kind, 9)):
        word = SAYS.get(item.kind) or short(item.name)
        small = item.kind not in ALWAYS and item.kind != "moon"
        size = NAME_SIZE - small
        width = c.text_width(word, size, 700) + 6
        middle = min(max(x - width / 2, LEFT), LEFT + wide - width)
        for left, over in ((x + NAME_X, y - 8), (x - NAME_X - width, y - 8), (middle, y - 8 - NAME_H - 1), (middle, y + 7)):
            box = left, over, left + width, over + NAME_H
            if box[0] >= LEFT and box[2] <= LEFT + wide and over >= top and box[3] <= top + tall and not any(
                    box[0] < other[2] and other[0] < box[2] and box[1] < other[3] and other[1] < box[3] for other in taken):
                taken.append(box)
                c.rect(left, over, width, NAME_H, A(DARK, 0.72), None, 0, 2)
                colour = STATUS_COLORS.get(item.status, DIM) if item.kind == "pilot" else COLOURS.get(item.kind, DIM)
                c.text(left + 3, over + 11, word, size, A(colour), "l", 700)
                break
