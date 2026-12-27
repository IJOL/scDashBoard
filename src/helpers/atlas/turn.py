"""Where a `/showlocation` is on its planet.

Typed in the game's chat, it leaves on the clipboard

    Coordinates: x:6448258183.142506 y:-3813503950.390166 z:5890.061702

in metres from the star of the system. The ground turns under it (at 700 m a second on the
equator of Nyx I), and the places of the atlas turn with the ground: so the turn has to come
off, and that takes how far the planet had turned at some known moment. The game's files say
how long its day is and not that. Each planet's has to be measured once, with a reading at a
place that is known; from then on it holds, for the planets go on turning by the clock, with
the game closed too.

Tried with the user on 2026-12-27 (the maps' design, section 6): two readings without moving,
55 seconds apart, fell on the same spot to less than a metre; and one 154 km away, made
without saying where, on the landing pad where it was.
"""

import json
import logging
import math
import os
import re
import struct
from pathlib import Path
from typing import NamedTuple

log = logging.getLogger(__name__)

POINT = re.compile(r"\s*Coordinates:\s*x:\s*(-?\d+(?:\.\d+)?)\s+y:\s*(-?\d+(?:\.\d+)?)\s+z:\s*(-?\d+(?:\.\d+)?)\s*", re.IGNORECASE)
LONGEST = 200          # letters: no reading is longer, and the clipboard may hold a book
NEAR = 1.5             # radii from the centre of a planet: from here on one is in space


class Turn(NamedTuple):
    """How far a body had turned, in degrees, at a moment of this PC's clock (unix seconds)."""

    degrees: float
    at: float


# The ones that have been measured, by the atlas's name of each body.
KNOWN = {
    "Nyx1": Turn(122.70731, 1798385313.959),  # on a ship on a landing pad: within 50 m
}


def read_point(text) -> "tuple | None":
    """(x, y, z) in metres of a `/showlocation`, or None for any other text."""
    found = POINT.fullmatch(text) if isinstance(text, str) and len(text) <= LONGEST else None
    return tuple(map(float, found.groups())) if found else None


def _hours(body) -> float:
    """The length of the day as the game has it: a number of 32 bits, of which its file
    writes the first digits."""
    return struct.unpack("<f", struct.pack("<f", body.day))[0]


def _from_centre(body, point) -> tuple:
    return tuple((there - centre) / 1000 for there, centre in zip(point, body.centre))


def body_at(atlas, point):
    """The planet or moon that a reading is on, or near the ground of; None in space, and
    where the atlas does not know a centre or a radius."""
    near = [(math.hypot(*_from_centre(body, point)) / body.radius, body) for body in atlas.bodies.values() if body.centre and body.radius]
    far, body = min(near, key=lambda one: one[0], default=(math.inf, None))
    return body if far <= NEAR else None


def on_body(body, turn, point, at) -> "tuple | None":
    """The km of a reading on the axes that turn with the body, as the atlas has its places;
    None when nobody knows how the body turns."""
    if turn is None or not body.day:
        return None
    angle = math.radians(turn.degrees + 360 * (at - turn.at) / (_hours(body) * 3600))
    x, y, z = _from_centre(body, point)
    return x * math.cos(angle) + y * math.sin(angle), y * math.cos(angle) - x * math.sin(angle), z


def measure(body, point, at, km) -> "Turn | None":
    """The turn of a body, from a reading made at a place whose km are known. None near its
    poles, where a step is many degrees, and when it does not turn."""
    x, y, _z = _from_centre(body, point)
    if not body.day or min(math.hypot(x, y), math.hypot(*km[:2])) < 0.05 * body.radius:
        return None
    return Turn(math.degrees(math.atan2(y, x) - math.atan2(km[1], km[0])) % 360, at)


class Turns:
    """The turns that are known: the ones that the app brings, and the ones learnt on this PC,
    which are kept in a file and go before them."""

    def __init__(self, file=None):
        self._file = Path(file) if file is not None else None
        self._learnt = {}
        try:
            saved = json.loads(self._file.read_text(encoding="utf-8")) if self._file is not None else {}
            self._learnt = {str(body): Turn(float(degrees), float(at)) for body, (degrees, at) in saved.items() if math.isfinite(degrees) and math.isfinite(at)}
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            log.warning("the turns of the planets that were learnt here could not be read: %s", type(exc).__name__)

    def of(self, body) -> "Turn | None":
        return self._learnt.get(body) or KNOWN.get(body)

    def learn(self, body, turn):
        """For good: a planet goes on turning by the clock."""
        self._learnt[body] = turn
        if self._file is None:
            return
        try:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            new = self._file.with_name(f"{self._file.name}.new")
            new.write_text(json.dumps(self._learnt), encoding="utf-8")
            os.replace(new, self._file)
        except OSError as exc:
            log.warning("the turn of a planet could not be saved: %s", exc.strerror)
