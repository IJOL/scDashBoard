"""The map of the web panel's big screen (helpers.web.planet): the overlay's own, told to a page.

Which planet it is, what is marked on it and from how near it is seen are the overlay's
(helpers.overlay.map_view), out of the same state (helpers.overlay.state.Tracker), whether the overlay
is on or not. Here they are only put as the page wants them; the picture of the planet goes apart
(helpers.atlas.drawings.planet), for it is large and never changes.
"""

import time

from ..atlas.spots import far, surface_km
from ..overlay.map_view import BACK, aside, look, place_in
from ..overlay.state import Tracker
from ..overlay.whereabouts import Known, Whereabouts
from ..services.capture import REPLAY_KEY

SPOTS = 60     # saved ones besides the one that one goes back to, the nearest: others may share very many
EVERY_S = 1.0  # nobody goes so fast that a map has to be looked at more often


class PlanetMap:
    """The bus tells it of the frames, the pilots and the `/showlocation`s; `shown` is for the page, or
    None before there is anything. `places` gives the finder of the game's places, or None; `spots` has the
    saved ones, one's own and those that others share (helpers.services.saved_spots), or None."""

    def __init__(self, places=lambda: None, meeting=None, turns=None, spots=None, clock=time.monotonic):
        self._clock, self._spots = clock, spots
        self._whereabouts = [Whereabouts(Known(turns)) for _ in range(2)] if turns is not None else None  # my own, and that of a capture that plays
        self._replay = False  # the last frame is of a capture
        self._tracker = Tracker(places=places, meeting=lambda: meeting.meet if meeting is not None else None,
                                exact=(lambda S: self._whereabouts[self._replay].place(S)) if self._whereabouts is not None else None)
        self._looked, self._planet = None, ""
        self._places, self._here = places, None
        self.shown = None

    @property
    def here(self):
        """Where the player is (helpers.atlas.spots.Spot), or None."""
        return self._here

    def pilots(self, rows):
        self._tracker.set_participants(rows if isinstance(rows, list) else [])

    def point(self, reading):
        if self._whereabouts is not None:
            self._whereabouts[bool(reading.get(REPLAY_KEY))].heard(reading)

    def heard(self, frame):
        """Each frame, for a jump's end is one of them; and the map once every EVERY_S."""
        now = self._clock()
        self._replay = bool(frame.get(REPLAY_KEY))
        state = self._tracker.update(frame, now)
        self._here = state.here
        if self._looked is None or now - self._looked >= EVERY_S:
            self._looked = now
            if self._spots is not None and state.places is not None and not self._replay:
                back = self._spots.chosen
                state.saved, state.back = self._spots.marks(state.places.atlas), back.ident if back is not None else None
            seen = look(state, self._planet)
            self._planet, self.shown = seen.body, told(seen)

    def far(self, spot) -> str:
        """How far from oneself that is, over the ground of the planet where both are; "" when it cannot be known."""
        finder = self._places()
        km = surface_km(finder.atlas, self._here, spot) if finder is not None else None
        return "" if km is None else far(km)


def told(seen) -> dict:
    """What the map shows (map_view.MapShown), for the page: `frame` is the longitude and the latitude in the
    middle and how many times nearer than the whole planet; `at` where a mark is in it, from 0 to 1."""
    rows, others = [], 0
    for mark, km in seen.rows:
        others += aside(mark)
        if aside(mark) and others > SPOTS:
            continue
        at = place_in(seen.frame, mark.spot.km) if mark.spot.km else None
        rows.append({"kind": mark.kind, "name": mark.name, "note": mark.note, "at": None if at is None else [round(one, 4) for one in at], "far": "" if km is None else far(km), **({"back": mark.note == BACK} if mark.kind == "saved" else {})})
    return {"body": seen.body, "title": seen.title, "frame": [round(one, 3) for one in seen.frame], "rows": rows, "elsewhere": len(seen.elsewhere), "note": seen.note}
