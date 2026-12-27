"""The pilot on foot: the own block out of their ship.

Design of 2026-12-27 (section 1 of the maps and on-foot design): the telemetry
already says much more than health, food and drink — the apparent temperature
outside the suit, the pressure, the gravity, the radiation, the core temperature,
the pulse, whose law applies where the pilot is, and the player's own balance —
so the empty half of the own block becomes two rows of four cells, and the
health's ceiling goes red in the ring and in the bar. The player's own name
stands where the word PILOT was.

It is drawn with panel.py's own pieces, as pvp.py is; panel.py asks for it when
the state has no ship. The balance is the player's own business: it is never
sent to the group, and `overlay.balance` leaves its cell out.
"""

from .panel import (
    A, AMBER, CW, DARK, DIM, GREEN, OWN_H, RED, TEXT, WHITE, COMPACT_BARS, blink, fit, health_ceiling, hull_color,
    own_bars, own_chips, status_line,
)
from .state import Person

# The two rows of four, in the empty half of the block: x and room of each
# column, the label's line and the figure's line.
CELL_X = (402, 490, 578, 722)
CELL_W = (82, 82, 138, 106)
LABEL_Y = (19, 53)
FIG_DY = 18      # the figure sits this far under its label
FIG_SIZE = 14    # the figure's size; a figure that does not fit goes smaller
LINE_X = 388     # the thin line parts the cells from the bars
NAME_X = 82      # the name begins where the ship's name does
NAME_W = 300     # and ends before the line
HEART_W = 12     # the small red heart before the pulse and the HEART figure
OUT_OF_REACH = 0.4  # fainter than a low health, which is red too and meets it at the ring's top


def _person(S) -> Person:
    return getattr(S, "person", None) or Person()


# --- the figures, as the eye reads them --------------------------------------

def _temp(v):
    """Whole degrees, and never "-0"."""
    if v is None:
        return "--"
    n = int(round(v))
    return f"{n} °C" if n else "0 °C"


def _dec(v, nd, unit):
    """A fixed number of decimals, and never "-0.00"."""
    if v is None:
        return "--"
    if abs(v) < 0.5 * 10 ** -nd:
        v = 0.0
    return f"{v:.{nd}f} {unit}"


def _rad(v):
    """The radiation: one decimal while it is over 0 and under 1, none otherwise."""
    if v is None:
        return "--"
    if 0 < v < 1:
        return f"{v:.1f}"
    n = int(round(v))
    return f"{n}" if n else "0"


def _int(v):
    return "--" if v is None else f"{round(v)}"


def _body_color(v):
    """Amber under 35.5 or over 38.5 °C, red under 34 or over 40; the two in
    between are the human ones and say nothing."""
    if v is None:
        return DIM
    if v < 34 or v > 40:
        return RED
    if v < 35.5 or v > 38.5:
        return AMBER
    return TEXT


def cells(S):
    """The eight figures, in the order the block reads them: (label, value,
    color). The balance leaves them with its switch off."""
    p = _person(S)
    out = [
        ("OUTSIDE", _temp(p.outside), TEXT if p.outside is not None else DIM),
        ("PRESSURE", _dec(p.pressure, 2, "atm"), TEXT if p.pressure is not None else DIM),
        ("GRAVITY", _dec(p.gravity, 2, "g"), TEXT if p.gravity is not None else DIM),
        ("RADIATION", _rad(p.radiation),
         AMBER if p.radiation is not None and p.radiation > 0 else (TEXT if p.radiation is not None else DIM)),
        ("BODY", _dec(p.heat, 1, "°C"), _body_color(p.heat)),
        ("HEART", _int(p.heart), TEXT if p.heart is not None else DIM),
        ("LAW", p.law or ("None" if p.lawless else "--"),
         AMBER if p.lawless else (TEXT if p.law else DIM)),
    ]
    if getattr(S, "show_balance", True):
        out.append(("BALANCE", f"{p.balance:,}" if p.balance is not None else "--",
                    TEXT if p.balance is not None else DIM))
    return out


def figures(S):
    """The numbers that move all the time, as the eye reads them: what Changes
    holds for a fifth of a second instead of redrawing with every frame."""
    p = _person(S)

    def r(v, nd):
        return None if v is None else round(v, nd)

    return (r(p.heart, 0), r(p.heat, 1), r(p.outside, 0),
            r(p.pressure, 2), r(p.gravity, 2), r(p.radiation, 1))


# --- drawing ------------------------------------------------------------------

def _heart(c, x, y):
    """A small red heart, before the pulse."""
    c.circle(x + 2.2, y, 2.2, A(RED))
    c.circle(x + 6.2, y, 2.2, A(RED))
    c.poly([(x, y + 0.8), (x + 8.4, y + 0.8), (x + 4.2, y + 6)], A(RED), None, 0, True)


def _ceiling_rect(c, x, y, width, height, ceiling):
    """The part of a health bar out of reach: red from the ceiling to the end."""
    if ceiling < 100:
        c.rect(x + width * ceiling / 100, y, width * (100 - ceiling) / 100, height, A(RED, OUT_OF_REACH))


def _ring(c, S, cx, cy, ceiling):
    """The health's ring on foot, with the part out of reach in red."""
    radius, stroke = 27, 6
    c.arc(cx, cy, radius, 0, 359.9, A(GREEN, 0.15), stroke)
    value = S.health / 100
    if value > 0:
        c.arc(cx, cy, radius, 0, min(359.9, 360 * value), A(hull_color(value)), stroke)
    if ceiling < 100:
        c.arc(cx, cy, radius, 360 * ceiling / 100, 360 * (100 - ceiling) / 100, A(RED, OUT_OF_REACH), stroke)
    c.text(cx, cy + 6, f"{S.health:.0f}", 17, A(WHITE if value else RED), "c", 700)


def _figures(c, S):
    """The eight cells: each label over its figure, the figure never cut — it
    goes in a smaller size — and a word that does not fit cut with `fit`."""
    for i, (label, value, color) in enumerate(cells(S)):
        row, col = divmod(i, 4)
        x = CELL_X[col]
        c.text(x, LABEL_Y[row], label, 10, A(DIM), "l", 400)
        left = x
        if label == "HEART" and value != "--":
            _heart(c, x, LABEL_Y[row] + FIG_DY - 5)
            left = x + HEART_W
        size = FIG_SIZE
        if label == "LAW":
            value = fit(c, value, size, CELL_W[col] - (left - x), 600)  # a word is cut
        else:
            room = CELL_W[col] - (left - x)
            while value != "--" and c.text_width(value, size, 600) > room:
                size -= 2  # a figure is never cut: it goes smaller
        c.text(left, LABEL_Y[row] + FIG_DY, value, size, A(color), "l", 600)


def own(c, S):
    """The own block on foot: the ring, the name, the bars, the chips, the
    status and the cells."""
    x0 = NAME_X
    _ring(c, S, 41, 42, health_ceiling(S))
    c.line(LINE_X, 10, LINE_X, OWN_H - 10, A(DIM, 0.35), 1)
    c.text(x0, 21, fit(c, S.handle or "PILOT", 13, NAME_W, 600), 13, A(TEXT), "l", 600)
    for i, (label, value, color) in enumerate(own_bars(S)):
        x = x0 + i * 95
        c.text(x, 36, label, 10, A(DIM), "l", 600)
        c.text(x + 86, 36, f"{value * 100:.0f}", 11, A(TEXT), "r", 600)
        c.rect(x, 40, 86, 3, A(color, 0.18))
        if value > 0.005:
            c.rect(x, 40, 86 * min(1, value), 3, A(color))
        if label == "HEALTH":
            _ceiling_rect(c, x, 40, 86, 3, health_ceiling(S))
    x = x0
    for name, color in own_chips(S):
        width = c.text_width(name, 10, 700) + 10
        c.rect(x, 49, width, 13, A(color, 0.92), None, 0, 2)
        c.text(x + width / 2, 59, name, 10, A(DARK), "c", 700)
        x += width + 3
    text, color = status_line(S)
    urgent = color == RED
    c.text(x0, 77, text, 12.5,
           A(color, 1.0 if not urgent or blink(S.t, 2.2, 0.75) else 0.55), "l", 700 if urgent else 600)
    _figures(c, S)


def compact_own(c, S):
    """The compact own block on foot: the health, the name, the health's bar
    where the ship's bars are, the chips that fit and the pulse with its heart;
    under it the status and the three figures of outside."""
    x_right = CW - 12
    p = _person(S)
    number_color = hull_color(S.health / 100) if S.health > 0 else RED
    c.text(12, 21, f"{S.health:.0f}", 13, A(number_color), "l", 700)
    c.text(46, 21, fit(c, S.handle or "PILOT", 13, 146, 600), 13, A(TEXT), "l", 600)
    x, width = COMPACT_BARS
    value = S.health / 100
    c.rect(x, 12, width, 4, A(GREEN, 0.18))
    if value > 0.005:
        c.rect(x, 12, width * min(1.0, value), 4, A(hull_color(value)))
    _ceiling_rect(c, x, 12, width, 4, health_ceiling(S))
    pulse = "--" if p.heart is None else f"{round(p.heart)}"
    pulse_w = c.text_width(pulse, 13, 700)
    c.text(x_right, 21, pulse, 13, A(TEXT), "r", 700)
    _heart(c, x_right - pulse_w - HEART_W, 16)
    left = x_right - pulse_w - HEART_W - 8
    cx = 278
    for name, color in own_chips(S):
        chip_w = c.text_width(name, 10, 700) + 10
        if cx + chip_w > left:
            break  # the chips that do not fit before the pulse are left out
        c.rect(cx, 10, chip_w, 13, A(color, 0.92), None, 0, 2)
        c.text(cx + chip_w / 2, 19.5, name, 10, A(DARK), "c", 700)
        cx += chip_w + 3
    outside = "   ".join(word for word in (_temp(p.outside), _dec(p.pressure, 2, "atm"), _dec(p.gravity, 2, "g"))
                         if word != "--")
    if outside:
        room = x_right - c.text_width(outside, 11, 400) - 20
        c.text(x_right, 41, outside, 11, A(DIM), "r", 400)
    else:
        room = CW - 24
    text, color = status_line(S)
    urgent = color == RED
    weight = 700 if urgent else 600
    c.text(12, 41, fit(c, text, 12.5, room, weight), 12.5,
           A(color, 1.0 if not urgent or blink(S.t, 2.2, 0.75) else 0.55), "l", weight)
