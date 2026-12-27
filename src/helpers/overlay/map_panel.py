"""The map band of the overlay: the map itself, its marks with their names, and the list
beside it; and, compact, the three nearest under it.

Design of 2026-12-27 (section 5 of the maps and on-foot design), plan task 2 of
docs/superpowers/plans/2026-12-27-map.md, and the two pictures of the design
(assets/2026-12-27-maps/map.webp and map-compact.webp) the drawing follows. It is drawn with
panel.py's own pieces, as jump.py is; panel.py asks for it while `S.map` says there is one.

The band sits under the pilots and the orders and above the messages, so neither a message
nor the line being written pushes it. It goes at every redraw while the map is open: what a
mark needs is remembered or cheap (the canvas remembers the widths it measures with), and a
name is placed whole first — on its side, else cut only when it genuinely does not fit.
"""

from ..atlas.spots import far
from .map_view import nearest, place_in
from .panel import A, AMBER, CW, CYAN, DARK, DIM, GREEN, STATUS_COLORS, TEXT, fit

# The band in the two layouts: how tall it is, and the map in it (x, width, height).
MAP_H, COMPACT_H = 252, 262
FULL_BOX = (10, 480, 240)
COMPACT_BOX = (10, 400, 200)
AIR = 6                    # the map stands so far down in the band
NAME_SIZE, NAME_WEIGHT = 10.5, 700
NAME_AIR = 7               # from the mark to the name, and the name's ground around it
LIST_X = 508               # the list at the right of the map, in the full layout
LIST_FIRST = 48            # the first row's name, so far under the band's top
ROW_STEP = 35              # between two rows of the list
NEAR_FIRST, NEAR_STEP = 216, 18   # ... and between the three nearest, compact
GRID = 30                  # degrees between the lines of the grid, when there is no picture
ORDER = {"contract": 0, "meet": 1, "me": 2, "pilot": 3}   # whose names go first
WORDS = {"me": "YOU", "meet": "MEET"}                     # what the own and meeting marks say


def _colour(mark):
    """The colour of a mark, and of its name on the map."""
    if mark.kind == "contract":
        return AMBER
    if mark.kind == "meet":
        return GREEN
    if mark.kind == "me":
        return TEXT
    return STATUS_COLORS.get(mark.status, DIM)


def _mark(c, mark, x, y):
    """One mark, as in the pictures: my contract an amber diamond, a pilot a disc in the
    colour of their status, a meeting a green ring with its dot, me an arrow. Each with a
    dark edge."""
    kind = mark.kind
    if kind == "contract":
        c.poly([(x, y - 5.5), (x + 5.5, y), (x, y + 5.5), (x - 5.5, y)], A(AMBER), A(DARK), 1)
    elif kind == "pilot":
        c.circle(x, y, 4, A(_colour(mark)), A(DARK), 1)
    elif kind == "meet":
        c.circle(x, y, 5, None, A(GREEN), 1.6)
        c.circle(x, y, 1.6, A(GREEN))
    else:
        c.poly([(x + 8, y), (x - 6, y - 5), (x - 6, y + 5)], A(TEXT), A(DARK), 1)


def _grid(c, shown, left, top, w, h):
    """The dim grid every 30 degrees, where the picture does not go: what the frame leaves
    out is not drawn."""
    lon0, lat0, zoom = shown.frame.longitude, shown.frame.latitude, shown.frame.zoom
    for step in range(0, 360, GRID):
        across = 0.5 + (((step - lon0 + 180.0) % 360.0) - 180.0) / (360.0 / zoom)
        if 0.0 <= across <= 1.0:
            c.line(left + across * w, top, left + across * w, top + h, A(CYAN, 0.10), 1)
    for step in range(-60, 61, GRID):
        down = 0.5 - (step - lat0) / (180.0 / zoom)
        if 0.0 <= down <= 1.0:
            c.line(left, top + down * h, left + w, top + down * h, A(CYAN, 0.10), 1)


def _name(c, word, px, py, left, top, w, h, placed):
    """Where a mark's name goes: at the right of the mark, else at its left, above or below
    — the first that stays in the map and touches no other name, whole before it is cut
    (review of 335: the room beside the words is seen first); None when no side holds it."""
    tw = c.text_width(word, NAME_SIZE, NAME_WEIGHT)

    def free(x0, x1, baseline):
        if x0 < left or x1 > left + w or baseline - 9 < top or baseline + 2 > top + h:
            return False
        return not any(x0 < q[2] and q[0] < x1 and baseline - 9 < q[3] and q[1] < baseline + 2
                       for q in placed)

    for x0, baseline in ((px + NAME_AIR, py),
                         (px - NAME_AIR - tw - 6, py),
                         (min(max(px - (tw + 6) / 2, left), left + w - tw - 6), py - 9),
                         (min(max(px - (tw + 6) / 2, left), left + w - tw - 6), py + 15)):
        if free(x0, x0 + tw + 6, baseline):
            placed.append((x0, baseline - 9, x0 + tw + 6, baseline + 2))
            return x0, baseline, word
    for x0, room, baseline in ((px + NAME_AIR, left + w - px - NAME_AIR - 6, py),
                               (left + 6, px - NAME_AIR - left - 6, py)):
        if room >= 24:
            cut = fit(c, word, NAME_SIZE, room, NAME_WEIGHT)
            cw = c.text_width(cut, NAME_SIZE, NAME_WEIGHT) + 6
            if cw <= room + 6 and free(x0, x0 + cw, baseline):
                placed.append((x0, baseline - 9, x0 + cw, baseline + 2))
                return x0, baseline, cut
    # above or below, centred on the mark with the width the cut leaves, shifted to stay in
    cut = fit(c, word, NAME_SIZE, w - 6, NAME_WEIGHT)
    cw = c.text_width(cut, NAME_SIZE, NAME_WEIGHT) + 6
    if cw <= w:
        x0 = min(max(px - cw / 2, left), left + w - cw)
        for baseline in (py - 9, py + 15):
            if free(x0, x0 + cw, baseline):
                placed.append((x0, baseline - 9, x0 + cw, baseline + 2))
                return x0, baseline, cut
    return None


def _names(c, shown, left, top, w, h):
    """The names of the marks: the contract's, the meetings' and mine before the pilots'."""
    placed = []
    for row in sorted(shown.rows, key=lambda row: ORDER.get(row.mark.kind, 9)):
        mark = row.mark
        if not (mark.spot and mark.spot.km):
            continue
        where = place_in(shown.frame, mark.spot.km)
        if where is None:
            continue
        word = WORDS.get(mark.kind, mark.name)
        said = _name(c, word, left + where[0] * w, top + where[1] * h, left, top, w, h, placed)
        if said is None:
            continue
        x0, baseline, word = said
        c.rect(x0 - 3, baseline - 10, c.text_width(word, NAME_SIZE, NAME_WEIGHT) + 6, 13, A(DARK, 0.85))
        c.text(x0, baseline, word, NAME_SIZE, A(_colour(mark)), "l", NAME_WEIGHT)


def _list(c, shown, y):
    """The list at the right of the map: the planet and `from you`, then each mark with what
    it is, how far at the right, and at the foot who is elsewhere and how many are left."""
    top = y + AIR
    x1 = 840 - 12
    rows = shown.rows
    more = len(rows) - 5 if len(rows) > 5 or shown.elsewhere else 0
    foot = []
    if more > 0:
        foot.append(f"+{more} more")
    if shown.elsewhere:
        foot.append("Not here: " + ", ".join(shown.elsewhere))
    shown = shown._replace(rows=rows[:5 if foot else 6]) if (foot or len(rows) > 6) else shown
    c.text(LIST_X, top + 18, (shown.title or shown.body).upper(), 12, A(TEXT), "l", 700)
    if any(row.km is not None for row in shown.rows):
        c.text(x1, top + 18, "from you", 11, A(DIM), "r", 600)
    for k, row in enumerate(shown.rows):
        name_y = top + LIST_FIRST + k * ROW_STEP
        _mark(c, row.mark, 514, name_y - 4)
        words = far(row.km) if row.km is not None else ""
        room = x1 - (c.text_width(words, 11, 600) if words else 0) - 8 - 526
        name = fit(c, row.mark.name, 12, room, 600)
        c.text(526, name_y, name, 12, A(TEXT), "l", 600)
        if words:
            c.text(x1, name_y, words, 11, A(TEXT), "r", 600)
        if row.mark.note:
            c.text(526, name_y + 14, fit(c, row.mark.note, 10.5, x1 - 526), 10.5, A(DIM), "l", 400)
    if foot:
        c.text(LIST_X, top + LIST_FIRST + (len(shown.rows) - 1) * ROW_STEP + 28,
               fit(c, " · ".join(foot), 10.5, x1 - LIST_X), 10.5, A(DIM), "l", 400)


def _near(c, shown, y):
    """Compact: the three nearest under the map, one line each."""
    top = y + AIR
    for k, row in enumerate(nearest(shown.rows, 3)):
        base = top + NEAR_FIRST + k * NEAR_STEP
        _mark(c, row.mark, 16, base - 4)
        words = far(row.km) if row.km is not None else ""
        room = CW - 12 - (c.text_width(words, 11, 600) if words else 0) - 8 - 26
        c.text(26, base, fit(c, row.mark.name, 11, room, 600), 11, A(TEXT), "l", 600)
        if words:
            c.text(CW - 12, base, words, 11, A(TEXT), "r", 600)


def draw(c, S, shown, y, compact=False):
    """The band at `y`, with what it shows; returns the y under it."""
    left, mw, mh = COMPACT_BOX if compact else FULL_BOX
    top = y + AIR
    c.rect(left, top, mw, mh, A(DARK, 0.55))
    if shown.picture is not None:
        c.image(shown.picture, left, top, mw, mh)
    else:
        _grid(c, shown, left, top, mw, mh)
    if shown.note:
        c.text(left + mw / 2, top + mh / 2 + 4, shown.note, 11, A(DIM), "c", 600)
    else:
        for row in shown.rows:
            mark = row.mark
            if not (mark.spot and mark.spot.km):
                continue
            where = place_in(shown.frame, mark.spot.km)
            if where is not None:
                _mark(c, mark, left + where[0] * mw, top + where[1] * mh)
        _names(c, shown, left, top, mw, mh)
    c.rect(left, top, mw, mh, None, A(CYAN, 0.35), 1)
    if compact:
        _near(c, shown, y)
    else:
        _list(c, shown, y)
    return y + (COMPACT_H if compact else MAP_H)