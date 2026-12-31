"""What the map in the overlay shows in space: the system seen from above, its star in the middle.

The user, 2026-12-30: "tenemos que tener mapas estelares para poder usar el locate me, en el
espacio". Design docs/superpowers/specs/2026-12-30-system-map-design.md. As with the map of a planet
(map_view.py) there is no canvas here: `look` makes a value out of the overlay's state and the
atlas, `SystemHand` is what the player's hand does on it, and system_panel.py draws it.

Everything is in metres from the star, as `/showlocation` counts them. The systems are flat: less
than a hundredth part of what they are wide. So seen from above little is lost, and the distances
are measured in straight line with the height too.
"""

import math
from functools import lru_cache
from typing import NamedTuple

from ..atlas.spots import Spot, far
from .map_hand import PICK_PX, Button, ago, spot_buttons
from .map_view import BACK, NO_ATLAS, OUTSIDE, Mark, Row, note_of
from .whereabouts import STATION_KM

ASPECT = 2.0            # the map is twice as wide as it is high
AIR = 1.12              # around what is framed
SMALLEST = 2e7          # metres from top to bottom, the nearest that it is seen from
STEP = 1.6              # between two steps of nearer and farther
NEAR_KM = 1e6           # nearer than this to something with a name, one is so far from it
NO_SYSTEM = "The game has not said yet which system this is."
MINOR = ("point", "base", "cluster", "array")   # what is in the list only when it is near
# From how near (metres from top to bottom) each of these is drawn; the rest, always.
DRAWN = {"moon": 1.2e10, "point": 2e11, "base": 2e11, "cluster": 2e11, "array": 6e9}
MINOR_ROWS, MINOR_KM = 2, 1e6
KINDS = {"planet": "planet", "moon": "moon", "jump": "jump point", "station": "station", "point": "Lagrange point", "base": "asteroid base",
         "cluster": "asteroid cluster", "array": "comm array"}


class SystemFrame(NamedTuple):
    """What is in the middle, and how many metres there are from the top to the bottom."""

    x: float
    y: float
    span: float


class Item(NamedTuple):
    """One thing on the map: its kind, its name, where it is, and the id of a body or a pilot's status."""

    kind: str
    name: str
    at: tuple
    body: str = ""
    status: str = ""
    id: str = ""        # the telemetry's
    english: str = ""   # its name in English, when the game is in another language


class SystemShown(NamedTuple):
    """What the map draws. `body` is the system; `items` what is always there, `marks` what is mine and the
    group's; `orbits` circles (x, y, radius); `jump` (x, y, x, y, gone) in thousand million metres; the rest as in MapShown."""

    body: str = ""
    title: str = ""
    frame: SystemFrame = SystemFrame(0.0, 0.0, 1.0)
    items: tuple = ()
    marks: tuple = ()
    orbits: tuple = ()
    jump: tuple | None = None
    rows: tuple = ()
    elsewhere: tuple = ()
    note: str = ""
    hint: str = ""
    buttons: tuple = ()
    ring: tuple | None = None


def place_in(frame, at) -> "tuple | None":
    """Where that is in the frame, 0 to 1 across and down, or None out of it. North is above."""
    across, down = 0.5 + (at[0] - frame.x) / (frame.span * ASPECT), 0.5 - (at[1] - frame.y) / frame.span
    return (across, down) if 0.0 <= across <= 1.0 and 0.0 <= down <= 1.0 else None


def frame_of(spots) -> SystemFrame:
    """The frame that has all of those, with some air."""
    left, right = min(at[0] for at in spots), max(at[0] for at in spots)
    low, high = min(at[1] for at in spots), max(at[1] for at in spots)
    return SystemFrame((left + right) / 2, (low + high) / 2, max(SMALLEST, AIR * (high - low), AIR * (right - left) / ASPECT))


def _clipped(x1, y1, x2, y2):
    """That part of a line that is from 0 to 1 both ways, or None."""
    begin, end, dx, dy = 0.0, 1.0, x2 - x1, y2 - y1
    for by, room in ((-dx, x1), (dx, 1 - x1), (-dy, y1), (dy, 1 - y1)):
        if by == 0:
            if room < 0:
                return None
            continue
        share = room / by
        if by < 0:
            begin = max(begin, share)
        else:
            end = min(end, share)
    return (x1 + begin * dx, y1 + begin * dy, x1 + end * dx, y1 + end * dy) if begin < end else None


@lru_cache(maxsize=64)
def orbit(x, y, radius, frame) -> tuple:
    """The lines of a circle that are seen in the frame, from 0 to 1: (x, y, x, y) each."""
    wide, tall = frame.span * ASPECT, frame.span
    nearest = math.hypot(max(abs(frame.x - x) - wide / 2, 0), max(abs(frame.y - y) - tall / 2, 0))
    farthest = math.hypot(abs(frame.x - x) + wide / 2, abs(frame.y - y) + tall / 2)
    if not nearest <= radius <= farthest or radius < tall / 400:
        return ()
    # Of a circle that is much larger than the map only the side that looks at it, and as fine as it needs.
    half = math.pi if radius < 2 * wide else min(math.pi, 1.2 * wide / radius)
    towards, many = math.atan2(frame.y - y, frame.x - x), 180
    points = [(0.5 + (x + radius * math.cos(angle) - frame.x) / wide, 0.5 - (y + radius * math.sin(angle) - frame.y) / tall)
              for angle in (towards - half + 2 * half * n / many for n in range(many + 1))]
    return tuple(line for line in (_clipped(*a, *b) for a, b in zip(points, points[1:])) if line)


@lru_cache(maxsize=8)
def _still(atlas, system) -> tuple:
    """(the items, the orbits, the frame of all of it) of a system: they do not change."""
    items, orbits = [], []
    bodies = [body for body in atlas.bodies.values() if body.system == system and body.centre]
    planets = {body.id: body for body in bodies if body.id[-1:].isdigit()}
    for body in bodies:
        items.append(Item("planet" if body.id in planets else "moon", body.name, body.centre, body.id))
    for body in planets.values():
        orbits.append((0.0, 0.0, math.hypot(*body.centre[:2])))
    for body in bodies:
        planet = planets.get(body.id[:-1])
        if body.id not in planets and planet is not None:
            orbits.append((*planet.centre[:2], math.dist(body.centre[:2], planet.centre[:2])))
    items += [Item(one.kind, one.name, one.at, id=one.id, english=one.english) for one in atlas.space if one.system == system]
    return tuple(items), tuple(orbits), frame_of([(0.0, 0.0), *(item.at for item in items)])


def has(atlas, system) -> bool:
    """Whether there is anything to draw of that system."""
    return bool(system) and bool(_still(atlas, system)[0])


def _called(items, name, ident=""):
    """What the telemetry calls so, by its id or else by its name; None when there is none, or
    several: there are seventy stations of two names in Nyx."""
    found = [item for item in items if ident and item.id == ident]
    name = str(name or "").rsplit(" \u203a ", 1)[-1].strip().casefold()
    found = found or [item for item in items if name and name in (item.name.casefold(), item.english.casefold())]
    return found[0] if len(found) == 1 else None


def _of_spot(S, items, spot):
    return next((item.at for item in items if spot is not None and item.body and item.body == spot.body), None)


def _jump(S, items):
    """((x, y, z) from, (x, y, z) to, gone) of the jump under way, or None when one of its ends is not known."""
    jump = getattr(S, "jump", None)
    if jump is None:
        return None
    to = _of_spot(S, items, jump.spot) or getattr(_called(items, jump.to), "at", None)
    since = getattr(_called(items, jump.origin), "at", None)
    if since is None:
        spot = S.places.in_text(jump.origin) if jump.origin else None
        since = _of_spot(S, items, spot)
    return (since, to, jump.gone) if since is not None and to is not None else None


def _me(S, items, jump) -> "tuple | None":
    """(where I am, what it is called, the note) or None."""
    if jump is not None:
        (since, to, gone) = jump
        return tuple(a + (b - a) * round(gone, 3) for a, b in zip(since, to)), f"on the way to {S.jump.to}" if S.jump.to else "on the way", "you"
    if getattr(S, "jump", None) is not None:
        return None
    point, wall = getattr(S, "point", None), getattr(S, "wall", None)
    here = getattr(S, "here", None)
    if point is not None:
        read, at = point
        gap, name, kind = min(((math.dist(at, item.at) / 1000, item.name, item.kind) for item in items), default=(math.inf, "", ""))
        at_it = kind in ("station", "jump") and gap <= STATION_KM
        says = here.name if here is not None else name if at_it else f"{far(gap)} from {name}" if gap <= NEAR_KM else "in space"
        return tuple(at), says, f"you, {ago(wall - read)}" if wall is not None else "you"
    at = _of_spot(S, items, here)
    if at is not None:
        return at, here.name, "you"
    item = _called(items, getattr(S, "location", ""), next(iter(getattr(S, "place_ids", ())[-1:]), ""))
    return (item.at, item.name, "you") if item is not None else None


def look(S, frame) -> SystemShown:
    """What the map of the system shows right now. `frame` is the one that the hand has set, or None."""
    finder, system = getattr(S, "places", None), getattr(S, "system", "")
    if finder is None:
        return SystemShown(note=NO_ATLAS)
    if not has(finder.atlas, system):
        return SystemShown(note=NO_SYSTEM)
    items, orbits, whole = _still(finder.atlas, system)
    jump = _jump(S, items)
    me = _me(S, items, jump)
    marks, notes, elsewhere = [], {}, []

    def mark(kind, name, at, note, status="", spot=None):
        item = Item(kind, name, at, spot.body if spot is not None else "", status)
        marks.append(item)
        notes[item] = note
    goal = getattr(S, "goal", None)
    if _of_spot(S, items, goal) is not None:
        mark("contract", goal.name, _of_spot(S, items, goal), "your contract", spot=goal)
    for called in getattr(S, "meets", ()) or ():
        spot = called.meet.spot
        if _of_spot(S, items, spot) is not None:
            mark("meet", spot.name, _of_spot(S, items, spot), "Your meeting" if called.own else f"Meet, says {called.handle}", spot=spot)
    for saved, at in getattr(S, "space_saved", ()):
        mark("saved", saved.name, at, note_of(saved, getattr(S, "back", None)))
    for pilot in getattr(S, "participants", ()) or ():
        if not isinstance(pilot, dict) or pilot.get("status") in OUTSIDE:
            continue
        who, where, spot = str(pilot.get("handle", "")), str(pilot.get("location") or "").rsplit(" \u203a ", 1)[-1].strip(), pilot.get("spot")
        at = _of_spot(S, items, spot) if spot is not None else getattr(_called(items, where), "at", None)
        if at is None:
            elsewhere.append(f"{who} ({where})" if where else who)
        else:
            mark("pilot", who, at, spot.name if spot is not None else where, str(pilot.get("status", "")), spot)
    if me is not None:
        mark("me", me[1], me[0], me[2], spot=getattr(S, "here", None) if jump is None else None)

    def row(item):
        note = notes.get(item) or KINDS.get(item.kind, "")
        km = math.dist(me[0], item.at) / 1000 if me is not None and item.kind != "me" else None
        return Row(Mark(item.kind, item.name, note, Spot(system, item.name, item.at), item.status), km)  # the metres, to tell two of one name
    distance = (lambda one: one.km if one.km is not None else math.inf)
    first = [row(item) for item in marks if item.kind in ("contract", "meet", "saved")]
    others_saved = sorted((one for one in first if one.mark.kind == "saved" and one.mark.note != BACK), key=distance)  # there may be many
    first = sorted((one for one in first if one not in others_saved), key=lambda one: ("contract", "saved", "meet").index(one.mark.kind))
    pilots = sorted((row(item) for item in marks if item.kind == "pilot"), key=distance)
    others = [item for item in items if me is None or item.at != me[0]]  # where I am is said by my own row
    large = sorted((row(item) for item in others if item.kind not in MINOR and item.kind != "moon" or item.kind == "moon" and me is not None), key=distance)
    small = [one for one in sorted((row(item) for item in others if item.kind in MINOR), key=distance) if one.km is not None and one.km < MINOR_KM][:MINOR_ROWS]
    mine = [row(item) for item in marks if item.kind == "me"]
    rows = (*first, *pilots, *mine, *sorted((*large, *small), key=distance), *others_saved)
    if frame is None:
        frame = whole if jump is None else frame_of([jump[0], jump[1]])
    return SystemShown(system, f"{system.upper()} SYSTEM", frame, items, tuple(marks), orbits,
                       (*(v / 1e9 for v in jump[0][:2]), *(v / 1e9 for v in jump[1][:2]), round(jump[2], 3)) if jump is not None else None, rows, tuple(elsewhere))


def nearest(rows, many) -> tuple:
    """The first of the list for the compact layout, and not me: the small things after all the rest."""
    return tuple(sorted((row for row in rows if row.mark.kind != "me"), key=lambda row: row.mark.kind in MINOR or row.mark.kind == "saved" and row.mark.note != BACK)[:many])


class SystemHand:
    """What the player's hand does on it while Alt+Shift holds the overlay, as MapHand on a planet's."""

    def __init__(self):
        self._frame = None    # the one that was set by hand
        self._held = None     # the frame when a drag began
        self._picked = None   # the Item that was clicked
        self._system = None   # the one that was looked at last

    def let_go(self):
        self._frame = self._held = self._picked = None

    @property
    def picked(self) -> "Item | None":
        return self._picked

    @property
    def body(self) -> str:
        """The planet or moon that is picked, "" for none."""
        return self._picked.body if self._picked is not None else ""

    def look(self, S) -> SystemShown:
        system = getattr(S, "system", "")
        if system != self._system:
            self.let_go()
            self._system = system
        shown = look(S, self._frame)
        if not shown.body or self._picked is None:
            return shown
        picked = self._same(shown, self._picked)
        if picked is None:  # a pilot who has left, a spot that was forgotten
            self._picked = None
            return shown
        self._picked = picked
        head = next((row for row in shown.rows if (row.mark.kind, row.mark.name, row.mark.spot.km) == (picked.kind, picked.name, picked.at)), None)
        if head is None:
            me = next((item.at for item in shown.marks if item.kind == "me"), None)
            head = Row(Mark(picked.kind, picked.name, KINDS.get(picked.kind, ""), Spot(shown.body, picked.name, picked.at)), math.dist(me, picked.at) / 1000 if me is not None else None)
        return shown._replace(rows=(head, *(row for row in shown.rows if row is not head)), ring=picked.at)

    @staticmethod
    def _same(shown, item):
        """That one as it is now: a pilot, or oneself, may have moved."""
        moves = item.kind in ("pilot", "me")
        return next((one for one in (*shown.marks, *shown.items) if one.kind == item.kind and (one.at == item.at or moves) and (one.name == item.name or one.kind in ("me", "saved"))), None)

    def saved(self, S) -> "int | None":
        """The number of the saved spot that is picked, or None."""
        return getattr(self._saved(S), "ident", None)

    def _saved(self, S):
        return next((saved for saved, at in getattr(S, "space_saved", ()) if self._picked is not None and self._picked.kind == "saved" and at == self._picked.at), None)

    def unpick(self):
        self._picked = None

    def buttons(self, S, shown) -> tuple:
        out = [Button("map_space", "PLANET")]
        if shown.body:
            out.insert(0, Button("map_auto", shown.title))
            whole = _still(S.places.atlas, shown.body)[2].span
            out += [Button("map_minus", "\u2212", shown.frame.span < whole * 0.99), Button("map_plus", "+", shown.frame.span > SMALLEST * 1.01)]
        if self._saved(S) is not None:
            out += spot_buttons(self._saved(S), getattr(S, "back", None), getattr(S, "sharing", False))
        return tuple(out)

    def nearer(self, S, shown, up):
        """A step nearer, or farther. The first one from the map's own frame goes to what is picked,
        or to oneself: the middle of it is the star, and there is nobody there."""
        if not shown.body:
            return
        whole = _still(S.places.atlas, shown.body)[2]
        frame, span = shown.frame, shown.frame.span / STEP if up else shown.frame.span * STEP
        if span >= whole.span:
            self._frame = whole
            return
        if up and (self._frame is None or self._frame == whole):
            to = self._picked or next((item for item in shown.marks if item.kind == "me"), None)
            frame = frame._replace(x=to.at[0], y=to.at[1]) if to is not None else frame
        self._frame = frame._replace(span=max(SMALLEST, span))

    def hold(self, shown):
        self._held = shown.frame

    def drag(self, across, down):
        if self._held is not None:
            self._frame = self._held._replace(x=self._held.x - across * self._held.span * ASPECT, y=self._held.y + down * self._held.span)

    def drop(self):
        self._held = None

    def pick(self, _S, shown, x, y, size):
        """The nearest to a click, within PICK_PX of a map of `size` pixels; what is mine and the group's goes first."""
        def gap(item):
            at = place_in(shown.frame, item.at)
            return math.hypot((at[0] - x) * size[0], (at[1] - y) * size[1]) if at is not None else math.inf
        before, self._picked = self._picked, None
        seen = [item for item in shown.items if shown.frame.span <= DRAWN.get(item.kind, math.inf)]
        near = [item for item in (*shown.marks, *seen) if gap(item) <= PICK_PX]
        if near:
            order = {item: number for number, item in enumerate(near)}
            self._picked = min(near, key=lambda item: (item == before, item.kind in MINOR, round(gap(item)), order[item]))
