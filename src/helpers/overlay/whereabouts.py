"""Where the player is, to the metre, after a `/showlocation` (helpers.atlas.turn).

It lasts until a jump begins or the telemetry gives another place or planet: on the ground of
a planet the telemetry says only which one, so nobody else can tell that the player has moved.
It is the player's own business: it goes on the state that their overlay draws, and never on
the one that is sent to the group.
"""

import math
from collections import Counter
from typing import NamedTuple

from ..atlas.spots import ANYWHERE, Spot, far, surface_km
from ..atlas.turn import body_at, measure, on_body

AT_KM = 0.3         # nearer than this to a place, one is there
FROM_KM = 100.0     # and nearer than this, one is so far from it


class Here(NamedTuple):
    """An exact spot, when it was read (unix seconds), and whether it is one: False when the
    planet is known and how it turns is not."""

    spot: Spot
    at: float
    known: bool


def name_of(atlas, body, km) -> str:
    """How a spot is called, by the nearest place that the atlas has. From afar only the ones
    with a name of their own say anything: there are two hundred campsites on a planet."""
    here, times = Spot(body, "", km), Counter(place.name for place in atlas.places)
    near = sorted((surface_km(atlas, here, place), place.name) for place in atlas.places if place.body == body and any(place.km))
    if near and near[0][0] <= AT_KM:
        return near[0][1]
    gap, name = next(((gap, name) for gap, name in near if times[name] < ANYWHERE), (math.inf, ""))
    if gap <= FROM_KM:
        return f"{far(gap)} from {name}"
    longitude, latitude = math.degrees(math.atan2(km[1], km[0])) % 360, math.degrees(math.asin(max(-1.0, min(1.0, km[2] / math.hypot(*km)))))
    return f"{abs(latitude):.1f}\u00b0 {'N' if latitude >= 0 else 'S'}, {longitude:.1f}\u00b0 E"


class Whereabouts:
    """`turns` (helpers.atlas.turn.Turns) knows how the planets turn, and learns it."""

    def __init__(self, turns):
        self._turns = turns
        self._reading = None   # (unix seconds, point) of the last one, while it holds
        self._told = None      # what the telemetry said then: the planet and the place
        self._places = None    # the atlas that `_here` was worked out with
        self._here = None

    def heard(self, reading):
        """A `/showlocation`: {"at", "point"}. The next frame says where that is."""
        self._reading, self._told, self._here = (reading["at"], tuple(reading["point"])), None, None

    def place(self, S):
        """Put on a state just made of a frame where the player is, when it is known better
        than the telemetry says: `S.here`, and `S.exact`, a Here or None."""
        S.exact = None
        if self._reading is None:
            return
        told = (S.here.body, S.here.name) if S.here is not None else None
        if S.jump is not None or (S.places is not None and self._told is not None and self._told != (told,)):
            self._reading = self._here = None
            return
        if S.places is None:
            return
        self._told = (told,)
        if self._here is None or S.places is not self._places:
            self._places, self._here = S.places, self._work_out(S)
        S.exact = self._here
        if self._here is not None and self._here.known:
            S.here = self._here.spot

    def _work_out(self, S) -> "Here | None":
        at, point = self._reading
        atlas = S.places.atlas
        body = body_at(atlas, point)
        if body is None:
            return None  # in space there is no map
        here, turn = S.here, self._turns.of(body.id)
        if turn is None and S.named and here.body == body.id:
            turn = self._learn(body, here.km)  # the game itself says at which place one is
        km = on_body(body, turn, point, at)
        if km is None:
            return Here(Spot(body.id, body.name, None), at, False)
        return Here(Spot(body.id, name_of(atlas, body.id, km), km), at, True)

    def _learn(self, body, km):
        turn = measure(body, self._reading[1], self._reading[0], km)
        if turn is not None:
            self._turns.learn(body.id, turn)
        return turn

    def i_am_at(self, places, km) -> bool:
        """The player says that the last `/showlocation` was made there: from then on it is
        known how that planet turns. False when there is none to go by."""
        body = body_at(places.atlas, self._reading[1]) if self._reading is not None and places is not None else None
        if body is None or self._learn(body, km) is None:
            return False
        self._here = None
        return True
