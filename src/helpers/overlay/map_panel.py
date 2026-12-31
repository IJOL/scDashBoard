"""The map's band in the overlay: the map with its marks and their names, and the list of what
they are beside it; or, compact, the three nearest under it.

Design of 2026-12-27 (section 5 of the maps and on-foot design, and its pictures map.webp and
map-compact.webp). It is drawn with panel.py's own pieces, as jump.py is; panel.py asks for it
while there is an `S.map`, which map_view.py makes.
"""

from ..atlas.spots import far
from .map_view import aside, nearest, place_in
from .panel import A, AMBER, CW, CYAN, DARK, DIM, GREEN, MAP_H, STATUS_COLORS, TEXT, W, _measure, fit, hint_lines
from . import system_view
from .system_view import SystemShown

LEFT, DOWN = 10, 6                 # the map in its band
MAP_SIZE = {W: (480, 240), CW: (400, 200)}
GRID = 30                          # degrees between two lines, when there is no picture
NAME_SIZE = 10.5
NAME_X, NAME_H = 6, 14             # the ground of a name: so far from the middle of its mark, and so high
NAMES_FIRST = {"place": -1, "contract": 0, "meet": 1, "me": 2, "saved": 3}
SAYS = {"me": "YOU", "meet": "MEET"}  # on the map; the list says which
LIST_X, LIST_Y, ROW = 508, 39, 35  # the list: its left, the first name's line in the band, and between two
ROWS = 6                           # of them, or one less when there is a line at the foot
NEAR_Y, NEAR_ROW, NEAR = 222, 18, 3
BUTTON_H, BUTTON_IN, BUTTON_GAP = 19, 6, 3  # the map's own buttons: how high, how far inside, and between two
SIDE, TITLE_MIN = 20, 58
RING = 9                           # around the place that was picked


def _color(mark):
    return {"contract": AMBER, "meet": GREEN, "me": TEXT, "place": CYAN, "saved": CYAN, "planet": CYAN, "moon": CYAN, "jump": GREEN, "station": GREEN}.get(mark.kind) or STATUS_COLORS.get(mark.status, DIM)


def _shape(c, mark, x, y):
    shape(c, mark.kind, _color(mark), x, y)


def shape(c, kind, colour, x, y):
    """A mark, by what it is: my contract a diamond, a meeting a ring with its dot, me an
    arrow, a spot that I saved a square, a pilot a disc in the colour of their status, and any other place a ring."""
    color = A(colour)
    if kind == "contract":
        c.poly([(x, y - 5.5), (x + 5.5, y), (x, y + 5.5), (x - 5.5, y)], color, A(DARK), 1, True)
    elif kind == "meet":
        c.circle(x, y, 5, None, color, 1.6)
        c.circle(x, y, 1.6, color)
    elif kind == "saved":
        c.poly([(x - 4, y - 4), (x + 4, y - 4), (x + 4, y + 4), (x - 4, y + 4)], color, A(DARK), 1, True)
    elif kind in ("jump", "station"):
        c.poly([(x, y - 5), (x + 5, y), (x, y + 5), (x - 5, y)], None, color, 1.4, True)
    elif kind == "place":
        c.circle(x, y, 4.5, None, color, 1.6)
    elif kind == "me":
        c.poly([(x, y - 6), (x + 5, y + 5), (x, y + 2.4), (x - 5, y + 5)], color, A(DARK), 1, True)
    else:
        c.circle(x, y, 4, color, A(DARK), 1)


def _grid(c, frame, top, wide, tall):
    """What there is to go by without a picture."""
    for degrees in range(0, 360, GRID):
        x = 0.5 + ((degrees - frame.longitude + 180) % 360 - 180) / 360 * frame.zoom
        if 0 < x < 1:
            c.line(LEFT + x * wide, top, LEFT + x * wide, top + tall, A(CYAN, 0.14), 1)
    for degrees in range(-60, 61, GRID):
        y = 0.5 - (degrees - frame.latitude) / 180 * frame.zoom
        if 0 < y < 1:
            c.line(LEFT, top + y * tall, LEFT + wide, top + y * tall, A(CYAN, 0.14), 1)


def _names(c, marks, top, wide, tall):
    """The names of the marks, on a dark ground: at the right of each, else at its left, above
    or below, the first that stays in the map and touches no other. With none there is no
    name: the list has it."""
    taken = []
    for mark, x, y in sorted(marks, key=lambda one: 10 if aside(one[0]) else NAMES_FIRST.get(one[0].kind, 9)):
        word = SAYS.get(mark.kind, mark.name)
        width = c.text_width(word, NAME_SIZE, 700) + 6
        middle = min(max(x - width / 2, LEFT), LEFT + wide - width)
        for left, over in ((x + NAME_X, y - 8), (x - NAME_X - width, y - 8), (middle, y - 8 - NAME_H - 1), (middle, y + 7)):
            box = left, over, left + width, over + NAME_H
            if box[0] >= LEFT and box[2] <= LEFT + wide and over >= top and box[3] <= top + tall and not any(
                    box[0] < other[2] and other[0] < box[2] and box[1] < other[3] and other[1] < box[3] for other in taken):
                taken.append(box)
                c.rect(left, over, width, NAME_H, A(DARK, 0.72), None, 0, 2)
                c.text(left + 3, over + 11, word, NAME_SIZE, A(_color(mark)), "l", 700)
                break


def _list(c, shown, y):
    """The planet, and what each mark is, with how far from me; at the foot, how many more
    there are and who is on none of this."""
    right = W - 12
    foot = bool(shown.elsewhere) or sum(not aside(row.mark) for row in shown.rows) > ROWS  # the other saved spots take the room there is
    rows = shown.rows[:ROWS - foot]
    measured = any(row.km is not None for row in rows)
    title_room = right - LIST_X - (c.text_width("from you", 10.5, 600) + 10 if measured else 0)
    c.text(LIST_X, y + 16, fit(c, shown.title.upper(), 13, title_room, 700), 13, A(TEXT), "l", 700)
    if measured:
        c.text(right, y + 16, "from you", 10.5, A(DIM), "r", 600)
    for number, (mark, km) in enumerate(rows):
        base = y + LIST_Y + number * ROW
        _shape(c, mark, LIST_X + 6, base - 4)
        room = right - LIST_X - 18
        if km is not None:
            c.text(right, base, far(km), 12, A(TEXT), "r", 600)
            room -= c.text_width(far(km), 12, 600) + 10
        c.text(LIST_X + 18, base, fit(c, mark.name, 12, room, 600), 12, A(TEXT), "l", 600)
        c.text(LIST_X + 18, base + 14, fit(c, mark.note, 10.5, right - LIST_X - 18, 600), 10.5, A(DIM), "l", 600)
    if foot:
        more = len(shown.rows) - len(rows)
        words = " \u00b7 ".join([f"+{more} more"] * (more > 0) + [f"Not here: {', '.join(shown.elsewhere)}"] * bool(shown.elsewhere))
        c.text(LIST_X, y + LIST_Y + len(rows) * ROW + 2, fit(c, words, 10.5, right - LIST_X, 600), 10.5, A(DIM), "l", 600)


def _nearest(c, shown, y):
    picked = shown.rows[:1] if shown.ring is not None else ()
    first = system_view.nearest if isinstance(shown, SystemShown) else nearest
    for number, (mark, km) in enumerate((*picked, *first(shown.rows[len(picked):], NEAR - len(picked)))):
        base = y + NEAR_Y + number * NEAR_ROW
        _shape(c, mark, 18, base - 4)
        room = CW - 12 - 30
        if km is not None:
            c.text(CW - 12, base, far(km), 11.5, A(TEXT), "r", 600)
            room -= c.text_width(far(km), 11.5, 600) + 10
        c.text(30, base, fit(c, mark.name, 11.5, room, 600), 11.5, A(TEXT), "l", 600)


def button_rects(shown, width) -> dict:
    """{name: (x, y, w, h)} of the map's own buttons, from the top left of the panel's column
    and of the band."""
    measure, right, (wide, tall) = _measure(), LEFT + MAP_SIZE[width][0] - BUTTON_IN, MAP_SIZE[width]
    top, foot = DOWN + BUTTON_IN, DOWN + tall - BUTTON_IN - BUTTON_H
    widths = {button.name: measure.text_width(button.says, 11, 700) + 16 for button in shown.buttons}
    name = min(max(TITLE_MIN, widths.get("map_auto", 0)), wide / 2 - 60)
    where = {"map_prev": (LEFT + BUTTON_IN, top, SIDE), "map_auto": (LEFT + BUTTON_IN + SIDE + BUTTON_GAP, top, name),
             "map_space": (LEFT + BUTTON_IN, top + BUTTON_H + BUTTON_GAP, widths.get("map_space", 0)),
             "map_next": (LEFT + BUTTON_IN + SIDE + 2 * BUTTON_GAP + name, top, SIDE),
             "map_minus": (right - 2 * SIDE - BUTTON_GAP, foot, SIDE), "map_plus": (right - SIDE, foot, SIDE),
             "map_meet": (right - widths.get("map_meet", 0), top, widths.get("map_meet", 0)),
             "map_back": (right - widths.get("map_back", 0), top, widths.get("map_back", 0)),
             "map_share": (right - widths.get("map_share", 0), top + BUTTON_H + BUTTON_GAP, widths.get("map_share", 0)),
             "map_forget": (right - widths.get("map_forget", 0), top + (2 if "map_share" in widths else 1) * (BUTTON_H + BUTTON_GAP), widths.get("map_forget", 0)),
             "map_here": (right - widths.get("map_here", 0), top + (BUTTON_H + BUTTON_GAP if "map_meet" in widths else 0), widths.get("map_here", 0))}
    return {button.name: (*where[button.name], BUTTON_H) for button in shown.buttons}


def _buttons(c, shown, y, width):
    rects = button_rects(shown, width)
    for button in shown.buttons:
        x, down, wide, tall = rects[button.name]
        c.rect(x, y + down, wide, tall, A(DARK, 0.92), A(CYAN, 1.0 if button.works else 0.3), 1, 3)
        c.text(x + wide / 2, y + down + tall - 5.5, fit(c, button.says, 11, wide - 8, 700), 11, A(CYAN, 1.0 if button.works else 0.5), "c", 700)


def _hint(c, shown, top, wide, tall):
    """The line at the foot of the map, on a dark ground, beside its two buttons."""
    lines = hint_lines(c, shown.hint, wide - 2 * SIDE)
    height = 15 * len(lines) + 5
    c.rect(LEFT, top + tall - height, wide, height, A(DARK, 0.8))
    for number, line in enumerate(lines):
        c.text(LEFT + 6, top + tall - height + 14 + 15 * number, line, 11, A(AMBER), "l", 400)


def draw(c, S, y, width):
    """The band at `y`; returns the y under it."""
    shown, top, (wide, tall) = S.map, y + DOWN, MAP_SIZE[width]
    if isinstance(shown, SystemShown):
        c.line(10, y, width - 10, y, A(CYAN, 0.22), 1)
        from . import system_panel  # made of this module's pieces
        system_panel.draw(c, shown, y, width)
        _frame_and_list(c, shown, y, width)
        return y + MAP_H[width]
    c.line(10, y, width - 10, y, A(CYAN, 0.22), 1)
    if shown.picture is not None:
        c.image(shown.picture, LEFT, top, wide, tall)
    elif not shown.note:
        _grid(c, shown.frame, top, wide, tall)
    marks = []
    for mark, _km in shown.rows:
        at = place_in(shown.frame, mark.spot.km) if mark.spot.km else None
        if at is not None:
            marks.append((mark, LEFT + at[0] * wide, top + at[1] * tall))
    for mark, mark_x, mark_y in reversed(marks):  # my contract over the others
        _shape(c, mark, mark_x, mark_y)
    _names(c, marks, top, wide, tall)
    at = place_in(shown.frame, shown.ring) if shown.ring is not None else None
    if at is not None:
        c.circle(LEFT + at[0] * wide, top + at[1] * tall, RING, None, A(CYAN), 1.6)
    if shown.hint:
        _hint(c, shown, top, wide, tall)
    _frame_and_list(c, shown, y, width)
    return y + MAP_H[width]


def _frame_and_list(c, shown, y, width):
    """Its edge, its buttons, why there is nothing, and the list."""
    top, (wide, tall) = y + DOWN, MAP_SIZE[width]
    c.rect(LEFT, top, wide, tall, None, A(CYAN, 0.45), 1)
    _buttons(c, shown, y, width)
    lines = hint_lines(c, shown.note, wide) if shown.note else ()
    for number, line in enumerate(lines):
        c.text(LEFT + wide / 2, top + tall / 2 + 4 + (number - (len(lines) - 1) / 2) * 16, line, 11, A(DIM), "c", 400)
    if width == CW:
        _nearest(c, shown, y)
    elif shown.rows or shown.elsewhere or shown.title:
        _list(c, shown, y)
