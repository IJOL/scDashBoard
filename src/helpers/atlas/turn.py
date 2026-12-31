"""Where a `/showlocation` is on its planet.

Typed in the game's chat, it leaves on the clipboard

    Coordinates: x:6448258183.142506 y:-3813503950.390166 z:5890.061702

in metres from the star of the system. The ground turns under it (at 700 m a second on the
equator of Nyx I), and the places of the atlas turn with the ground: so the turn has to come
off, and that takes how far the planet had turned at some known moment. The game's files say
how long its day is and not that. Each planet's has to be measured once, with a reading at a
place that is known (helpers.atlas.calibration); from then on it holds, for the planets go on turning by the clock, with
the game closed too. It is as good as that place is small: a reading made five kilometres from
the middle of a landing zone puts the later ones up to eight away.

Tried with the user on 2026-12-27 (the maps' design, section 6): two readings without moving,
55 seconds apart, fell on the same spot to less than a metre; and one 154 km away, made
without saying where, on the landing pad where it was.
"""

import math
import re
import struct
from typing import NamedTuple

from .spots import far

POINT = re.compile(r"\s*Coordinates:\s*x:\s*(-?\d+(?:\.\d+)?)\s+y:\s*(-?\d+(?:\.\d+)?)\s+z:\s*(-?\d+(?:\.\d+)?)\s*", re.IGNORECASE)
LONGEST = 200          # letters: no reading is longer, and the clipboard may hold a book
NEAR = 1.5             # radii from the centre of a planet: from here on one is in space
ORBIT_KM = 20.0        # ... or so far over its highest place: the stations in orbit go round with the ground
NOT_THERE = 10.0       # km to the north or the south of a place, as wide as they are: from here on one is not at it


class Turn(NamedTuple):
    """How far a body had turned, in degrees, at a moment of this PC's clock (unix seconds).
    `rough`: it may be some kilometres off, for the place where it was measured is that wide."""

    degrees: float
    at: float
    rough: bool = False


def read_point(text) -> "tuple | None":
    """(x, y, z) in metres of a `/showlocation`, or None for any other text."""
    found = POINT.fullmatch(text) if isinstance(text, str) and len(text) <= LONGEST else None
    return tuple(map(float, found.groups())) if found else None


def day_of(body) -> float:
    """The length of the day as the game has it: a number of 32 bits, of which its file
    writes the first digits."""
    return struct.unpack("<f", struct.pack("<f", body.day))[0]


def _from_centre(body, point) -> tuple:
    return tuple((there - centre) / 1000 for there, centre in zip(point, body.centre))


def body_at(atlas, point):
    """The planet or moon that a reading is on, or near the ground of; None in space, and
    where the atlas does not know a centre or a radius."""
    near = [(math.hypot(*_from_centre(body, point)) / max(NEAR * body.radius, atlas.highest.get(body.id, 0.0) + ORBIT_KM), body)
            for body in atlas.bodies.values() if body.centre and body.radius]
    far, body = min(near, key=lambda one: one[0], default=(math.inf, None))
    return body if far <= 1.0 else None


def on_body(body, turn, point, at) -> "tuple | None":
    """The km of a reading on the axes that turn with the body, as the atlas has its places;
    None when nobody knows how the body turns."""
    if turn is None:
        return None
    # A body with no day stays still: two readings on Fuego, 16 seconds apart, were the same to the millimetre.
    angle = math.radians(turn.degrees + (360 * (at - turn.at) / (day_of(body) * 3600) if body.day else 0.0))
    x, y, z = _from_centre(body, point)
    return x * math.cos(angle) + y * math.sin(angle), y * math.cos(angle) - x * math.sin(angle), z


def _north(km) -> float:
    """How far north of the equator a spot is, in radians."""
    return math.asin(max(-1.0, min(1.0, km[2] / (math.hypot(*km) or 1.0))))


def measure(body, point, at, km) -> Turn:
    """The turn of a body, from a reading made at a place whose km are known. ValueError says
    why not: the reading was made elsewhere, for how
    far north one is does not turn with the ground; or near a pole, where a step is many
    degrees."""
    x, y, z = _from_centre(body, point)
    over = body.radius * (_north((x, y, z)) - _north(km))
    if abs(over) > NOT_THERE:
        raise ValueError(f"Not there: you typed /showlocation {far(abs(over))} further {'north' if over > 0 else 'south'}")
    if min(math.hypot(x, y), math.hypot(*km[:2])) < 0.05 * body.radius:
        raise ValueError(f"Too near a pole to tell how {body.name} turns")
    return Turn(math.degrees(math.atan2(y, x) - math.atan2(km[1], km[0])) % 360, at)
