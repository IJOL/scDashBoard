"""Where the player is, exactly, after a `/showlocation` (helpers.atlas.turn).

It lasts until a jump begins or the telemetry gives another place or planet: on the ground of
a planet the telemetry says only which one, so nobody else can tell that the player has moved.
It is the player's own business: it goes on the state that their overlay draws, and never on
the one that is sent to the group.
"""

import math
import time
from collections import Counter
from typing import NamedTuple

from ..atlas.atlas import LANDING_ZONE
from ..atlas.calibration import Measure, error_of
from ..atlas.spots import ANYWHERE, Spot, far, surface_km
from ..atlas.turn import body_at, measure, on_body

AT_KM = 0.3         # nearer than this to a place, one is there
STATION_KM = 5.0    # ... and to a station: Gaslight's hangars are 1.7 km from its middle
FROM_KM = 100.0     # and nearer than this, one is so far from it
ROUGH_KM = 10.0     # how far off a spot may be when the turn of its planet is a rough one
FLYING_KM = 1.0     # higher than this over a place one has not landed there
SAID_S = 8.0        # how long what a reading taught is told
GROUND_KM = 20.0    # higher than this over the ground is in orbit: not where what is under it is, and who knows whether it turns with it


class Here(NamedTuple):
    """An exact spot, when it was read (unix seconds), and whether it is one: False when the
    planet is known and how it turns is not. `ours`: how it turns was learnt on this PC."""

    spot: Spot
    at: float
    known: bool
    ours: bool = False


def name_of(atlas, body, km, rough=False) -> str:
    """How a spot is called, by the nearest place that the atlas has. From afar only the ones
    with a name of their own say anything: there are two hundred campsites on a planet. And a
    `rough` one, which may be some kilometres off, is at no place: near it, or about so far."""
    here, high, times = Spot(body, "", km), math.hypot(*km), Counter(place.name for place in atlas.places if place.body == body)
    near = sorted((surface_km(atlas, here, place), place.name, STATION_KM if place.kind == "Station" else AT_KM) for place in atlas.places if place.body == body and any(place.km) and abs(math.hypot(*place.km) - high) < GROUND_KM)
    if near and near[0][0] <= near[0][2] and not rough:
        return near[0][1]
    gap, name = next(((gap, name) for gap, name, _at in near if times[name] < ANYWHERE), (math.inf, ""))
    if rough and gap <= ROUGH_KM:
        return f"near {name}"
    if gap <= FROM_KM:
        return f"{'about ' * rough}{far(gap)} from {name}"
    longitude, latitude = math.degrees(math.atan2(km[1], km[0])) % 360, math.degrees(math.asin(max(-1.0, min(1.0, km[2] / math.hypot(*km)))))
    return f"{abs(latitude):.1f}\u00b0 {'N' if latitude >= 0 else 'S'}, {longitude:.1f}\u00b0 E"


class Known:
    """How the planets turn, only to be asked: for the web panel's map, for two would write one
    file, and for a capture that plays, which is of another moment and teaches nothing."""

    def __init__(self, turns):
        self.of, self.ours, self.doubtful, self.atlas = turns.of, turns.ours, turns.doubtful, turns.atlas

    def learn(self, _measure):
        """Nothing: the player was not there now."""


class Whereabouts:
    """`turns` (helpers.atlas.calibration.Calibration) knows how the planets turn, and learns it."""

    def __init__(self, turns):
        self._turns = turns
        self._heard = None
        self._game = False     # whether its time is the game's
        self._judged = None    # the last one that has taught what it had to
        self._said, self._said_at = "", 0.0
        self._reading = None   # (unix seconds, point) of the last one, while it holds
        self._told = None      # what the telemetry said then: the planet and the place
        self._places = None    # the atlas that `_here` was worked out with
        self._here = None
        self._turn = None      # and the turn

    def heard(self, reading):
        """A `/showlocation`: {"at", "point"}. The next frame says where that is. With no
        point (a jump along a capture) the one there was holds no more."""
        point = reading["point"]
        self._reading, self._told, self._here = None if point is None else (reading["at"], tuple(point)), None, None
        self._said = ""  # it was of the one before
        self._game = reading.get("game") is True
        self._heard = reading.get("heard", reading.get("at"))  # by this PC's clock, to say how long ago it was

    @property
    def said(self) -> str:
        """What the last reading taught, or that it does not fit, for a moment; else ""."""
        return self._said if time.monotonic() - self._said_at < SAID_S else ""

    def place(self, S):
        """Put on a state just made of a frame where the player is, when it is known better
        than the telemetry says: `S.here`, and `S.exact`, a Here or None."""
        S.exact = S.point = None
        if self._reading is None:
            return
        # In space what the game says of the place: a gate, a menu or waking up elsewhere end it too.
        told = (S.here.body, S.here.name) if S.here is not None else (getattr(S, "system", ""), getattr(S, "place_ids", ())[-1:], getattr(S, "phase", ""))
        if S.jump is not None or (S.places is not None and self._told is not None and self._told != (told,)):
            self._reading = self._here = None
            return
        if S.places is None:
            return
        self._told = (told,)
        if self._here is None or S.places is not self._places or self._turns.of(self._here.spot.body) != self._turn:  # it may be learnt in the web panel
            self._places, self._here = S.places, self._work_out(S)
            self._turn = self._turns.of(self._here.spot.body) if self._here is not None else None
        S.point = self._heard, self._reading[1]  # for the map of the system
        S.exact = self._here
        if self._here is not None and self._here.known:
            S.here = self._here.spot

    def _work_out(self, S) -> "Here | None":
        at, point = self._reading
        atlas = S.places.atlas
        self._turns.atlas(atlas)
        body, here, new = body_at(atlas, point), S.here, self._judged is not self._reading
        self._judged = self._reading
        named = atlas.bodies.get(here.body) if new and S.named else None  # the game says the place, and not where in it
        if named is not None and (not named.centre or abs(math.hypot(*here.km) - named.radius) >= GROUND_KM):
            named = None  # a station in orbit teaches nothing
        if named is not None and body is not named and not isinstance(self._turns, Known):
            self._say(f"The map of the {named.system.capitalize()} system does not fit the game's")
        if body is None:
            return None  # in space there is no map
        if named is body:
            try:
                self._learn(atlas, body, here.km, hand=False)
            except ValueError:
                pass  # too far from the middle of it: the map asks the player
        turn = self._turns.of(body.id)
        km = on_body(body, turn, point, at)
        if km is None:
            return Here(Spot(body.id, body.name, None), self._heard, False)
        return Here(Spot(body.id, name_of(atlas, body.id, km, turn.rough), km), self._heard, True, self._turns.ours(body.id))

    def _say(self, words):
        self._said, self._said_at = words, time.monotonic()

    def _learn(self, atlas, body, km, hand):
        """The last reading was made there: it is a measurement of how the planet turns; `hand`, the player
        says it. ValueError says why that cannot be."""
        at, point = self._reading
        place = next((place for place in atlas.places if place.body == body.id and place.km == km), None)
        if not hand and abs(math.dist(point, body.centre) / 1000 - math.hypot(*km)) > FLYING_KM:
            raise ValueError("in the air")  # the game may name a place from afar
        error = error_of(body, point, km, place is not None and place.kind == LANDING_ZONE)
        before = self._turns.of(body.id)
        self._turns.learn(Measure(body.id, (place.id or place.name) if place is not None else "", measure(body, point, at, km).degrees, at, error, hand, atlas.build, True, self._game))
        now, start = self._turns.of(body.id), f", from {place.name}" if place is not None else ""
        if now is None:
            return  # a capture that plays
        if self._turns.doubtful(body.id):
            self._say(f"How {body.name} turns does not fit any more: make another Locate me at a small place")
        elif before is None or (before.rough and not now.rough):
            self._say(f"Now it is known{', more or less,' if now.rough else ''} how {body.name} turns{start}")

    def i_am_at(self, places, km) -> str:
        """The player says that the last `/showlocation` was made there: from then on it is
        known how that planet turns. "" when it is done, else why not."""
        body = body_at(places.atlas, self._reading[1]) if self._reading is not None and places is not None else None
        if body is None:
            return "Type /showlocation in the game first"
        try:
            self._turns.atlas(places.atlas)
            self._learn(places.atlas, body, km, hand=True)
        except ValueError as why:
            return str(why)
        self._here = None
        return ""
