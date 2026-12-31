"""The atlas that the app asks: the bodies of the game and the places on them.

It comes from one JSON file, which helpers.atlas.build leaves in the app's folder for each
channel of the game. A file that is not whole, or of another version, is no atlas.
"""

import json
import logging
import math
from pathlib import Path
from typing import NamedTuple

log = logging.getLogger(__name__)

VERSION = 1  # of the file: a change in what it holds makes everybody's anew
LANDING_ZONE = "Landing zone"  # the kind of a place that is a city, kilometres wide
MADE_OF = ("size", "modified", "language")  # what tells the game that it was made of


AROUND_MADE = 3  # how what goes round each star, and what is said of each place, is made: an atlas with another one is made again
JUMP, HIDDEN = "quantumTravelData", {"hideInStarmap", "hideInWorld", "blockTravel"}  # said of a place: the quantum drive goes there, and it is not
# to be seen. Of the drug labs of Stanton, that have no jump point (the user, 2026-12-31), only the first is missing.

# How far the game has each system turned, in degrees, from where its own files put things. Pyro's,
# with the user at Fuego's only outpost on 2026-12-30: the reading fell 120 m from the middle of it, and
# one near Terminus, 25 thousand million metres farther out, gave the same angle. Nyx is as its files say
# (2026-12-27), and so is Stanton: gutiforall's reading on Wala falls at its place (2026-12-31).
TURNED = {"pyro": 274.770066252}  # a millionth of a degree is 750 m at Fuego


def turned(centre, system, back=False) -> tuple:
    """Where the game has what its files put there; `back`: the other way round."""
    x, y, z = map(float, centre)
    angle = math.radians(TURNED.get(system, 0.0)) * (-1 if back else 1)
    return (x * math.cos(angle) - y * math.sin(angle), x * math.sin(angle) + y * math.cos(angle), z) if angle else (x, y, z)


class Body(NamedTuple):
    """A planet or a moon. The radius in km and the day in hours, None when it does not
    turn, as Fuego; `picture` is where its flat map is inside Data.p4k: (header, pixels), or None;
    `build` is the game's that its places were read in, which may be an older one; `centre` is
    where it is, in metres from its star as `/showlocation` counts them (TURNED), or None."""

    id: str
    name: str
    system: str
    radius: float | None
    day: float | None
    picture: tuple | None
    build: str
    centre: tuple | None


class Place(NamedTuple):
    """A named place. `km` counts from the centre of its body on axes that turn with it, so it
    never changes. `id` is the telemetry's, when the game has one; `english` is its name in
    that language, when `name` is in another."""

    id: str
    name: str
    kind: str
    area: str
    body: str
    km: tuple
    english: str


class Around(NamedTuple):
    """What goes round a star and is no body: `kind` is "jump", "point" (of Lagrange), "station",
    "array", "base" or "cluster"; `at`, metres from the star, as `/showlocation` counts them."""

    id: str
    name: str
    kind: str
    system: str
    at: tuple
    english: str


def _entry(numbers):
    method, packed, size, offset = numbers
    return int(method), int(packed), int(size), int(offset)


class Atlas:
    def __init__(self, data: dict):
        """Raises ValueError, KeyError or TypeError when `data` is not a whole atlas."""
        if data["version"] != VERSION:
            raise ValueError("an atlas of another version")
        self._archive = tuple(data["archive"][key] for key in MADE_OF)
        self.build = str(data["archive"]["build"])
        self.bodies = {}
        for ident, name, system, radius, day, picture, build, centre in data["bodies"]:
            self.bodies[ident] = Body(ident, name, system, radius, day, tuple(map(_entry, picture)) if picture else None, build or self.build,
                                      turned(centre, system) if centre else None)
        # Where the web panel's drawings are inside Data.p4k, and what goes round each star. An atlas made before there were any
        # serves as it is, and does not fit: the keeper has it made again meanwhile.
        self._whole = all(part in data for part in ("ships", "drawings", "space")) and data.get("around") == AROUND_MADE
        self.space = [Around(str(ident), str(name), str(kind), str(system), turned((x, y, z), system), str(english)) for ident, name, kind, system, x, y, z, english in data.get("space", ())]
        self.ships = {str(name): _entry(entry) for name, entry in data.get("ships", {}).items()}
        self.drawings = {str(name): _entry(entry) for name, entry in data.get("drawings", {}).items()}
        self._marks = {str(ident): frozenset(map(str, said)) for ident, said in data.get("marks", {}).items()}
        self.places, self.highest = [], {}  # how far from the centre of each body its farthest place is, in km
        for ident, name, kind, area, body, x, y, z, english in data["places"]:
            km = float(x), float(y), float(z)
            if body not in self.bodies or not all(map(math.isfinite, km)):
                raise ValueError("a place that is nowhere")
            self.places.append(Place(ident, name, kind, area, body, km, english))
            self.highest[body] = max(self.highest.get(body, 0.0), math.hypot(*km))

    def jump(self, place) -> "bool | None":
        """Whether the quantum drive goes to that place, by what the game's files say of it; None when they say nothing."""
        said = self._marks.get(place.id)
        return None if said is None or place.kind == "Station" else JUMP in said and not said & HIDDEN

    @classmethod
    def load(cls, path) -> "Atlas | None":
        try:
            return cls(json.loads(Path(path).read_text(encoding="utf-8")))
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError) as exc:
            log.info("the atlas on disk is not used: %s", type(exc).__name__)
            return None

    def fits(self, stamp) -> bool:
        """Whether it was made of the game that has that stamp (build.stamp)."""
        return bool(stamp) and self._whole and self._archive == tuple(stamp[key] for key in MADE_OF)
