"""What the map in the overlay shows: which planet, what is marked on it, from how near it is
seen and what its list says.

Design of 2026-12-27 (section 5 of the maps and on-foot design), plan tasks 1 and 2 of
docs/superpowers/plans/2026-12-27-map.md. There is no canvas in it: `look(S, last)` turns the
overlay's state into a `MapShown`, a value, that the overlay puts on the state as `S.map` and
map_panel.py draws. It runs at every redraw, up to thirty times a second: nothing in it reads
sentences or files, only the state and the atlas that already sits on it.

The marks: my contract an amber diamond, a spot that I saved a cyan square, a pilot a disc in the colour of their status, a
meeting a green ring, me an arrow. The planet chooses by itself: my contract's, mine, the
jump's or the last jump's, the last one shown.
"""

import math
from typing import NamedTuple

from ..atlas.spots import surface_km

# --- the values -------------------------------------------------------------------


class Frame(NamedTuple):
    """How the map is seen: the longitude and latitude in its middle, and how many times
    nearer than the whole planet it is drawn."""

    longitude: float
    latitude: float
    zoom: float


WHOLE = Frame(180.0, 0.0, 1.0)  # the whole planet: longitude 0 at its left, north above


class Mark(NamedTuple):
    """One thing on the map: what it is (contract, pilot, meet or me), its name, the note the
    list says under it, where it is on a body, and a pilot's status."""

    kind: str
    name: str
    note: str
    spot: tuple
    status: str = ""


class Row(NamedTuple):
    """A mark in the list, with how far it is from me over the ground, or None."""

    mark: Mark
    km: float | None


class MapShown(NamedTuple):
    """What the map draws: the planet, its name, the frame, the list, who is elsewhere, the
    picture and, when there is nothing to show, why. `hint` is a line at its foot, `buttons`
    its own ones while it is held (map_hand.Button) and `ring` the km of the place that was
    picked, whose row is then the first."""

    body: str = ""
    title: str = ""
    frame: Frame = WHOLE
    rows: tuple = ()
    elsewhere: tuple = ()
    picture: object = None
    note: str = ""
    hint: str = ""
    buttons: tuple = ()
    ring: tuple | None = None


BACK = "you go back here"  # the note of the saved spot that was chosen


def note_of(saved, back) -> str:
    """What the list says under the name of a saved spot; `back` is the number of the chosen one."""
    if saved.ident == back:
        return BACK
    by = getattr(saved, "by", "")
    return f"shared by {by}" if by else "saved spot"



# --- the geometry -------------------------------------------------------------------

SPOT_EPS = 0.06      # degrees: marks that are this near are at the same place
ONE_ALONE = 3.0      # a mark alone, or all at one spot, is seen three times nearer
NEAREST = 8.0        # ... and never nearer than eight times
HALF = 0.4           # of the frame, from its middle: the marks go so far, and the rest is air for their names


def angles(km):
    """(longitude to the east, latitude to the north) of a spot's km from the centre, in degrees."""
    x, y, z = km
    if not (x or y or z):
        return 0.0, 0.0
    return math.degrees(math.atan2(y, x)) % 360.0, math.degrees(math.asin(max(-1.0, min(1.0, z / math.hypot(x, y, z)))))


def place_in(frame, km):
    """Where a spot falls in the frame, 0 to 1 across and down, or None when the frame leaves
    it out: it goes round the back of the map when that is shorter."""
    longitude, latitude = angles(km)
    across = 0.5 + (((longitude - frame.longitude + 180.0) % 360.0) - 180.0) / (360.0 / frame.zoom)
    down = 0.5 - (latitude - frame.latitude) / (180.0 / frame.zoom)
    return (across, down) if 0.0 <= across <= 1.0 and 0.0 <= down <= 1.0 else None


def frame_of(marks):
    """The frame that shows all the marks with some air around them: the marks that have km,
    up to eight times nearer, a mark alone or all at one spot three times. The longitudes take
    the smallest arc, so two on both sides of the edge are framed over it; it never leaves the
    map at the poles. WHOLE when there is nothing to frame."""
    seen = sorted((angles(mark.spot.km) for mark in marks if mark.spot and mark.spot.km))
    if not seen:
        return WHOLE
    longitudes = sorted({longitude for longitude, _ in seen})  # each once: between two equal ones there is no gap
    latitudes = [latitude for _, latitude in seen]
    # The smallest arc that holds them, round the back of the map when that is shorter: the
    # complement of the greatest gap between two of them.
    gaps = [(longitudes[(n + 1) % len(longitudes)] - longitudes[n]) % 360.0 for n in range(len(longitudes))]
    if len(longitudes) == 1:
        start, arc = longitudes[0], 0.0
    else:
        widest = max(range(len(gaps)), key=lambda n: gaps[n])
        start = longitudes[(widest + 1) % len(longitudes)]
        arc = 360.0 - gaps[widest]
    middle = (start + arc / 2) % 360.0
    across = max(abs(((longitude - middle + 180.0) % 360.0) - 180.0) for longitude in longitudes)
    span_lat = max(latitudes) - min(latitudes)
    # The middle in the north is the middle of the two ends, so that the marks that set it
    # stand at its two ends and the air is the same above and below.
    mid_lat = (max(latitudes) + min(latitudes)) / 2
    if across <= SPOT_EPS and span_lat <= SPOT_EPS:
        return Frame(middle, _clamped(mid_lat, ONE_ALONE), ONE_ALONE)
    # The widest of the two ways, kept inside the air on both sides.
    want = HALF * 360.0 / across if across > SPOT_EPS else math.inf
    want = min(want, HALF * 180.0 / (span_lat / 2) if span_lat > SPOT_EPS else math.inf)
    zoom = min(NEAREST, want)
    return Frame(middle, _clamped(mid_lat, zoom), zoom) if zoom > 1.0 else WHOLE


def _clamped(latitude, zoom):
    """The latitude of the middle, so that the frame never leaves the map at the poles."""
    edge = 90.0 - 90.0 / zoom
    return min(edge, max(-edge, latitude))


# --- which planet, and what is on it ----------------------------------------------------

def _in(atlas, body) -> bool:
    return body in atlas.bodies


def planet_of(S, last) -> str:
    """The planet the map shows: the newest meeting's, my contract's, mine, the jump's or the
    last jump's, the last one shown while I am in its system, or the first of mine. "" without
    an atlas."""
    finder = getattr(S, "places", None)
    if finder is None:
        return ""
    atlas = finder.atlas
    for called in getattr(S, "meets", ()) or ():  # the newest first, and one of a planet this
        spot = getattr(called.meet, "spot", None)  # atlas does not have is not gone to
        if spot and _in(atlas, spot.body):
            return spot.body
    jump = getattr(S, "jump", None)
    for spot in (getattr(S, "goal", None), getattr(S, "here", None), getattr(jump, "spot", None), getattr(S, "arrived", None)):
        if spot and _in(atlas, spot.body):
            return spot.body
    system = getattr(S, "system", "")
    if _in(atlas, last) and system in ("", atlas.bodies[last].system):
        return last
    # in space, the first planet there; and at the menu, any
    return min(atlas.bodies, key=lambda body: (atlas.bodies[body].system != system, body), default="")


def _somewhere(atlas, body) -> str:
    """`somewhere on <name>`, for a mark that is only on the planet."""
    body_here = atlas.bodies.get(body) if atlas else None
    return f"somewhere on {body_here.name}" if body_here else f"somewhere on {body}"


def marks_of(S, body) -> tuple:
    """What is marked on that planet, in the order the list reads: my contract, the meetings
    (plan 2026-12-27-meeting), the pilots who are there, me. A row an older version made
    without the keys does no harm."""
    finder = getattr(S, "places", None)
    if finder is None:
        return ()
    atlas = finder.atlas
    marks = []
    goal = getattr(S, "goal", None)
    if goal and goal.body == body:
        marks.append(Mark("contract", goal.name if goal.km else _somewhere(atlas, body), "your contract", goal))
    for called in getattr(S, "meets", ()) or ():
        spot = called.meet.spot
        if spot and spot.body == body:
            marks.append(Mark("meet", spot.name, "Your meeting" if called.own else f"Meet, says {called.handle}", spot))
    for p in getattr(S, "participants", ()) or ():
        spot = p.get("spot") if isinstance(p, dict) else None
        if spot and spot.body == body:
            marks.append(Mark("pilot", str(p.get("handle", "")), spot.name if spot.km else _somewhere(atlas, body), spot, str(p.get("status", ""))))
    here = getattr(S, "here", None)
    if here and here.body == body:
        marks.append(Mark("me", here.name if here.km else _somewhere(atlas, body), "you", here))
    for saved, spot in getattr(S, "saved", ()):  # the overlay's alone (helpers.services.saved_spots)
        if spot.body == body:
            marks.append(Mark("saved", spot.name, note_of(saved, getattr(S, "back", None)), spot))
    return tuple(marks)


def aside(mark) -> bool:
    """A saved spot that one is not going back to: there may be many, on the whole planet."""
    return mark.kind == "saved" and mark.note != BACK


# Pilots outside the game say nothing of where they are (2026-12-21): they are nowhere.
OUTSIDE = ("MENU", "LOADING")


def elsewhere_of(S, body) -> tuple:
    """Who is not on that planet, with where they are when they say it: `handle (place)`."""
    out = []
    for p in getattr(S, "participants", ()) or ():
        if not isinstance(p, dict) or p.get("status") in OUTSIDE:
            continue
        spot = p.get("spot")
        if spot and spot.body == body:
            continue
        where = str(p.get("location") or "").rsplit(" › ", 1)[-1].strip()
        out.append(f"{p.get('handle', '')} ({where})" if where else str(p.get("handle", "")))
    return tuple(out)


def rows_of(S, marks) -> tuple:
    """The list: my contract, the saved spot I go back to and the meetings first, the pilots by
    how far they are, me, and the other saved spots, the nearest first; each with how far from me over the ground, or None."""
    finder = getattr(S, "places", None)
    atlas = finder.atlas if finder else None
    here = getattr(S, "here", None)
    rows = tuple(
        Row(mark, None if mark.kind == "me" or not atlas else surface_km(atlas, here, mark.spot))
        for mark in marks
    )
    head = tuple(sorted((row for row in rows if row.mark.kind in ("contract", "meet", "saved") and not aside(row.mark)),
                        key=lambda row: ("contract", "saved", "meet").index(row.mark.kind)))
    pilots = tuple(sorted((row for row in rows if row.mark.kind == "pilot"),
                          key=lambda row: row.km if row.km is not None else math.inf))
    tail = tuple(row for row in rows if row.mark.kind == "me")
    others = tuple(sorted((row for row in rows if aside(row.mark)), key=lambda row: row.km if row.km is not None else math.inf))
    return head + pilots + tail + others


def nearest(rows, many) -> tuple:
    """The `many` nearest, whatever they are, and not me; in their order when nothing is known.
    The saved spots one does not go back to come after all the rest."""
    held = [row for row in rows if row.mark.kind != "me"]
    return tuple(sorted(held, key=lambda row: (aside(row.mark), row.km if row.km is not None else math.inf))[:many])


# --- all of it ----------------------------------------------------------------------

NO_ATLAS = "The map is drawn from the game's files, and there is no atlas of them yet."
NO_PLANET = "No planet to show: the atlas of the game's files has none."


def look(S, last, body="") -> MapShown:
    """What the map shows right now, as a value. `last` is the planet shown last (it is kept
    while nothing new happens); `body` one that was chosen by hand, as none when the atlas
    does not have it."""
    finder = getattr(S, "places", None)
    if finder is None:
        return MapShown(note=NO_ATLAS)
    atlas = finder.atlas
    if body not in atlas.bodies:
        body = planet_of(S, last)
    if body not in atlas.bodies:
        return MapShown(note=NO_PLANET)
    marks = marks_of(S, body)
    return MapShown(
        body=body,
        title=atlas.bodies[body].name,
        frame=frame_of([mark for mark in marks if not aside(mark)]),
        rows=rows_of(S, marks),
        elsewhere=elsewhere_of(S, body),
    )
