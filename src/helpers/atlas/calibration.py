"""How each planet is turned, from all the measurements that there are.

The design is docs/superpowers/specs/2026-12-31-calibration-design.md. The game's files say how long
the day of a planet is, and not how far it had turned at some moment: that is measured with a
`/showlocation` at a place that is known (helpers.atlas.turn). Each one is kept with the place, how
far off it may be and the version of the game: the app's own, this PC's and those that others share
(helpers.services.calibration_sync). The turns are the same in every shard (the user, 2026-12-31).

They are not averaged but counted: the ones that agree with most others are believed, so a wrong one
is left alone. A reading some kilometres east or west of its place looks perfect, for only what is off to
the north or south is seen without knowing the turn: that is why one that the app made by itself
is "more or less" until another place agrees with it.
"""

import json
import logging
import math
import os
import threading
import time
from pathlib import Path
from typing import NamedTuple

from .atlas import LANDING_ZONE
from .spots import far
from .turn import Turn, day_of, measure

log = logging.getLogger(__name__)

LEAST = 0.1        # km: no reading is better than this, for nobody stands in the very middle
GOOD = 0.3         # off to the north or south, or in height, less than this: at the place
POOR = 10.0        # the error of the others, of the ones in a city, and of all that is "more or less"
A_DAY = 0.02       # what may add up between two moments, for each day; and
AT_MOST = 1.0      # ... at most
FLYING_KM = 1.0    # higher than this over a place one has not landed there, though the game may name it already
WEEK_S = 7 * 86400.0
ROWS = 1000
EACH = 200         # of the others, for one body: each is compared with all
WORD = 100         # letters of a place, a body or a version


class Measure(NamedTuple):
    """`degrees` at `at` (unix seconds) of a body, by a reading at `place` (the telemetry's id, or its name
    when it has none), at most `error` km off; `hand`: the player said that they were there; `build`:
    the game's version. `mine`: made on this PC; `game`: by the game's clock and not this PC's."""

    body: str
    place: str
    degrees: float
    at: float
    error: float
    hand: bool
    build: str
    mine: bool = False
    game: bool = True

    @property
    def key(self) -> str:
        """One for each place, and another for what was said by hand there: neither takes the place of the other."""
        return f"{self.body}:{self.place}{':hand' if self.hand else ''}"


# The ones that come with the app.
BUILT_IN = (
    Measure("Stanton3b", "built in", 107.394426, 1798718434.179, 0.1, True, "5.0.205.51942"),  # Wala, landed at ArcCorp Mining Area 056: Paradise Cove, 198 km from there, was within 100 m
    Measure("Nyx1", "built in", 122.70731, 1798385313.959, 0.1, True, "5.0.205.51942"),  # on a ship on a landing pad: within 50 m
    Measure("Pyro6", "built in", 19.588, 1798659558.493, 0.3, True, "5.0.205.51942"),  # Terminus, from two readings at Ruin Station
    Measure("Pyro4", "built in", 224.174164, 1798668216.7715647, 0.1, True, "5.0.205.51942"),  # Pyro IV, landed at Goner's Deal
    Measure("Pyro5e", "built in", 274.770066252, 1798654409.486, 0.1, True, "5.0.205.51942"),  # Fuego, that does not turn: as much as its system (atlas.TURNED)
)
KNOWN = {one.body: Turn(one.degrees, one.at) for one in BUILT_IN}


def error_of(body, point, km, wide) -> float:
    """How far off, in km, may be a measurement of a reading made at a place whose km are known; `wide`,
    that it is a city. ValueError says why it is none (turn.measure)."""
    measure(body, point, 0.0, km)
    here = tuple((there - centre) / 1000 for there, centre in zip(point, body.centre))
    tall, high = math.hypot(*here), math.hypot(*km)
    off = max(abs(body.radius * (math.asin(here[2] / tall) - math.asin(km[2] / high))), abs(tall - high))
    if off > POOR:
        raise ValueError(f"Not there: you typed /showlocation {far(off)} higher" if tall > high else f"Not there: you typed /showlocation {far(off)} lower")
    return max(LEAST, 2 * off) if off < GOOD and not wide else POOR


def agree(body, a, b) -> bool:
    """Whether two measurements of a body may be of the same turn."""
    rate = 360 / (day_of(body) * 3600) if body.day else 0.0
    apart = abs((a.degrees - b.degrees - rate * (a.at - b.at) + 180) % 360 - 180) * math.radians(1.0) * body.radius
    return apart <= a.error + b.error + min(AT_MOST, A_DAY * abs(a.at - b.at) / 86400)


def _loose(one) -> Measure:
    """The same, as far off as it may be when nothing else says that the app was right about where it was made."""
    return one if one.hand else one._replace(error=POOR)


def _better(body, new, old, others) -> "bool | None":
    """Whether a measurement goes in the place of another of the same place, made in the same way; None:
    they are not of the same turn. One that agrees with other places is worth more than one that does
    not, whatever its error, for nobody sees in it how far east or west of its place it was made."""
    if not agree(body, old, _loose(new)):
        return None

    def worth(one):
        return any(other.place != one.place and other.error < POOR and one.error < POOR and agree(body, one, other) for other in others), -one.error
    return worth(new) > worth(old) or (worth(new) == worth(old) and (new.build != old.build or new.at - old.at > WEEK_S))


def believed(body, measures, build) -> "tuple[Turn | None, bool]":
    """The turn of a body, None when nobody has measured it; and whether the last one of this PC's own
    does not fit with the others: then the turn is its own. `build` is the game's version of now."""
    if not measures:
        return None, False
    pool = [one for one in measures if one.error < POOR] or measures
    best, score = (), None
    for one in pool:
        group = [other for other in pool if agree(body, one, other)]
        now = {other.place for other in group if other.build == build}
        said = len(now) >= 2, len({other.place for other in group}), any(other.hand for other in group), bool(now), -one.error, one.at
        if score is None or said > score:
            best, score = group, said
    chosen = min(best, key=lambda one: (one.error, -one.at))
    own = max((one for one in measures if one.mine and one.build == build), key=lambda one: one.at, default=None)
    if own is not None and not agree(body, _loose(own), chosen):
        return Turn(own.degrees, own.at, True), True
    alone = len({one.place for one in best}) < 2 and not any(one.hand for one in best)
    return Turn(chosen.degrees, chosen.at, chosen.error >= POOR or alone), False


def _whole(row, now, mine=False) -> "Measure | None":
    """A row of the table, or of the file, or None when it is not a right one."""
    try:
        body, place, build, hand = row["body"], row["place"], row["build"], row["hand"]
        figures = degrees, at, error = row["degrees"], row["at"], row["error"]
        if any(isinstance(one, bool) or not isinstance(one, (int, float)) for one in figures) or not all(map(math.isfinite, figures)):
            return None
        if not all(isinstance(one, str) and len(one) <= WORD for one in (body, place, build)) or not body or not isinstance(hand, bool):
            return None
        if not 1.7e9 < at <= now + 86400 or error <= 0:
            return None
        return Measure(body, place, float(degrees) % 360, float(at), min(POOR, max(LEAST, float(error))), hand, build, mine, row.get("game", True) is True)
    except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
        return None


def _json(file):
    """What a file has, {} when there is none or it cannot be read."""
    try:
        data = json.loads(file.read_text(encoding="utf-8")) if file is not None else {}
        if isinstance(data, dict):
            return data
        raise ValueError
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as exc:
        log.warning("%s could not be read: %s", file.name, type(exc).__name__)
    return {}


class Calibration:
    """`file` keeps what is learnt here and what others shared; `old` is the one of v0.2.10 and before,
    which is only read. Several threads ask and tell."""

    def __init__(self, file=None, old=None, built_in=BUILT_IN):
        self._built_in = built_in
        self._file = Path(file) if file is not None else None
        self._lock = threading.RLock()
        self._atlas = None
        self._found = {}  # {body: what is believed}, until something is new
        self._before, self._mine, self._theirs = [], {}, []
        for body, said in _json(Path(old) if old is not None else None).items():
            if isinstance(said, list) and 2 <= len(said) <= 3:
                one = _whole({"body": body, "place": "", "degrees": said[0], "at": said[1], "error": POOR if any(said[2:]) else 0.5, "hand": False, "build": "", "game": False}, math.inf, mine=True)
                self._before += [one] if one is not None else []
        data = _json(self._file)
        for name in ("mine", "others"):
            rows = [_whole(row, math.inf, mine=name == "mine") for row in data.get(name, ()) if isinstance(row, dict)] if isinstance(data.get(name), list) else []
            if name == "mine":
                self._mine = {one.key: one for one in rows if one is not None}
            else:
                self._theirs = [one for one in rows if one is not None]

    def atlas(self, atlas):
        """The bodies, and the version of the game that is there now."""
        if atlas is not self._atlas:
            with self._lock:
                self._atlas, self._found = atlas, {}

    def _believed(self, body):
        found = self._found.get(body)
        if found is None:
            with self._lock:
                theirs = [one for one in self._theirs if one.body == body][:EACH]
                there = [one for one in (*self._built_in, *self._before, *self._mine.values()) if one.body == body] + theirs
                known = self._atlas.bodies.get(body) if self._atlas is not None else None
                if known is not None and known.radius:
                    found = believed(known, there, self._atlas.build)
                else:  # nobody knows its day yet: the one of here, for the time being
                    one = min(there, key=lambda one: one.error, default=None)
                    found = Turn(one.degrees, one.at, one.error >= POOR or not one.hand) if one is not None else None, False
                self._found[body] = found
        return found

    def of(self, body) -> "Turn | None":
        return self._believed(body)[0]

    def doubtful(self, body) -> bool:
        """Whether what was measured here does not fit with what is known."""
        return self._believed(body)[1]

    def ours(self, body) -> bool:
        """Whether the player can make it better by saying where they are."""
        turn = self.of(body)
        return turn is not None and (turn.rough or any(one.body == body and one.at == turn.at for one in (*self._before, *self._mine.values())))

    def _body(self, ident):
        body = self._atlas.bodies.get(ident) if self._atlas is not None else None
        return body if body is not None and body.radius else None

    def learn(self, one):
        """A measurement of this PC's. A worse one of the same place does not take the place of the one there
        is, unless it does not agree with it: then the planet is not as it was."""
        with self._lock:
            before, body = self._mine.get(one.key), self._body(one.body)
            others = [other for other in (*self._built_in, *self._mine.values(), *self._theirs) if other.body == one.body]
            if before is not None and body is not None and _better(body, one, before, others) is False:
                return
            self._mine[one.key], self._found = one._replace(mine=True), {}
            self._save()

    def hear(self, atlas, body, km, at, point, hand, game) -> str:
        """A reading made at a place of the atlas, which is at those km: `hand`, the player says so. What there is to
        tell of it, "" for nothing; ValueError says why that cannot be."""
        self.atlas(atlas)
        if not hand and abs(math.dist(point, body.centre) / 1000 - math.hypot(*km)) > FLYING_KM:
            raise ValueError("in the air")
        place = next((place for place in atlas.places if place.body == body.id and place.km == km), None)
        error = error_of(body, point, km, place is not None and place.kind == LANDING_ZONE)
        before = self.of(body.id)
        self.learn(Measure(body.id, (place.id or place.name) if place is not None else "", measure(body, point, at, km).degrees, at, error, hand, atlas.build, True, game))
        now = self.of(body.id)
        if self.doubtful(body.id):
            return f"How {body.name} turns does not fit any more: make another Locate me at a small place"
        if before is None or (before.rough and not now.rough):
            return f"Now it is known{', more or less,' if now.rough else ''} how {body.name} turns{f', from {place.name}' if place is not None else ''}"
        return ""

    def others(self, rows, now=None):
        """The rows of the server's table, as they come."""
        now = time.time() if now is None else now
        whole = [one for one in (_whole(row, now) for row in (rows if isinstance(rows, list) else ())[:ROWS]) if one is not None]
        with self._lock:
            if whole != self._theirs:
                self._theirs, self._found = whole, {}
                self._save()

    def to_send(self, rows, now=None) -> list:
        """The ones of this PC that make the table better, which has those rows."""
        now = time.time() if now is None else now
        there = {row.get("key"): _whole(row, now) for row in rows if isinstance(row, dict)}
        with self._lock:
            build, mine = self._atlas.build if self._atlas is not None else "", list(self._mine.values())

        def better(one, row):
            body = self._body(one.body)
            if row is None or body is None:
                return True
            said = _better(body, one, row, [other for other in (*self._built_in, *there.values(), *mine) if other is not None and other.body == one.body])
            if said is None:  # the planet is not as it was, or this one is a mistake: another place has to say so too
                return any(other.place != one.place and other.build == build and agree(body, one, other) for other in mine + [row for row in there.values() if row is not None] if other.body == one.body and other.error < POOR)
            return said
        return [one for one in mine if build and one.build == build and one.game and one.place and one.error < POOR and better(one, there.get(one.key))]

    def _save(self):
        if self._file is None:
            return
        try:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            new = self._file.with_name(f"{self._file.name}.new")
            new.write_text(json.dumps({"mine": [one._asdict() for one in self._mine.values()], "others": [one._asdict() for one in self._theirs]}), encoding="utf-8")
            os.replace(new, self._file)
        except OSError as exc:
            log.warning("the calibration could not be saved: %s", exc.strerror)
