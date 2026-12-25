"""The overlay's PVP mode: how the group's ships and people are holding up.

Design decision of 2026-12-25 (user): "un modo al overlay con valores pve o pvp...
pvp quita lo de las misiones y añade más información sobre el estado de las naves o
los personajes del grupo". Everything about missions goes; in its place each pilot's
row says which side of the shield is failing, the hull, SCM or NAV, speed, boost,
countermeasures and the ship's alarms, or, for a person, health, air and what they do.
One line for each pilot (the user's choice), under a thin line of column names: a
bare "6/2" says little.

It is drawn with panel.py's own pieces, and panel.py asks for it when the state's
`view` is "pvp". What a row adds arrives in the participant's `combat`, already
checked (helpers.realtime.payload), or None from an older version: then the row has
the shields, the hull and the status, which every version sends.
"""

from .panel import (
    A, AMBER, CCOL_HANDLE, COL_HANDLE, COL_LOCATION, COL_SHARD_W, COL_SHIP, COL_TAGS, CW, CYAN, DARK, DIM, FACE_ANGLE, GREEN,
    PHASE_STATUSES, RED, SHORT_SHIPS, TEXT, W, _row_end, _row_start, fit, hull_color, level_color,
)

HEAD_H = 14    # the column names
MODE_W = 29    # the SCM / NAV / QT chip
BOOST_W = 34
LOW_BOOST = 0.35
FEW_DECOYS = 8  # as in one's own block
ALARMS_MAX = 2
RING, RING_W = 7.5, 3  # the compass: its radius and stroke
FULL_SPAN = 72         # degrees of a side that is whole
GONE = 0.02            # a side with so little left is gone
# The statuses that say nothing worse than LOCK (2026-12-25, the user): while one
# of these holds and somebody has the pilot targeted, the row says LOCK in red
# where the status goes. Any other status says more than that and stays.
LOCK_STATUSES = ("FLYING", "LANDED", "QUANTUM")


class Columns:
    """Where things go in one layout: x, or (x, width)."""

    def __init__(self, names, compass, number, status, mode, right, cm, alarms, speed=None, boost=None):
        self.names, self.compass, self.number, self.status = names, compass, number, status
        self.mode, self.right, self.cm, self.alarms, self.speed, self.boost = mode, right, cm, alarms, speed, boost


FULL = Columns(
    names=((COL_HANDLE[0], "PILOT", "l"), (COL_SHIP[0], "SHIP", "l"), (200, "SHIELDS \u00b7 HULL", "l"), (268, "STATUS", "l"),
           (336, "MODE", "l"), (412, "M/S", "r"), (420, "BOOST", "l"), (464, "CM", "l"), (508, "ALARMS", "l"),
           (COL_LOCATION[0], "WHERE", "l")),
    compass=211, number=224, status=(268, 64), mode=336, right=578, cm=464, alarms=508, speed=412, boost=420)
COMPACT = Columns(
    names=((CCOL_HANDLE[0], "PILOT", "l"), (122, "SH \u00b7 HULL", "l"), (172, "STATUS", "l"), (250, "MODE", "l"), (287, "CM", "l"),
           (330, "ALARMS", "l")),
    compass=131, number=143, status=(172, 72), mode=250, right=CW - 12, cm=287, alarms=330)


def head(c, y, width):
    """The names of the columns, under a line."""
    c.line(10, y, width - 10, y, A(CYAN, 0.22), 1)
    for x, name, align in (COMPACT if width == CW else FULL).names:
        c.text(x, y + 10, name, 8.5, A(DIM, 0.8), align, 700)


def row(c, S, p, y):
    """One pilot in the full layout."""
    _pilot(c, S, p, y, W, COL_HANDLE, FULL)
    x, width = COL_SHIP
    c.text(x, y + 14.5, fit(c, SHORT_SHIPS.get(p["ship"], p["ship"]), 11, width, 600), 11, A(DIM), "l", 600)
    _row_end(c, S, p, y, W, COL_LOCATION, COL_TAGS, COL_SHARD_W)


def compact_row(c, S, p, y):
    """One pilot in the compact layout: no room for the ship, the speed, the
    boost nor where they are."""
    _pilot(c, S, p, y, CW, CCOL_HANDLE, COMPACT)


def signature(p, compact=False) -> tuple:
    """What a row of this mode draws and one of PVE does not, as the eye sees it."""
    if p["status"] in PHASE_STATUSES:
        return ()
    fight, seen = p.get("combat"), _condition(p)[1:]
    if not fight:
        return seen
    if "mode" not in fight:  # a person's
        return *seen, fight["eva"], fight["air"], fight["crew"], shows_lock(p)
    moving = () if compact else (fight["speed"], round(fight["boost"] * BOOST_W), fight["boost"] < LOW_BOOST)
    return *seen, fight["mode"], *moving, tuple(fight["cm"]), tuple(fight["alarms"][:ALARMS_MAX]), fight["hit"], shows_lock(p)


def shows_lock(p) -> bool:
    """Whether this row says LOCK where its status goes: the pilot has the ship
    targeted (combat's lock, True and only True) and the status says nothing
    worse — FLYING, LANDED or QUANTUM. Any other status says more than that and
    stays. One rule for both layouts; the signature asks it too, so a lock a
    status hides draws nothing again."""
    fight = p.get("combat") or {}
    return fight.get("lock") is True and p.get("status") in LOCK_STATUSES


def _condition(p):
    """How a ship's hull or a person is: (0..1, the number, its colour)."""
    value = p["hull"] if p["ship"] else p["health"] / 100
    return value, f"{value * 100:.0f}", TEXT if value > 0.9 else hull_color(value)


def _pilot(c, S, p, y, width, handle, columns):
    """The part both layouts share: dot, handle, compass, number, status, and
    in the mission's place how the ship or the person is."""
    base = y + 14.5
    color, alert, down = _row_start(c, S, p, y, width, handle)
    x, room = columns.status
    locked = shows_lock(p)  # the same size, weight and place as the status, in red
    c.text(x, base, fit(c, "LOCK" if locked else p["status"], 10.5, room, 700), 10.5,
           A(RED if locked else color), "l", 700)
    if p["status"] in PHASE_STATUSES:
        return  # at the main menu or loading: nothing to show
    _compass(c, p, columns.compass, y + 10.5, columns.number, base, alert or down)
    fight = p.get("combat")
    if fight:
        (_ship if "mode" in fight else _person)(c, fight, y, columns)


def _compass(c, p, cx, cy, number_x, base, trouble):
    """One's own compass, small: an arc for each side of the shield, front up,
    or a ring of health on foot; and the hull or the health as a number. In
    `trouble` (under fire, disabled) a side that is gone is what one sees first."""
    value, number, color = _condition(p)
    if p["ship"]:
        hit, faces = (p.get("combat") or {}).get("hit"), p["faces"]
        if len(faces) == 1:
            _side(c, cx, cy, 0, 359.9, faces[0], hit == 0, trouble)
        elif not faces:
            c.arc(cx, cy, RING, 0, 359.9, A(DIM, 0.4), RING_W)  # a ship without shields
        for side, level in enumerate(faces[:4] if len(faces) > 1 else ()):
            _side(c, cx, cy, FACE_ANGLE[side], FULL_SPAN, level, hit == side, trouble)
    else:
        c.arc(cx, cy, RING, 0, 359.9, A(GREEN, 0.18), RING_W)
        if value > 0:
            c.arc(cx, cy, RING, 0, min(359.9, 360 * value), A(hull_color(value)), RING_W)
    c.text(number_x, base, number, 12, A(color), "l", 700)


def _side(c, cx, cy, angle, span, level, hit, trouble):
    """One side of the shield: what it can be, and over it what is left; all
    red while it is being hit. Gone in `trouble`, it is red and in pieces, as in
    one's own compass: it can not be taken for a whole side being hit."""
    if trouble and level <= GONE:
        pieces = 3 if span == FULL_SPAN else 9
        step = span / pieces
        for number in range(pieces):
            c.arc(cx, cy, RING, angle - span / 2 + (number + 0.22) * step, step * 0.56, A(RED), RING_W)
        return
    c.arc(cx, cy, RING, angle - span / 2, span, A(RED, 0.5) if hit else A(CYAN, 0.18), RING_W)
    if level > GONE:
        c.arc(cx, cy, RING, angle - span * level / 2, span * level, A(RED if hit else level_color(level)), RING_W)


def _ship(c, fight, y, columns):
    """Mode, speed, boost, countermeasures and the ship's alarms."""
    base, mode = y + 14.5, fight["mode"]
    if mode:
        color = AMBER if mode == "NAV" else CYAN  # in NAV the shields are down
        c.rect(columns.mode, y + 4, MODE_W, 13, A(color, 0.16), A(color, 0.75), 1, 2)
        c.text(columns.mode + MODE_W / 2, y + 14, mode, 10, A(color), "c", 700)
    if columns.speed is not None:
        c.text(columns.speed, base, "--" if mode == "QT" else f"{fight['speed']:,}", 11, A(TEXT), "r", 600)
    if columns.boost is not None:
        c.rect(columns.boost, y + 9, BOOST_W, 4, A(CYAN, 0.18))
        if fight["boost"] > 0.01:
            c.rect(columns.boost, y + 9, BOOST_W * fight["boost"], 4, A(AMBER if fight["boost"] < LOW_BOOST else CYAN))
    decoys, noises = fight["cm"]
    c.text(columns.cm, base, f"{decoys}/{noises}", 11, A(DIM if decoys > FEW_DECOYS else AMBER), "l", 600)
    x = columns.alarms
    for name, level in fight["alarms"][:ALARMS_MAX]:
        x = _chip(c, x, y, name.upper(), RED if level == "major" else AMBER, 29 if len(name) < 4 else 33)


def _person(c, fight, y, columns):
    """No air, outside, and what they do in the seat they have taken."""
    x = columns.mode
    if not fight["air"]:
        x = _chip(c, x, y, "NO AIR", AMBER, c.text_width("NO AIR", 10, 700) + 8) + 4
    words = " \u00b7 ".join(word for word in ("EVA" if fight["eva"] else "", fight["crew"]) if word)
    if words:
        c.text(x, y + 14.5, fit(c, words, 11, columns.right - x, 600), 11, A(TEXT), "l", 600)


def _chip(c, x, y, text, color, width):
    """A filled chip, as the alarms of one's own block; returns where the next goes."""
    c.rect(x, y + 4, width, 13, A(color, 0.92), None, 0, 2)
    c.text(x + width / 2, y + 14, text, 10, A(DARK), "c", 700)
    return x + width + 3
