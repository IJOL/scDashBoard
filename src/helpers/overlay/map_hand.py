"""What the player's hand does on the map while Alt+Shift holds the overlay: nearer and farther,
moving it, another planet, and a place that is picked.

What it chose stays when the overlay is let go, until something new happens: another place for
the contract, somebody else's meeting, or arriving on another planet (the maps' design,
section 5). Then the map chooses by itself again. No canvas and no mouse in it: the overlay
says where on the map things happen, from 0 to 1 across and down.
"""

import math
from typing import NamedTuple

from ..atlas.spots import Spot, surface_km
from .map_view import Frame, Mark, Row, look, place_in

STEPS = (1.0, 1.5, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0, 16.0, 24.0, 32.0)
PICK_PX = 12           # how near a click has to be to a place
MEET, CANCEL, NO_GROUP, I_AM_HERE = "MEET HERE", "CANCEL MEET", "MEET: JOIN A GROUP", "I AM HERE"
GO_BACK, STOP, FORGET = "GO BACK", "STOP", "FORGET"
SHARE, UNSHARE, HIDE = "SHARE", "UNSHARE", "HIDE"


class Button(NamedTuple):
    """A button on the map: its name, where it goes from the map's corners, and what it says.
    `works`: whether a click on it does anything."""

    name: str
    says: str
    works: bool = True


def spot_buttons(saved, back, sharing) -> tuple:
    """The buttons of a saved spot that is picked, on both maps: `back` is the number of the one that
    one goes back to, and `sharing` whether there is somebody to share with."""
    out = [Button("map_back", STOP if saved.ident == back else GO_BACK)]
    if getattr(saved, "km", None) is not None:
        return tuple(out)  # a place of the game's files, that somebody goes to from the web panel
    if getattr(saved, "by", ""):
        return *out, Button("map_forget", HIDE)
    if sharing:
        out.append(Button("map_share", SHARE if getattr(saved, "group", None) is None else UNSHARE))
    return *out, Button("map_forget", FORGET)


def ago(seconds) -> str:
    """How long ago, as it reads."""
    if seconds < 60:
        return "just now"
    return f"{int(seconds // 60)} min ago" if seconds < 3600 else f"{int(seconds // 3600)} h ago"


def _within(longitude, latitude, zoom) -> Frame:
    """That frame without leaving the map at the poles."""
    edge = 90.0 - 90.0 / zoom
    return Frame(longitude % 360.0, max(-edge, min(edge, latitude)), zoom)


class MapHand:
    def __init__(self):
        self._body = ""       # the planet that was asked for, "" for the map's own choice
        self._framed = None   # (planet, Frame) that was set by hand
        self._asked = None    # ... and the one of the last look, by hand or not
        self._picked = None   # the Mark that was clicked
        self._held = None     # the frame when a drag began
        self._told = ""       # what the map answers to the last thing that was asked of it
        self._news = None     # what was known the last time

    def let_go(self):
        """The map chooses by itself again."""
        self._body, self._framed, self._picked, self._held, self._told = "", None, None, None, ""

    def say(self, words):
        """The map says this at its foot, until another place is picked: why what was asked
        cannot be. "" and it says nothing."""
        self._told = words

    def _settle(self, S):
        goal, here = getattr(S, "goal", None), getattr(S, "here", None)
        _goal, last, body = self._news or (None, 0.0, None)
        news = (goal and (goal.body, goal.name), max([last, *(one.meet.at for one in getattr(S, "meets", ()) if not one.own)]),  # one that is taken away is no news
                here.body if here else body)  # between two planets one is still coming from the first
        if self._news is not None and news != self._news:
            self.let_go()
        self._news = news

    # -- what shows ----------------------------------------------------------------------

    def look(self, S, last):
        """map_view.look, with what the hand has chosen: a MapShown."""
        self._settle(S)
        shown = look(S, last, body=self._body)
        if not shown.body:
            return shown
        rows = [self._mine(S, row) for row in shown.rows]
        if self._picked is not None and self._picked.kind == "me":  # wherever I am now
            self._picked = next((row.mark for row in rows if row.mark.kind == "me" and row.mark.spot.km), None)
        if self._picked is not None and self._picked.spot.body == shown.body:
            spot = self._picked.spot
            head = next((row for row in rows if row.mark.kind != "pilot" and row.mark.spot == spot), None)  # my contract's place, say
            left = self._picked if self._picked.kind == "place" else self._picked._replace(kind="place", note="")  # a meeting that is no more
            head = head or Row(left, surface_km(S.places.atlas, getattr(S, "here", None), spot))
            rows = [head, *(row for row in rows if row is not head)]
            shown = shown._replace(ring=spot.km)
        if self._framed is not None and self._framed[0] == shown.body:
            shown = shown._replace(frame=self._framed[1])
        self._asked = shown.body, shown.frame
        return shown._replace(rows=tuple(rows), hint=self._hint(S, shown.body))

    @staticmethod
    def _mine(S, row):
        """My own row, with how long ago my exact spot was read."""
        exact, wall = getattr(S, "exact", None), getattr(S, "wall", None)
        if row.mark.kind != "me" or exact is None or not exact.known or wall is None:
            return row
        return row._replace(mark=row.mark._replace(note=f"you, {ago(wall - exact.at)}"))

    def _hint(self, S, body) -> str:
        exact = getattr(S, "exact", None)
        if self._told or exact is None or exact.known or exact.spot.body != body or getattr(S, "replay", False):
            return self._told
        name = exact.spot.name
        return f"How {name} turns is not known yet: with Alt+Shift, click the place where you are, best a small one, and {I_AM_HERE}"

    @property
    def picked(self) -> "Spot | None":
        return self._picked.spot if self._picked is not None else None

    def saved(self, S) -> "int | None":
        """The number of the saved spot that is picked, or None."""
        return getattr(self._saved(S), "ident", None)

    def _saved(self, S):
        spot = self.picked if self._picked is not None and self._picked.kind == "saved" else None
        return next((saved for saved, where in getattr(S, "saved", ()) if spot is not None and where.body == spot.body and where.km == spot.km), None)

    def unpick(self):
        self._picked = None

    def buttons(self, S, shown, meeting) -> tuple:
        """The buttons of the map while it is held. `meeting` (helpers.services.meeting) is
        mine, or None when there is no group part."""
        if not shown.body:
            return ()
        out = [Button("map_prev", "\u2039"), Button("map_auto", S.places.atlas.bodies[shown.body].name.upper()), Button("map_next", "\u203a"),
               Button("map_minus", "\u2212", shown.frame.zoom > STEPS[0]), Button("map_plus", "+", shown.frame.zoom < STEPS[-1])]
        if S.places.atlas.bodies[shown.body].centre:
            out.append(Button("map_space", "SYSTEM"))
        spot = self.picked if self._picked is not None and self._picked.spot.body == shown.body else None
        if spot is not None and self._picked.kind == "saved":  # the player's own: neither for the group nor to learn from
            if self._saved(S) is not None:
                out += spot_buttons(self._saved(S), getattr(S, "back", None), getattr(S, "sharing", False))
        elif spot is not None and spot.km is not None:
            played = getattr(S, "replay", False) and self._picked.kind == "me"  # where a capture has me: nothing of it goes to the group
            if meeting is not None and not played:
                mine, allowed = meeting.meet, meeting.allowed  # once: another thread may take it away
                out.append(Button("map_meet", CANCEL if mine is not None and mine.spot == spot else MEET if allowed else NO_GROUP, allowed))
            exact = getattr(S, "exact", None)
            if exact is not None and not getattr(S, "replay", False) and exact.spot.body == shown.body and (exact.ours or not exact.known) and self._picked.kind != "me":
                out.append(Button("map_here", I_AM_HERE))
        return tuple(out)

    # -- what the hand does ----------------------------------------------------------------

    def show(self, body):
        """That planet, as if it had been looked for with the arrows."""
        self.let_go()
        self._body, self._news = body, None  # what has changed meanwhile is no news

    def turn(self, atlas, shown, way):
        """The next planet or moon of the atlas, or the one before."""
        order = sorted(atlas.bodies)
        self.let_go()
        self._body = order[(order.index(shown.body) + way) % len(order)] if shown.body in order else order[0]

    def _frame(self, shown) -> Frame:
        """The frame that was asked for last. The one that is drawn may still be another, for
        its picture takes a while to make: a step or a drag from that one would undo what was
        done meanwhile."""
        body, frame = self._framed or self._asked or (shown.body, shown.frame)
        return frame if body == shown.body else shown.frame

    def nearer(self, shown, up):
        """One step nearer, or farther, keeping what is in the middle."""
        frame = self._frame(shown)
        steps = [step for step in STEPS if (step > frame.zoom + 0.01 if up else step < frame.zoom - 0.01)]
        if steps:
            self._framed = shown.body, _within(frame.longitude, frame.latitude, steps[0] if up else steps[-1])

    def hold(self, shown):
        """A drag begins."""
        self._held = shown.body, self._frame(shown)

    def drag(self, across, down):
        """The mouse has gone so far from where it held the map: what it held goes with it."""
        if self._held is None:
            return
        body, frame = self._held
        self._framed = body, _within(frame.longitude - across * 360 / frame.zoom, frame.latitude + down * 180 / frame.zoom, frame.zoom)

    def drop(self):
        self._held = None

    def pick(self, S, shown, x, y, size):
        """A click on the map: the mark that is within PICK_PX of it, else the nearest place,
        for a map of `size` pixels; none, and nothing is picked. Around a mark there may be
        places by the dozen: who clicks on it means it."""
        def gap(km):
            at = place_in(shown.frame, km) if km else None
            return math.hypot((at[0] - x) * size[0], (at[1] - y) * size[1]) if at is not None else math.inf
        marks = [(gap(row.mark.spot.km), row.mark) for row in shown.rows if row.mark.kind != "pilot"]
        places = [(gap(place.km), Mark("place", place.name, ", ".join(word for word in (place.kind, place.area) if word), Spot(place.body, place.name, place.km)))
                  for place in S.places.atlas.places if place.body == shown.body]
        before, (self._picked, self._told) = self._picked, (None, "")
        # A spot that has just been saved is under my own mark: a click takes it, and the next one takes me.
        marks.sort(key=lambda one: (round(one[0], 3), one[1] == before, one[1].kind != "saved"))
        for found in (marks, places):
            near, mark = min(found, key=lambda one: one[0], default=(math.inf, None))
            if near <= PICK_PX:
                self._picked = mark
                return
