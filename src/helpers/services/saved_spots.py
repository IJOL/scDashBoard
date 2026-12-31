"""The spots of a planet that the player saves, and the way back to one of them.

The user, 2026-12-30: "la funcionalidad de guardar posición actual en el mapa, y hacer una
utilidad para poder volver al punto marcado". The game gives no position by itself: each one is a
`/showlocation`, that a press of the player's key writes in its chat (helpers.services.locate),
or that they type. Never this by itself.

What is kept is the reading, the point and its moment, for the ground turns under it
(helpers.atlas.turn). Where it is on the ground is worked out when it is asked, together with
where one is now and with the same turn: so an angle that is wrong, or that nobody knows, moves
both alike, and the distance between them is right. The heading takes a known one, for the game's
compass counts from a spot of the equator (helpers.atlas.way.compass).

Between two readings it goes on by itself, with the heading and the speed that the telemetry has of
one's ship: 3.89 km for the 3.88 of a leg that the user flew over Fuego. So there is an arrow with how
much to turn, and the distance goes down; the wind and a drift add up, and another reading takes them off.

They are the player's own, and nothing of them goes to the log. One goes to the group, or to everybody,
only when it is shared (helpers.services.locations), and those that others share are here beside
one's own (the shared spots' design, 2026-12-31).
"""

import json
import logging
import math
import os
import re
import shutil
import threading
import time
from collections import Counter
from pathlib import Path
from typing import NamedTuple

from ..atlas.atlas import LANDING_ZONE
from ..atlas.spots import ANYWHERE, Spot, far, surface_km
from ..atlas.turn import Turn, body_at, measure, on_body
from ..atlas.way import compass, step
from ..core.channels import FRAME_CHANNEL, POINT_CHANNEL
from ..core.hotkeys import words
from ..overlay.state import figure, system_of
from ..overlay.whereabouts import GROUND_KM, ROUGH_KM, STATION_KM, name_of
from ..realtime.payload import unpiled
from .capture import REPLAY_KEY
from .locate import BROUGHT, NOT_IN_FRONT

log = logging.getLogger(__name__)

ANSWER_S = 4.0     # what the game is given to say where one is
BY_HAND_S = 30.0   # a /showlocation typed so soon after the key is still to be saved
FRESH_S = 5.0      # an answer of Locate me so recent is the one to save: the game is not asked again
NOTE_S = 5.0       # how long what happened is told
THERE_KM = 1e6     # in space, nearer than this to something with a name, one is so far from it
HERE_KM = 0.1      # nearer than this, one is there
NEAR_KM = 0.3      # and nearer than this the arrow would only spin
STRAIGHT = 3       # degrees off that are straight on
FLOWN_KM = 30.0    # by itself, from here on it asks for a reading
GAP_S = 0.5        # longer without a frame is not flown: nobody knows what it was
AWAY_S = 60.0      # so long without a frame of one's own ship, one may be anywhere
STILL_KM = 0.05    # flown so little, one is where the reading says
NAME_MAX = 60
OTHERS_MAX = 200   # spots of others
HIDDEN_MAX = 500   # ... that this player does not want to see
KEY_MAX = 64
LATEST = 4.1e9     # unix seconds, in 2099
FAR_M = 1e13       # farther from its star than this there is nothing
LET_GO_S = 10.0    # what the overlay's button gives to let go of the keys that hold it
AIM = 0            # the number of the place of the game that one goes to
PLACES_MOST = 12   # that one may be at, to choose from
SOME_TURN = Turn(0.0, 0.0)  # for two readings of a planet whose angle nobody knows

FROM = re.compile(r"(near|about) |\d[\d.,]* k?m from ")  # names that are no place: "2.7 km from Last Landings"
ASKING = "Asking the game\u2026"
OFF = "Off in SETTINGS: Find me with /showlocation"
NO_ANSWER = "No answer: type /showlocation"
LET_GO = "Let go of Alt and Shift"
SPACE = "You are in space, far from everything"
NOT_THERE = "Not saved: only on a planet or a moon"
NO_ATLAS = "Not saved: the game's places are not read yet"
ARROW = "The arrow works on this planet now"
EXACT = "The arrow is exact on {} now"
KEPT_EXACT = "Saved, and the arrow is exact on {} now"
STOPPED_MS = 2.0   # slower than this, one stands where the reading says
TOLD_S = 2.0       # the telemetry's word of the place is no older than this
BY_IT_KM = 0.3     # a reading so far north or south of the middle of a place is at it, for that does not turn
LEVEL_KM = 0.15    # and so far over or under it
MOVED = "The list of places has changed: look for it again"
NOT_ANY = "Ask the game where you are first"


class Saved(NamedTuple):
    """A spot: its number and name, the planet by the atlas's id and as it is called (in space, the
    system, "nyx" and "Nyx system"), and the reading: unix seconds, and metres from the star.
    `game`: those seconds are of the game's clock, the same for everybody. `key` is its name in the
    server's table, once it has been shared; `group`, where it is shared now: a group's id, "" for
    everybody, None for nowhere; `by`, whose it is, "" one's own. The others' have an `ident` under 0.
    A place of the game's files has no reading and `km`, where it is on the ground; its number is AIM, and it is in no list."""

    ident: int
    name: str
    body: str
    planet: str
    at: float
    point: tuple
    key: str = ""
    group: str | None = None
    by: str = ""
    game: bool = False
    km: tuple | None = None


class Route(NamedTuple):
    """How to get to a spot of a planet from space: the place to jump to, and from there how far, and the heading of the
    game's compass, or None where nobody knows how the planet turns; `direct` when the jump ends there."""

    name: str
    km: float
    heading: int | None
    direct: bool


class Line(NamedTuple):
    """What the overlay says of the way back: a name, how much to turn or else the heading, and
    how far; `tone` is "way", "here", "wait" (there is no reading that serves) or "note" (what a
    key did); `turn`, for the arrow, in degrees to the right, under 0 to the left, or None."""

    name: str
    middle: str
    right: str
    tone: str
    turn: int | None = None


def _north(km) -> float:
    return math.asin(max(-1.0, min(1.0, km[2] / (math.hypot(*km) or 1.0))))


def _since(seconds) -> str:
    if seconds < 5:
        return "now"
    if seconds < 60:
        return f"{int(seconds // 5) * 5} s ago"
    return f"{int(seconds // 60)} min ago" if seconds < 3600 else f"{int(seconds // 3600)} h ago"


def _read(one) -> "Saved | None":
    """One of the file, or None when it is not whole."""
    try:
        at, point = float(one["at"]), tuple(float(metres) for metres in one["point"])
        if len(point) != 3 or not all(map(math.isfinite, (at, *point))) or not all(isinstance(one[key], str) and one[key] for key in ("name", "body", "planet")):
            return None
        key, group, by = one.get("key"), one.get("group"), one.get("by")
        return Saved(int(one["ident"]), one["name"][:NAME_MAX], one["body"], one["planet"], at, point, key if isinstance(key, str) else "",
                     group if isinstance(group, str) else None, by if isinstance(by, str) else "", one.get("game") is True)
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


def _words(value) -> str:
    """Somebody else's text, as one line that can be drawn."""
    return unpiled(" ".join("".join(ch if ch.isprintable() else " " for ch in value[:4 * NAME_MAX]).split()))[:NAME_MAX].strip() if isinstance(value, str) else ""


def _theirs(row) -> "Saved | None":
    """A row of the server's table, with no number yet, or None when it is not a whole one."""
    try:
        key, name, body, at, point = (row[column] for column in ("key", "name", "body", "at", "point"))
        figures = [at, *point]
        if any(isinstance(one, bool) or not isinstance(one, (int, float)) for one in figures) or len(figures) != 4 or not all(math.isfinite(one) for one in figures):
            return None
        if not isinstance(key, str) or not 0 < len(key) <= KEY_MAX or not isinstance(body, str) or not _words(name) or not 0 < at < LATEST or max(map(abs, point)) > FAR_M:
            return None
        return Saved(0, _words(name), body, "", float(at), tuple(map(float, point)), key, None, _words(row.get("handle")) or "Unknown", True)
    except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
        return None


class SavedSpots:
    """`places` gives the finder of the game's places, or None; `turns` are the planets'
    (helpers.atlas.calibration.Calibration); `locate` writes the words in the game's chat and says "" or
    why not. The window's thread calls it, the bus's brings the readings and one of its own waits
    for the game."""

    def __init__(self, bus, config, places, turns, locate, file=None, clock=time.time):
        self._bus, self._config, self._places, self._turns, self._locate, self._clock = bus, config, places, turns, locate, clock
        self._file = Path(file) if file is not None else None
        self._never_kept = file is None  # nobody asked for a file: the tests
        self._lock = threading.RLock()
        self._spots, self._chosen = [], None
        self._rows, self._theirs = [], (None, [])  # what others share: as it came, and (the atlas it was looked at with, those that are somewhere in it)
        self._numbers = {}               # the number of each of them, by its key
        self._followed = None            # the one of them that is the way back, which stays when it is taken away
        self._gone = {}                  # the keys of one's own that were deleted here, and may still be in the server
        self._hidden = {}                # the keys of those that the player does not want to see, the last one the newest
        self._aim = None                 # the place of the game's files that one goes to, while it is the chosen one
        self._last = None                # (unix seconds, point) of the last reading
        self._off = 0.0                  # how far the game's clock was ahead of this PC's in it
        self._last_by = 0.0, False       # ... its moment by this PC's clock, and whether those seconds are the game's
        self._body, self._km = "", None  # where one is by now: the planet, and the km on it while its turn is known
        self._turn = None                # the turn of the planet that this was worked out with
        self._flown = 0.0                # how much of it has gone by itself
        self._heard_at, self._away = 0.0, 0.0  # when the reading came, and how long without a frame of one's ship since
        self._system = ""                # the one that the telemetry said last: in each the same figures are another place
        self._nose, self._framed = None, None  # the ship's heading, and when the last frame came
        self._fresh = False              # the last reading was asked to know where one is, and has not been saved
        self._until = 0.0                # a reading that comes before then is to be saved
        self._stands = 0.0, None         # when a frame last had one standing still, and the place it named (atlas.spots.Spot)
        self._taught = None              # the reading that made a turn exact by itself
        self._note, self._noted = "", 0.0
        self._heard = threading.Event()
        self._subscriptions = []
        self._asked = None, None         # what `untold` was asked, and what it said: the web panel asks ten times a second
        self._named = None, frozenset()  # the names of the places of the atlas, by their planet
        self._routed = None, None        # what `route` was asked, and what it said
        self.busy = False                # the game is being asked
        self.answer_s = ANSWER_S
        self._load()

    def start(self):
        if not self._subscriptions:
            self._subscriptions = [self._bus.subscribe(POINT_CHANNEL, self._on_point), self._bus.subscribe(FRAME_CHANNEL, self._on_frame)]

    def stop(self):
        for subscription in self._subscriptions:
            self._bus.unsubscribe(subscription)
        self._subscriptions = []

    # -- the file --------------------------------------------------------------------------

    def _load(self):
        if self._file is None:
            return
        try:
            data = json.loads(self._file.read_text(encoding="utf-8"))
            spots = {spot.ident: spot for spot in map(_read, data["spots"]) if spot is not None}
        except FileNotFoundError:
            return
        except OSError as exc:
            log.warning("the saved spots could not be read, and are not written over: %s", exc.strerror)
            self._file = None
            return
        except (ValueError, TypeError, KeyError):
            log.warning("the saved spots could not be read: the file is put aside")
            try:
                os.replace(self._file, self._file.with_name(f"{self._file.name}.broken"))
            except OSError:
                self._file = None
            return
        self._spots = sorted(spots.values(), key=lambda spot: spot.ident)
        chosen = data.get("chosen")
        self._chosen = chosen if type(chosen) is int and chosen in spots else None
        followed = data.get("followed")
        self._hidden, self._gone = (dict.fromkeys(key for key in keys if isinstance(key, str)) if isinstance(keys, list) else {} for keys in (data.get("hidden"), data.get("gone")))
        followed = _read(followed) if isinstance(followed, dict) else None
        if followed is not None and followed.key and followed.by:
            self._chosen = self._number(followed.key)
            self._followed = followed._replace(ident=self._chosen)
        aim = data.get("aim")
        try:
            km = tuple(float(one) for one in aim["km"])
            if self._followed is None and len(km) == 3 and all(map(math.isfinite, km)) and all(isinstance(aim[key], str) and aim[key] for key in ("name", "body", "planet")):
                self._aim, self._chosen = Saved(AIM, aim["name"], aim["body"], aim["planet"], 0.0, (), km), AIM
        except (KeyError, TypeError, ValueError):
            pass  # there was none
        if len(spots) < len(data["spots"]):
            log.warning("some of the saved spots could not be read: the file as it was is kept aside")
            try:
                shutil.copyfile(self._file, self._file.with_name(f"{self._file.name}.broken"))
            except OSError:
                pass

    def _changed(self) -> bool:
        """Write them; whether they are on the disk."""
        if self._file is None:
            return False
        try:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            new = self._file.with_name(f"{self._file.name}.new")
            theirs = self._followed is not None  # an older version knows nothing of them, nor of a place of the game, nor finds their number
            aim = self._aim if self._chosen == AIM else None
            kept = {"chosen": None if theirs or aim is not None else self._chosen, "spots": [{key: value for key, value in spot._asdict().items() if key != "km"} for spot in self._spots],
                    "followed": self._followed._asdict() if theirs else None, "hidden": list(self._hidden), "gone": list(self._gone)}
            if aim is not None:
                kept["aim"] = {key: getattr(aim, key) for key in ("name", "body", "planet", "km")}
            new.write_text(json.dumps(kept), encoding="utf-8")
            os.replace(new, self._file)
        except OSError as exc:
            log.warning("the saved spots could not be written: %s", exc.strerror)
            return False
        return True

    # -- what there is ---------------------------------------------------------------------

    @property
    def all(self) -> list:
        """The spots, the newest first, and after one's own those of others."""
        with self._lock:
            return self._spots[::-1] + self._others()

    @property
    def hidden(self) -> set:
        """The keys of those of others that are not to be seen."""
        with self._lock:
            return set(self._hidden)

    @property
    def gone(self) -> set:
        """The keys of one's own that were deleted, and that the server may still have."""
        with self._lock:
            return set(self._gone)

    def done(self, key):
        """The server has that one no more."""
        with self._lock:
            if key in self._gone:
                del self._gone[key]
                self._changed()

    def find(self, ident) -> "Saved | None":
        """The one with that number, or None."""
        return next((spot for spot in self.all if spot.ident == ident), None)

    @property
    def chosen(self) -> "Saved | None":
        """The one to go back to, or None."""
        with self._lock:
            return self._followed or (self._aim if self._chosen == AIM else None) or next((spot for spot in self._spots if spot.ident == self._chosen), None)

    def go_to(self, number, name) -> str:
        """To a place of the game's files, by its number in the atlas and its name, for the numbers change with it: "" or why not."""
        finder = self._places()
        places = finder.atlas.places if finder is not None else ()
        if type(number) is not int or not 0 <= number < len(places) or places[number].name != name:
            return MOVED
        place = places[number]
        with self._lock:
            self._tell("")
            self._aim, self._chosen, self._followed = Saved(AIM, place.name, place.body, finder.atlas.bodies[place.body].name, 0.0, (), place.km), AIM, None
            self._changed()
        return ""

    def go(self, ident):
        """Back to that one."""
        with self._lock:
            spot = self.find(ident)
            if spot is not None:
                self._tell("")  # the way, at once
                if ident != self._chosen:
                    self._chosen, self._followed = ident, spot if spot.by else None
                    self._changed()

    def halt(self):
        """To none."""
        with self._lock:
            if self._chosen is not None:
                self._chosen = self._followed = None
                self._changed()

    def of_the_game(self, spot) -> bool:
        """Whether that spot is one of the game's own places: the player keeps it at hand, and it is not theirs to name."""
        finder = self._places()
        if finder is None:
            return False
        if self._named[0] is not finder:
            self._named = finder, {(place.body, place.name) for place in finder.atlas.places}
        return (spot.body, spot.name) in self._named[1]

    def rename(self, ident, name):
        name = " ".join(str(name).split())[:NAME_MAX]
        with self._lock:
            for number, spot in enumerate(self._spots):
                if name and spot.ident == ident and spot.name != name:
                    self._spots[number] = spot._replace(name=name)
                    self._changed()

    # -- what is shared ----------------------------------------------------------------------

    def _number(self, key) -> int:
        """The same one for the same spot while the app runs."""
        return self._numbers.setdefault(key, -1 - len(self._numbers))

    def _others(self) -> list:
        finder = self._places()
        if finder is None:
            return []
        atlas = finder.atlas
        if self._theirs[0] is not atlas:
            systems, found = {body.system for body in atlas.bodies.values()}, []
            for spot in self._rows:
                body = atlas.bodies.get(spot.body)
                if spot.key not in self._hidden and (body is not None or spot.body in systems):
                    found.append(spot._replace(ident=self._number(spot.key), planet=body.name if body is not None else f"{spot.body.capitalize()} system"))
            self._theirs = atlas, found
        return list(self._theirs[1])

    def others(self, rows):
        """What others share by now: the rows of the server's table, as they come."""
        whole = {spot.key: spot for spot in map(_theirs, rows if isinstance(rows, list) else ()) if spot is not None}
        with self._lock:
            self._rows, self._theirs = list(whole.values())[:OTHERS_MAX], (None, [])
            if self._followed is not None:  # it may have another name
                now = next((spot for spot in self._others() if spot.key == self._followed.key), None)
                if now is not None and now != self._followed:
                    self._followed = now
                    self._changed()

    def shared(self, ident, key, group):
        """One's own is in the server's table, for that group ("" everybody)."""
        self._note_shared(ident, key=key, group=group)

    def unshared(self, ident):
        self._note_shared(ident, group=None)

    def _note_shared(self, ident, **what):
        with self._lock:
            for number, spot in enumerate(self._spots):
                if spot.ident == ident and spot._replace(**what) != spot:
                    self._spots[number] = spot._replace(**what)
                    self._changed()

    def forget(self, ident):
        """One's own goes; another's is not seen on this PC any more."""
        with self._lock:
            theirs = next((spot for spot in self._others() if spot.ident == ident), None)
            if theirs is not None:
                self._hidden[theirs.key] = None
                self._hidden = dict.fromkeys(list(self._hidden)[-HIDDEN_MAX:])
                self._theirs = None, []
                if self._chosen == ident:
                    self._chosen = self._followed = None
                self._changed()
                return
            left = [spot for spot in self._spots if spot.ident != ident]
            if len(left) == len(self._spots):
                return
            self._gone = dict.fromkeys(list(self._gone | {spot.key: None for spot in self._spots if spot.ident == ident and spot.key})[-HIDDEN_MAX:])
            self._spots = left
            if self._chosen == ident:
                self._chosen = None
            self._changed()

    # -- the keys --------------------------------------------------------------------------

    def _tell(self, words):
        self._note, self._noted = words, self._clock()

    def save(self, patient=False):
        """The player's key, or the overlay's button (`patient`): where one is now is saved, once the
        game says it."""
        self._ask(saving=True, patient=patient)

    def ask(self, patient=False):
        """Locate me, by the player's key or the overlay's button (`patient`: Alt and Shift are
        held then, and have to be let go of): where one is now, for the map and the way back."""
        self._ask(saving=False, patient=patient)

    def touched(self, saving) -> None:
        """The same two, by a button of the web panel: no key is held, and the game is brought to the front."""
        self._ask(saving, touched=True)

    def _ask(self, saving, patient=False, touched=False):
        with self._lock:
            if self._config.get("overlay.point", True) is False:
                self._tell(OFF)
                return
            if self.busy:
                if saving:  # the answer that is on its way is to be saved
                    self._until = self._clock() + BY_HAND_S
                return
            if saving and self._fresh and self._last is not None and self._flown <= STILL_KM and 0 <= self._clock() - self._heard_at < FRESH_S:
                self._fresh = False
                self._tell(self._keep(*self._last))
                return
            self.busy = True
            self._until = self._clock() + BY_HAND_S if saving else 0.0
            self._heard.clear()
            self._tell(LET_GO if patient else ASKING)
        threading.Thread(target=self._wait, args=({"released_s": LET_GO_S} if patient else {} if touched else {"fetch": False},), name="saved-spots", daemon=True).start()

    def _wait(self, how):
        try:
            why = self._locate(**how) or ("" if self._heard.wait(self.answer_s) else NO_ANSWER)
        except Exception as exc:  # whatever it was, the key has to work the next time
            log.error("the game could not be asked where one is: %s", type(exc).__name__)
            why = NO_ANSWER
        with self._lock:
            if self._note in (ASKING, LET_GO):  # else the reading came, and has told what became of it
                self._tell("" if why == NOT_IN_FRONT and not how.get("fetch", True) else why)
            if why in (NOT_IN_FRONT, BROUGHT):
                self._until = 0.0  # the game was not asked: no later reading is to be saved for it
            self.busy = False

    def _on_point(self, message):
        """The bus's thread: a `/showlocation`, by the key or typed."""
        reading = message.content or {}
        if reading.get(REPLAY_KEY) or reading.get("point") is None:
            return
        with self._lock:
            self._last = reading["at"], tuple(reading["point"])
            self._last_by = reading.get("heard", reading["at"]), reading.get("game") is True
            self._off = reading["at"] - self._last_by[0]
            planet = self._teach(*self._last)
            self._place(*self._last)
            self._fresh = self._clock() > self._until
            if self._clock() <= self._until:
                self._until = 0.0
                kept = self._keep(*self._last)
                self._tell(KEPT_EXACT.format(planet) if planet else kept)
            elif planet:
                self._tell(EXACT.format(planet))
            elif self.busy:
                where = self._where(*self._last)
                self._tell("" if self._chosen is not None and self._body else where)
        self._heard.set()

    def _teach(self, at, point) -> str:
        """A reading made standing at a place that the telemetry names says how its planet turns (the user of the web
        panel, 2026-12-31: "si voy de vez en cuando registrando localizaciones no se calibrara?"). Only where nobody
        knows it well, and when it is by the middle of that place in what does not turn: how far north, and how high.
        The name of the planet that was learnt, or ""."""
        self._taught = None
        (when, there), finder = self._stands, self._places()
        body = body_at(finder.atlas, point) if finder is not None else None
        if body is None or there is None or there.km is None or not any(there.km) or there.body != body.id or not 0 <= self._clock() - when <= TOLD_S:
            return ""
        turn = self._turns.of(body.id)
        if turn is not None and not turn.rough or any(place.kind in (LANDING_ZONE, "Station") and place.body == body.id and place.km == there.km for place in finder.atlas.places):
            return ""
        off = tuple((one - middle) / 1000 for one, middle in zip(point, body.centre))
        if abs(_north(off) - _north(there.km)) * body.radius > BY_IT_KM or abs(math.hypot(*off) - math.hypot(*there.km)) > LEVEL_KM:
            return ""
        if turn is not None and surface_km(finder.atlas, Spot(body.id, "", on_body(body, turn, point, at)), there) > ROUGH_KM:
            return ""  # what is roughly known says that it is another
        try:
            self._turns.learn(body.id, measure(body, point, at, there.km))
        except ValueError:
            return ""
        self._taught = at, point
        return body.name

    def _place(self, at, point):
        """Where that reading is, for the ship to go on from there."""
        finder = self._places()
        if finder is not None:
            self._turns.atlas(finder.atlas)
        body = body_at(finder.atlas, point) if finder is not None else None
        self._body, self._flown = body.id if body is not None else "", 0.0
        self._turn = self._turns.of(body.id) if body is not None else None
        self._km = on_body(body, self._turn, point, at) if body is not None else None
        self._heard_at, self._away = self._clock(), 0.0

    def _same_turn(self):
        """The turn of the planet may have been learnt, or put right, since the reading: where one is by
        now goes with it, as the saved spots do."""
        turn = self._turns.of(self._body) if self._body and self._last is not None else self._turn
        if turn == self._turn:
            return
        finder = self._places()
        body = finder.atlas.bodies.get(self._body) if finder is not None else None
        if body is None or not body.centre:
            return
        before, now = (on_body(body, one, self._last[1], self._last[0]) for one in (self._turn, turn))
        if before is not None and now is not None and self._km is not None:
            angle = math.atan2(now[1], now[0]) - math.atan2(before[1], before[0])
            x, y, z = self._km
            self._km = x * math.cos(angle) - y * math.sin(angle), x * math.sin(angle) + y * math.cos(angle), z
        else:
            self._km = now if self._flown <= STILL_KM else None  # what was flown before is not known where
        self._turn = turn

    def _on_frame(self, message):
        """The bus's thread, some twenty times a second: the ship has gone on with its nose there."""
        frame = message.content or {}
        if frame.get(REPLAY_KEY):
            return
        def part(of, *names):
            for name in names:
                of = of.get(name) if isinstance(of, dict) else None
            return of if isinstance(of, dict) else {}
        system = system_of(part(frame, "actor", "state", "location").get("hierarchy"))
        ship = part(frame, "vehicle", "state")
        dials = part(ship, "flight", "instruments")
        finder = self._places()
        there = finder.of_location(part(frame, "actor", "state", "location").get("hierarchy")) if finder is not None else None
        # A 0 is not sent by the game; what is there and is no figure is not known.
        nose, speed, climb = (figure(dials.get(key, 0.0)) if dials else None for key in ("heading", "speed", "vertical_speed_indicator"))
        with self._lock:
            now, before = self._clock(), self._framed
            self._framed, self._nose = now, nose
            self._stands = (now, there) if not dials or speed is not None and abs(speed) <= STOPPED_MS else (0.0, None)  # on foot too
            if system and system != self._system:
                if self._system:
                    self._last = self._km = None  # through a gate
                self._system = system
            if str(part(ship, "quantum_travel").get("state", "")).endswith("TRAVELING"):
                self._last = self._km = None  # a jump: with the overlay closed nobody else would see it
                return
            since = now - max(before or 0.0, self._heard_at)
            if not dials or since > GAP_S:
                self._away += max(0.0, since)
                return
            if not speed or climb is None or since <= 0:
                return
            km = math.sqrt(max(0.0, speed * speed - climb * climb)) * since / 1000
            self._same_turn()
            if self._km is not None and nose is not None:
                self._km = step(self._km, nose, km)
            self._flown += km

    def _where(self, at, point) -> str:
        """Where that reading is, in words."""
        finder = self._places()
        body = body_at(finder.atlas, point) if finder is not None else None
        if body is None:
            near = self._near(finder.atlas, point) if finder is not None else ""
            return f"You are {'' if FROM.match(near) else 'at '}{near}" if near else SPACE if finder is not None else ""
        turn = self._turns.of(body.id)
        km = on_body(body, turn, point, at)
        if km is None:
            return f"You are on {body.name}"
        name = name_of(finder.atlas, body.id, km, turn.rough)
        return f"You are {name}" if FROM.match(name) else f"You are at {name}"

    def _near(self, atlas, point) -> str:
        """The nearest thing of this system with a name, and how far: "" when nothing is near."""
        things = [(body.name, body.centre, "") for body in atlas.bodies.values() if body.system == self._system and body.centre]
        things += [(one.name, one.at, one.kind) for one in atlas.space if one.system == self._system]
        km, name, kind = min(((math.dist(point, at) / 1000, name, kind) for name, at, kind in things), default=(math.inf, "", ""))
        if kind in ("station", "jump") and km <= STATION_KM:
            return name
        return f"{far(km)} from {name}" if km <= THERE_KM else ""

    def _keep(self, at, point) -> str:
        """Save that reading; what to tell of it."""
        finder = self._places()
        if finder is None:
            return NO_ATLAS
        body = body_at(finder.atlas, point)
        ident = max((spot.ident for spot in self._spots), default=0) + 1
        if body is None:
            if not self._system:
                return NOT_THERE
            return self._add(Saved(ident, (self._near(finder.atlas, point) or f"Spot {ident}")[:NAME_MAX], self._system, f"{self._system.capitalize()} system", at, point))
        turn = self._turns.of(body.id)
        km = on_body(body, turn, point, at)
        name = f"Spot {ident}" if km is None else name_of(finder.atlas, body.id, km, turn.rough)[:NAME_MAX]
        return self._add(Saved(ident, name, body.id, body.name, at, point))

    def _moment(self, spot) -> float:
        """When it was read, by the clock of the last reading. A spot of before v0.2.11 has the time of
        this PC, and what that clock is off now is the best that is known of what it was then."""
        return spot.at if spot.game else spot.at + self._off

    def _add(self, spot) -> str:
        self._spots.append(spot._replace(game=self._last_by[1]))
        self._chosen, self._followed = spot.ident, None  # who saves a spot means to come back to it
        kept = self._changed() or self._never_kept
        return f"Saved, you go back to it: {spot.name}" if kept else f"Saved until the app closes: {spot.name}"

    # -- for the overlay -------------------------------------------------------------------

    def line(self, body="", jump=False) -> "Line | None":
        """What there is to say now, or None. `body` is the planet that the telemetry says, ""
        for none, and `jump` whether one is under way: the last reading holds until then, for
        the line says how old it is."""
        with self._lock:
            if jump:
                self._last = self._km = None
            if self.note:
                return Line(self.note, "", "", "note")
            return self.way(body)

    @property
    def note(self) -> str:
        """What a key or a button did, for some seconds; "" then."""
        with self._lock:
            return self._note if self._note and (self.busy or 0 <= self._clock() - self._noted < NOTE_S) else ""

    def way(self, body="") -> "Line | None":
        """The way back to the spot that was chosen, or None."""
        with self._lock:
            now, spot = self._clock(), self.chosen
            if spot is None:
                return None
            self._same_turn()
            last, by_now, nose, flown = self._last, self._km if self._body == spot.body else None, self._nose, self._flown
            sure = self._away + now - max(self._framed or 0.0, self._heard_at) < AWAY_S
        if spot.planet.endswith(" system") and spot.body == spot.planet.removesuffix(" system").lower():
            return self._through_space(spot, last, now, sure)
        if body and body != spot.body:
            return Line(spot.name, "", f"is on {spot.planet}", "wait")
        finder = self._places()
        planet = finder.atlas.bodies.get(spot.body) if finder is not None else None
        if last is not None and planet is not None and planet.centre and body_at(finder.atlas, last[1]) == planet:
            known = self._turns.of(spot.body)
            if known is None and spot.km is not None:
                return Line(f"{spot.name}, {spot.planet}", "", f"nobody knows how {spot.planet} turns", "wait")
            turn = known or SOME_TURN
            here, back = by_now or on_body(planet, turn, last[1], last[0]), spot.km or on_body(planet, turn, spot.point, self._moment(spot))
            if here is not None and back is not None:
                km = surface_km(finder.atlas, Spot(spot.body, "", here), Spot(spot.body, "", back))
                if km is not None and km < HERE_KM and sure and (by_now is not None or flown <= STILL_KM):
                    return Line(spot.name, "", "HERE", "here")
                if km is not None and by_now is not None and nose is not None and sure:
                    off = round(((compass(here, back) - nose + 180) % 360 - 180) / 2) * 2  # by two degrees: it is not drawn for less
                    off = None if km < NEAR_KM else 0 if abs(off) < STRAIGHT else off
                    ask = f" \u00b7 {words(self._config.get('keys.locate', '')) or '/showlocation'}" if flown > FLOWN_KM else ""
                    return Line(spot.name, f"{abs(off)}\u00b0" if off else "", f"{'~' * (flown > STILL_KM)}{far(km)}{ask}", "way", off)
                if km is not None:
                    by_compass = f"HEADING {round(compass(here, back)) % 360:03d}\u00b0" if known is not None and sure and km >= NEAR_KM else ""
                    return Line(spot.name, by_compass, f"{'~' * (by_now is not None and flown > STILL_KM)}{far(km)} \u00b7 {_since(now - self._last_by[0])}", "way")
        key = words(self._config.get("keys.locate", ""))
        return Line(f"{spot.name}, {spot.planet}", "", f"press {key}" if key else "type /showlocation", "wait")

    def route(self) -> "Route | None":
        """To the chosen spot from afar: many places have no jump point (the user, 2026-12-31: "hay que dar instrucciones
        de donde se salta y luego las direcciones volando manual"). None when the game's files do not say who has one."""
        spot, finder = self.chosen, self._places()
        planet = finder.atlas.bodies.get(spot.body) if spot is not None and finder is not None else None
        turn = self._turns.of(spot.body) if planet is not None else None
        asked = spot, finder, turn
        if self._routed[0] != asked:
            self._routed = asked, self._work_out(finder.atlas, planet, spot, turn) if planet is not None else None
        return self._routed[1]

    @staticmethod
    def _work_out(atlas, planet, spot, turn) -> "Route | None":
        km = spot.km or on_body(planet, turn, spot.point, spot.at)
        if km is None:
            return None
        there = Spot(spot.body, "", km)
        away = [(gap, place) for gap, place in ((surface_km(atlas, there, place), place) for place in atlas.places if place.body == spot.body and any(place.km) and atlas.jump(place)) if gap is not None]
        gap, place = min(away, key=lambda one: one[0], default=(None, None))
        if place is None:
            return None
        return Route(place.name, gap, None if gap < NEAR_KM else round(compass(place.km, km)) % 360, gap < NEAR_KM)

    def _through_space(self, spot, last, now, sure) -> Line:
        """The way to a spot in space: how far, and no arrow, for there the telemetry's heading stays still."""
        if self._system and self._system != spot.body:
            return Line(spot.name, "", f"is in the {spot.planet}", "wait")
        if last is None:
            key = words(self._config.get("keys.locate", ""))
            return Line(f"{spot.name}, {spot.planet}", "", f"press {key}" if key else "type /showlocation", "wait")
        km = math.dist(last[1], spot.point) / 1000
        if km < HERE_KM and sure and self._flown <= STILL_KM:
            return Line(spot.name, "", "HERE", "here")
        return Line(spot.name, "", f"{far(km)} \u00b7 {_since(now - self._last_by[0])}", "way")

    def far_chosen(self) -> "float | None":
        """How many km there are from where one is by now to the chosen spot; None from another planet, or when it is not known."""
        spot = self.chosen
        if spot is None:
            return None
        if spot.km is None:
            return self.distances().get(spot.ident)
        with self._lock:
            self._same_turn()
            last, by_now, on = self._last, self._km, self._body
        finder = self._places()
        planet = finder.atlas.bodies.get(on) if finder is not None and last is not None and on == spot.body else None
        here = (by_now or on_body(planet, self._turns.of(on), last[1], last[0])) if planet is not None else None
        return surface_km(finder.atlas, Spot(on, "", here), Spot(on, "", spot.km)) if here is not None else None

    def distances(self) -> dict:
        """{number: km} from where one is by now to each spot of the same planet, or of the same system in space.
        It takes no known turn, as the way back."""
        with self._lock:
            self._same_turn()
            last, by_now, on, system, spots = self._last, self._km, self._body, self._system, list(self._spots)
        finder = self._places()
        if last is None or finder is None:
            return {}
        out, planet = {}, finder.atlas.bodies.get(on)
        turn = self._turns.of(on) or SOME_TURN if planet is not None else None
        here = (by_now or on_body(planet, turn, last[1], last[0])) if planet is not None else None
        for spot in spots:
            if planet is not None and spot.body == on:
                km = surface_km(finder.atlas, Spot(on, "", here), Spot(on, "", on_body(planet, turn, spot.point, spot.at)))
            else:
                km = math.dist(last[1], spot.point) / 1000 if planet is None and spot.body == system else None
            if km is not None:
                out[spot.ident] = km
        return out

    def far_places(self, body) -> dict:
        """{number of the place in the atlas: km} from where one is by now to the ones of that planet; none from another,
        nor where nobody knows how it turns."""
        with self._lock:
            self._same_turn()
            last, by_now, on = self._last, self._km, self._body
        finder = self._places()
        planet = finder.atlas.bodies.get(on) if finder is not None and last is not None and on == body else None
        here = (by_now or on_body(planet, self._turns.of(on), last[1], last[0])) if planet is not None else None
        if here is None:
            return {}
        gaps = ((number, surface_km(finder.atlas, Spot(on, "", here), place)) for number, place in enumerate(finder.atlas.places) if place.body == on and any(place.km))
        return {number: km for number, km in gaps if km is not None}

    # -- a planet whose turn is not known: the player says where the last reading was made --------

    def untold(self, near="") -> "tuple | None":
        """(the planet's name, ((number of the place in the atlas, its name), ...), whether it is roughly known) when
        nobody knows well how the planet of the last reading turns: the places where it may have been made, for how far
        north one is does not turn. The one that the telemetry names, `near`, goes first. With a rough turn, only the
        ones near the reading, the nearest first; and so just after a reading that made it exact by itself, for it may
        have taken one place for another. None when there is nothing to ask."""
        with self._lock:
            last, on, taught = self._last, self._body, self._taught
        finder = self._places()
        planet = finder.atlas.bodies.get(on) if finder is not None and last is not None else None
        turn = self._turns.of(on)
        if planet is None or turn is not None and not turn.rough and taught != last:
            return None
        asked = last, on, near, finder, turn
        if self._asked[0] == asked:
            return self._asked[1]
        here = Spot(on, "", on_body(planet, turn, last[1], last[0])) if turn is not None else None
        north = _north(tuple((there - middle) / 1000 for there, middle in zip(last[1], planet.centre)))
        places = finder.atlas.places
        times = Counter(place.name for place in places if place.body == on)
        fits = []
        for number, place in enumerate(places):
            if place.body != on or not any(place.km) or times[place.name] >= ANYWHERE or abs(math.hypot(*place.km) - planet.radius) > GROUND_KM:
                continue
            try:
                measure(planet, last[1], last[0], place.km)
            except ValueError:
                continue
            gap = abs(_north(place.km) - north)
            if here is not None:
                gap = surface_km(finder.atlas, here, place)
                if gap > ROUGH_KM or place.kind == LANDING_ZONE:  # one so wide would teach nothing better
                    continue
            fits.append((place.name != near, gap, number, place.name))
        found = tuple((number, name) for _near, _gap, number, name in sorted(fits)[:PLACES_MOST])
        self._asked = asked, (planet.name, found, "" if turn is None else "rough" if turn.rough else "taught") if found or here is None else None
        return self._asked[1]

    def i_am_at(self, number) -> str:
        """The last reading was made at that place of the atlas: from then on there is an arrow on that planet. "" or why not."""
        with self._lock:
            last, on = self._last, self._body
        finder = self._places()
        places = finder.atlas.places if finder is not None else ()
        if last is None or type(number) is not int or not 0 <= number < len(places) or places[number].body != on:
            return NOT_ANY
        place = places[number]
        try:
            turn = measure(finder.atlas.bodies[on], last[1], last[0], place.km)
        except ValueError as why:
            return str(why)
        self._turns.learn(on, turn._replace(rough=place.kind == LANDING_ZONE))
        with self._lock:
            self._taught = None
            self._tell(ARROW)
        return ""

    def in_space(self, system) -> tuple:
        """((spot, metres from the star), ...) of a system, the newest first."""
        return tuple((spot, spot.point) for spot in self.all if system and spot.body == system)

    def marks(self, atlas) -> tuple:
        """((spot, where it is), ...), the newest first: of the planets whose turn is known."""
        self._turns.atlas(atlas)
        out = []
        with self._lock:
            spots = self.all + ([self._aim] if self._chosen == AIM else [])
        for spot in spots:
            body = atlas.bodies.get(spot.body)
            km = spot.km or on_body(body, self._turns.of(spot.body), spot.point, self._moment(spot)) if body is not None and body.centre else None
            if km is not None:
                out.append((spot, Spot(spot.body, spot.name, km)))
        return tuple(out)
