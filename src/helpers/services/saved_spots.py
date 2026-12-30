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

They are the player's own: nothing of them goes to the group nor to the log.
"""

import json
import logging
import math
import os
import re
import shutil
import threading
import time
from pathlib import Path
from typing import NamedTuple

from ..atlas.spots import Spot, far, surface_km
from ..atlas.turn import Turn, body_at, on_body
from ..atlas.way import compass, step
from ..core.channels import FRAME_CHANNEL, POINT_CHANNEL
from ..core.hotkeys import words
from ..overlay.state import figure, system_of
from ..overlay.whereabouts import STATION_KM, name_of
from .capture import REPLAY_KEY
from .locate import NOT_IN_FRONT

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
LET_GO_S = 10.0    # what the overlay's button gives to let go of the keys that hold it
SOME_TURN = Turn(0.0, 0.0)  # for two readings of a planet whose angle nobody knows

FROM = re.compile(r"(near|about) |\d[\d.,]* k?m from ")  # names that are no place: "2.7 km from Last Landings"
ASKING = "Asking the game\u2026"
OFF = "Off in SETTINGS: Find me with /showlocation"
NO_ANSWER = "No answer: type /showlocation"
LET_GO = "Let go of Alt and Shift"
SPACE = "You are in space, far from everything"
NOT_THERE = "Not saved: only on a planet or a moon"
NO_ATLAS = "Not saved: the game's places are not read yet"


class Saved(NamedTuple):
    """A spot: its number and name, the planet by the atlas's id and as it is called (in space, the
    system, "nyx" and "Nyx system"), and the reading: unix seconds, and metres from the star."""

    ident: int
    name: str
    body: str
    planet: str
    at: float
    point: tuple


class Line(NamedTuple):
    """What the overlay says of the way back: a name, how much to turn or else the heading, and
    how far; `tone` is "way", "here", "wait" (there is no reading that serves) or "note" (what a
    key did); `turn`, for the arrow, in degrees to the right, under 0 to the left, or None."""

    name: str
    middle: str
    right: str
    tone: str
    turn: int | None = None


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
        return Saved(int(one["ident"]), one["name"][:NAME_MAX], one["body"], one["planet"], at, point)
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


class SavedSpots:
    """`places` gives the finder of the game's places, or None; `turns` are the planets'
    (helpers.atlas.turn.Turns); `locate` writes the words in the game's chat and says "" or
    why not. The window's thread calls it, the bus's brings the readings and one of its own waits
    for the game."""

    def __init__(self, bus, config, places, turns, locate, file=None, clock=time.time):
        self._bus, self._config, self._places, self._turns, self._locate, self._clock = bus, config, places, turns, locate, clock
        self._file = Path(file) if file is not None else None
        self._never_kept = file is None  # nobody asked for a file: the tests
        self._lock = threading.RLock()
        self._spots, self._chosen = [], None
        self._last = None                # (unix seconds, point) of the last reading
        self._body, self._km = "", None  # where one is by now: the planet, and the km on it while its turn is known
        self._turn = None                # the turn of the planet that this was worked out with
        self._flown = 0.0                # how much of it has gone by itself
        self._heard_at, self._away = 0.0, 0.0  # when the reading came, and how long without a frame of one's ship since
        self._system = ""                # the one that the telemetry said last: in each the same figures are another place
        self._nose, self._framed = None, None  # the ship's heading, and when the last frame came
        self._fresh = False              # the last reading was asked to know where one is, and has not been saved
        self._until = 0.0                # a reading that comes before then is to be saved
        self._note, self._noted = "", 0.0
        self._heard = threading.Event()
        self._subscriptions = []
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
            new.write_text(json.dumps({"chosen": self._chosen, "spots": [spot._asdict() for spot in self._spots]}), encoding="utf-8")
            os.replace(new, self._file)
        except OSError as exc:
            log.warning("the saved spots could not be written: %s", exc.strerror)
            return False
        return True

    # -- what there is ---------------------------------------------------------------------

    @property
    def all(self) -> list:
        """The spots, the newest first."""
        with self._lock:
            return self._spots[::-1]

    @property
    def chosen(self) -> "Saved | None":
        """The one to go back to, or None."""
        with self._lock:
            return next((spot for spot in self._spots if spot.ident == self._chosen), None)

    def go(self, ident):
        """Back to that one."""
        with self._lock:
            if any(spot.ident == ident for spot in self._spots):
                self._tell("")  # the way, at once
                if ident != self._chosen:
                    self._chosen = ident
                    self._changed()

    def halt(self):
        """To none."""
        with self._lock:
            if self._chosen is not None:
                self._chosen = None
                self._changed()

    def rename(self, ident, name):
        name = " ".join(str(name).split())[:NAME_MAX]
        with self._lock:
            for number, spot in enumerate(self._spots):
                if name and spot.ident == ident and spot.name != name:
                    self._spots[number] = spot._replace(name=name)
                    self._changed()

    def forget(self, ident):
        with self._lock:
            left = [spot for spot in self._spots if spot.ident != ident]
            if len(left) == len(self._spots):
                return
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

    def _ask(self, saving, patient=False):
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
        threading.Thread(target=self._wait, args=({"released_s": LET_GO_S} if patient else {"fetch": False},), name="saved-spots", daemon=True).start()

    def _wait(self, how):
        try:
            why = self._locate(**how) or ("" if self._heard.wait(self.answer_s) else NO_ANSWER)
        except Exception as exc:  # whatever it was, the key has to work the next time
            log.error("the game could not be asked where one is: %s", type(exc).__name__)
            why = NO_ANSWER
        with self._lock:
            if self._note in (ASKING, LET_GO):  # else the reading came, and has told what became of it
                self._tell("" if why == NOT_IN_FRONT and not how.get("fetch", True) else why)
            if why == NOT_IN_FRONT:
                self._until = 0.0  # the key was for another program: no later reading is to be saved for it
            self.busy = False

    def _on_point(self, message):
        """The bus's thread: a `/showlocation`, by the key or typed."""
        reading = message.content or {}
        if reading.get(REPLAY_KEY) or reading.get("point") is None:
            return
        with self._lock:
            self._last = reading["at"], tuple(reading["point"])
            self._place(*self._last)
            self._fresh = self._clock() > self._until
            if self._clock() <= self._until:
                self._until = 0.0
                self._tell(self._keep(*self._last))
            elif self.busy:
                where = self._where(*self._last)
                self._tell("" if self._chosen is not None and self._body else where)
        self._heard.set()

    def _place(self, at, point):
        """Where that reading is, for the ship to go on from there."""
        finder = self._places()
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
        # A 0 is not sent by the game; what is there and is no figure is not known.
        nose, speed, climb = (figure(dials.get(key, 0.0)) if dials else None for key in ("heading", "speed", "vertical_speed_indicator"))
        with self._lock:
            now, before = self._clock(), self._framed
            self._framed, self._nose = now, nose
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

    def _add(self, spot) -> str:
        self._spots.append(spot)
        self._chosen = spot.ident  # who saves a spot means to come back to it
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
            now, spot = self._clock(), self.chosen
            if self._note and (self.busy or 0 <= now - self._noted < NOTE_S):
                return Line(self._note, "", "", "note")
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
            turn = known or SOME_TURN
            here, back = by_now or on_body(planet, turn, last[1], last[0]), on_body(planet, turn, spot.point, spot.at)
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
                    return Line(spot.name, by_compass, f"{'~' * (by_now is not None and flown > STILL_KM)}{far(km)} \u00b7 {_since(now - last[0])}", "way")
        key = words(self._config.get("keys.locate", ""))
        return Line(f"{spot.name}, {spot.planet}", "", f"press {key}" if key else "type /showlocation", "wait")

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
        return Line(spot.name, "", f"{far(km)} \u00b7 {_since(now - last[0])}", "way")

    def in_space(self, system) -> tuple:
        """((spot, metres from the star), ...) of a system, the newest first."""
        return tuple((spot, spot.point) for spot in self.all if system and spot.body == system)

    def marks(self, atlas) -> tuple:
        """((spot, where it is), ...), the newest first: of the planets whose turn is known."""
        out = []
        for spot in self.all:
            body = atlas.bodies.get(spot.body)
            km = on_body(body, self._turns.of(spot.body), spot.point, spot.at) if body is not None and body.centre else None
            if km is not None:
                out.append((spot, Spot(spot.body, spot.name, km)))
        return tuple(out)
