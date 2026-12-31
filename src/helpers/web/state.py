"""What the web panel shows, out of one telemetry frame (helpers.web.state).

PageState turns the frames that FRAME_CHANNEL carries — dicts as MessageToDict
writes them, with proto field names preserved, enums as their names, and zeros,
falses and empty texts left out — into the few values the page shows: the ship
or the foot, the warnings, the mission. Warnings holds the timing of RADR and
of MISL between looks. None always means "not known".

The rules are the game's own, as the overlay's tracker works them out: in a
message that is there, a value left out is a zero or a false (proto3 omits
them); a message left out is not known. A part of the frame that stops coming
(vehicle, actor, weapons) goes 3 s after its last one, and the rest stays. The
game's no-data marker (3.4e38), NaN, Infinity and anything that is no figure
are not figures: they say nothing. Never to the page: the balance, the
player's name, the passphrase.

The bus calls heard() and status(); the panel's thread calls shown(). One lock
makes them safe together. Nothing here touches the game, the window or the
disk.
"""

import threading
import time

from ..atlas.drawings import ship_of
from ..overlay.state import GAME_PHASES, MODES, MissionCache, figure, ship_name
from ..services.capture import REPLAY_KEY

STALE_S = 3.0  # a figure older than this is gone; the plan allows no figure older than 3 s
SLOW_S = 1.0   # the game's own figures (frames a second, ping) change at each frame, and nobody reads so fast

ANN = "ANNUNCIATOR_STATE_"
RADR_MAJOR = (ANN + "MAJOR_ON", ANN + "MAJOR_FLASHING")
MISL_MISSILE = ANN + "MAJOR_FLASHING"  # the only one that says a missile is coming
MISL_LOCKED = (ANN + "MAJOR_ON", ANN + "MINOR_ON", ANN + "MINOR_FLASHING")  # LOCKED takes the minors too

LOCO_ON_FOOT = "ACTOR_LOCOMOTION_STATE_ON_FOOT"
LOCO_EVA = "ACTOR_LOCOMOTION_STATE_EVA"
LOCO_SEATED = "ACTOR_LOCOMOTION_STATE_SEATED"  # in somebody else's ship: no vehicle of its own

QT_ALIGNING = "QUANTUM_TRAVEL_STATE_ALIGNING"
QT_TRAVELING = "QUANTUM_TRAVEL_STATE_TRAVELING"

GEAR_PREFIX = "VEHICLE_COMPONENT_DEPLOYMENT_STATE_"
GEAR_MOVING = ("DEPLOYING", "RETRACTING")  # in or out: neither in nor out yet

TARGETED_AFTER_S = 0.25  # RADR major for this long, then TARGETED
TARGETED_FULL_S = 2.0    # ... and the whole window for this long after that
TARGETED_BACK_S = 10.0   # RADR gone this long, then TARGETED takes the whole window again


def _hundred(fraction):
    """A 0-to-1 figure as a whole number from 0 to 100: 0.999 is 99, not 100;
    what is alive never says 0 (0.004 is 1); over the limit or under it is the
    limit. None when the figure is not one."""
    if fraction is None:
        return None
    scaled = min(100.0, max(0.0, fraction * 100.0))
    whole = int(scaled + 0.001)  # 0.57 * 100 is 56.99999999999999
    if whole == 0 and fraction > 0:
        whole = 1
    return whole


def _whole_in(message, key):
    """A whole figure of a message that is there: 0 when the key is left out
    (proto3 omits it), None when the message is not there or it is no figure."""
    if not isinstance(message, dict):
        return None
    value = message.get(key)
    if value is None:
        return 0
    number = figure(value)
    return None if number is None else int(number)


def _round_in(message, key):
    """A rounded figure of a message that is there: 0 when the key is left out,
    None when the message is not there or it is no figure. Rounded, not cut:
    -38.6 is -39, not -38."""
    if not isinstance(message, dict):
        return None
    value = message.get(key)
    if value is None:
        return 0
    number = figure(value)
    return None if number is None else round(number)


HIGHEST_M = 1e6  # over a planet: farther, the radar says how far something is that nobody is flying to


GROUND_M = 500.0  # the radar measures the ground so far down; from there up the game gives it the height over the sea
SAME_M = 60.0     # that is told by both being nearly the same (seven recordings of the user's, November and December 2026)


def _height(instruments):
    """(the metres, whether they are over the sea and not over the ground), or (None, False) in space: near Wala the radar
    said 96,915,825 km (the user's panel, 2026-12-31)."""
    radar, sea = _reading(instruments, "radar_altitude"), figure(instruments.get("altitude"))
    radar = radar if radar is not None and radar < HIGHEST_M else None
    sea = sea if sea is not None and sea < HIGHEST_M else None
    if radar is None:
        return sea, sea is not None
    return radar, radar > GROUND_M and sea is not None and abs(sea - radar) < SAME_M


def _reading(message, key):
    """A key of a message that is there: the figure, 0 when proto3 leaves it
    out, None when what comes is no figure (helpers.overlay.state's own rule)."""
    value = message.get(key)
    return 0 if value is None else figure(value)


def _count(value):
    """The game's whole counts (objectives done and total): 0 when none or no figure."""
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _gauge(vitals, key):
    """(the current, the maximum) of a vitals gauge, each a figure or None: a
    gauge that the game did not send is unknown, and not a zero. A gauge that
    is there without `current` says 0 (a pilot who is down), not unknown."""
    gauge = (vitals or {}).get(key)
    if not isinstance(gauge, dict):
        return None, None
    current = gauge.get("current")
    return (0.0 if current is None else figure(current)), figure(gauge.get("max"))


def _place_of(part):
    """The place of the actor sub-frame: the last of location.hierarchy with a
    display_name, "" when there is none."""
    state = part.get("state")
    location = state.get("location") if isinstance(state, dict) else None
    hierarchy = location.get("hierarchy") if isinstance(location, dict) else None
    for level in reversed(hierarchy or []):
        if isinstance(level, dict):
            name = (level.get("display_name") or "").strip()
            if name:
                return name
    return ""


def _counter(weapons, kind):
    """How many countermeasures of one kind the ship carries: 0 when it carries
    none, and None never — a weapons message that is there says its numbers."""
    total = 0
    items = weapons.get("countermeasures") if isinstance(weapons, dict) else None
    for item in items or []:
        if isinstance(item, dict) and item.get("type") == "COUNTERMEASURE_TYPE_" + kind:
            amount = figure(item.get("amount"))
            if amount is not None:
                total += int(amount)
    return total


def _gear_word(flight_state, part):
    """The deployment word of a part ("DEPLOYED", "DEPLOYING", ...), "" when the
    game says nothing of it."""
    state = flight_state.get(part)
    if isinstance(state, str) and state.startswith(GEAR_PREFIX):
        return state[len(GEAR_PREFIX):]
    return ""


def _flag(message, key):
    """A true or false of a message that is there: left out is false (proto3);
    a message left out is not known (None)."""
    return None if not isinstance(message, dict) else bool(message.get(key))


def _active(flight, name):
    """Whether one IFCS setting is active: None when its message is not there."""
    settings = flight.get("settings")
    message = settings.get(name) if isinstance(settings, dict) else None
    return None if not isinstance(message, dict) else bool(message.get("active"))


def _title(text):
    """A contract's title to compare: the log's may have the reputation beside it, in brackets."""
    return " ".join(text.split("[")[0].casefold().split())


def _other(contract):
    """One that is not tracked: what comes next in it, and how much is done."""
    needed = [one for one in contract["objectives"] if not one["optional"]]
    comes = next((one["text"] for one in needed if one["state"] == "pending"), "")
    return {"title": contract["title"], "objective": comes, "done": sum(one["state"] in ("done", "passed") for one in needed), "total": len(needed)}


class Warnings:
    """The warnings of the whole window, from the annunciators of one frame.

    TARGETED: RADR major for a quarter of a second takes the window again in
    amber for 2 s, then it is only the frame; RADR was red in 63 % of the one
    recorded fight, so it takes the whole window again only after 10 s without
    it. LOCKED: MISL on in any other way, red and steady — the minors too, for
    the overlay warns of them today and no warning must be lost. MISSILE: MISL
    major and blinking, at once. MISL goes before RADR. None means "not known":
    no annunciators say nothing.
    """

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._episode = None    # when the current RADR major episode began
        self._shown_at = None   # when TARGETED first showed in this episode
        self._full_ok = False   # whether this episode may take the whole window
        self._last_on = None    # when RADR was last major

    def look(self, annunciators):
        """{"name": "" | "targeted" | "locked" | "missile", "full": bool} for now."""
        now = self._clock()
        ann = annunciators if isinstance(annunciators, dict) else {}
        radr, misl = ann.get("radr") or "", ann.get("misl") or ""
        if misl == MISL_MISSILE:
            return {"name": "missile", "full": True}
        if misl in MISL_LOCKED:
            return {"name": "locked", "full": True}
        if radr not in RADR_MAJOR:
            self._episode = None
            self._shown_at = None
            return {"name": "", "full": False}
        if self._episode is None:  # a new episode of RADR major
            self._episode = now
            self._shown_at = None
            self._full_ok = self._last_on is None or now - self._last_on >= TARGETED_BACK_S
        self._last_on = now
        if now - self._episode < TARGETED_AFTER_S:
            return {"name": "", "full": False}
        if self._shown_at is None:
            self._shown_at = now
        return {"name": "targeted", "full": self._full_ok and now - self._shown_at < TARGETED_FULL_S}


class PageState:
    """What the page shows, out of the frames heard and the statuses kept.

    The bus calls heard(frame) and status(content); the panel's thread calls
    shown(buttons) for the dict of the plan. shown() is a pure reading of what
    was heard (the warnings' own timing aside): the same frames and the same
    clock give the same dict, so the panel sends a state only when it changed.
    """

    def __init__(self, clock=time.monotonic, atlas=lambda: None, log=lambda: None):
        self._clock = clock
        self._atlas = atlas  # gives the atlas of the game in use, or None: the page's drawings are of it
        self._log = log      # gives what only the Game.log says (GameLogService.seen), or None
        self._lock = threading.Lock()
        self._warnings = Warnings(clock)
        self._cache = MissionCache()  # the revision-gated cache of the tracked contract
        self._details = None          # the last contract details heard, with their revision
        self._revision = None         # the revision those details belong to
        self._parts = {}              # "vehicle", "actor", "weapons" -> (content, when last heard)
        self._game, self._game_at = None, None  # the game's own part, once every SLOW_S
        self._frame_at = None         # when the last whole frame was heard
        self._replay = False          # the last frame carries a capture's mark
        self._vehicle_in_frame = False  # the last frame brought a vehicle of its own
        self._phase = "game"          # the last game phase heard (helpers.overlay.state's words)
        self._status = None           # the last STATUS_CHANNEL content
        self._passphrase = False      # the game asked for its passphrase at least once

    # -- what the bus says ---------------------------------------------------------

    def heard(self, frame):
        """One frame from FRAME_CHANNEL. A part that is not in the frame keeps
        its last content for 3 s; the game phase, the replay mark and whether
        the frame brought a vehicle are the last frame's own."""
        if not isinstance(frame, dict):
            return
        now = self._clock()
        with self._lock:
            self._frame_at = now
            self._replay = bool(frame.get(REPLAY_KEY))
            self._vehicle_in_frame = "vehicle" in frame
            game = frame.get("game")
            if isinstance(game, dict) and (self._game_at is None or now - self._game_at >= SLOW_S):
                self._game, self._game_at = game, now
            phase = GAME_PHASES.get((game or {}).get("state")) if isinstance(game, dict) else None
            if phase is not None:  # a frame without a state keeps the last phase
                self._phase = phase
            for name in ("vehicle", "actor", "weapons"):
                part = frame.get(name)
                if isinstance(part, dict):
                    self._parts[name] = (part, now)
            self._heard_mission(frame)

    def status(self, content):
        """What STATUS_CHANNEL carries: the telemetry connection's state. The
        game that asks for its passphrase is remembered until it connects."""
        content = content if isinstance(content, dict) else {}
        with self._lock:
            self._status = content
            state = content.get("state")
            if state == "error" and content.get("code") == "UNAUTHENTICATED":
                self._passphrase = True
            elif state == "connected":
                self._passphrase = False

    def _heard_mission(self, frame):
        """The tracked contract, revision-gated as the overlay's MissionCache
        is: the game sends the details only when the revision changes, so a
        frame without them keeps the last details only while the revision is
        the same, and a frame without the contract ends the mission."""
        actor = frame.get("actor")
        if not isinstance(actor, dict) or "state" not in actor:
            return  # unknown, not "contract ended" (review item 30, as MissionCache)
        tracked = (actor.get("state") or {}).get("tracked_contract")
        if tracked is None:
            self._cache.mission = None
            self._cache.ends = None
            self._details = None
            self._revision = None
            return
        if tracked.get("details") is not None:
            self._revision = tracked.get("revision")
            self._details = tracked.get("details")
            self._cache.update(frame)
        elif tracked.get("revision") != self._revision:
            self._cache.mission = None
            self._cache.ends = None
            self._details = None

    # -- what the panel reads ------------------------------------------------------

    def shown(self, buttons):
        """The dict of the plan, whole: link, replay, buttons, where, place,
        ship, foot, warning and mission. None always means "not known"."""
        with self._lock:
            now = self._clock()
            fresh = self._frame_at is not None and now - self._frame_at <= STALE_S
            shows = fresh and (self._status or {}).get("state") != "error"
            link = self._link(fresh)
            ship = foot = None
            where = ""
            if shows and self._phase == "game":
                actor = self._parts.get("actor")
                loco = ""
                if actor is not None and now - actor[1] <= STALE_S:
                    loco = (actor[0].get("state") or {}).get("locomotion") or ""
                on_foot = loco in (LOCO_ON_FOOT, LOCO_EVA)
                seated = loco == LOCO_SEATED
                vehicle = self._parts.get("vehicle")
                has_vehicle = vehicle is not None and now - vehicle[1] <= STALE_S
                if has_vehicle and not (on_foot and not self._vehicle_in_frame):
                    ship = self._ship(vehicle[0], self._fresh_weapons(now))
                    where = "ship"
                elif on_foot:
                    foot = self._foot(actor[0])
                    where = "foot"
                elif seated:
                    # in somebody else's ship: no vehicle of its own, so the foot,
                    # with seated true — today it would be nobody
                    foot = self._foot(actor[0], seated=True)
                    where = "foot"
            place = ""
            if shows and where:
                actor = self._parts.get("actor")
                if actor is not None and now - actor[1] <= STALE_S:
                    place = _place_of(actor[0])
            ann = None
            if shows and ship is not None:
                vehicle = self._parts.get("vehicle")
                if vehicle is not None:
                    state = vehicle[0].get("state")
                    ann = state.get("annunciators") if isinstance(state, dict) else None
            return {"link": link, "replay": self._replay,
                    "buttons": bool(buttons) and not self._replay and shows,
                    "where": where, "place": place, "ship": ship, "foot": foot,
                    "warning": self._warnings.look(ann),
                    **self._from_the_log(foot, self._mission() if shows else None, shows and where),
                    "art": self.art(ship)}

    def parts(self):
        """The parts of the frame that are fresh, as they came, for whoever shows more of them
        (helpers.web.instruments): "vehicle", "actor", "weapons" and "game", those that there are."""
        with self._lock:
            now = self._clock()
            if self._frame_at is None or now - self._frame_at > STALE_S or (self._status or {}).get("state") == "error":
                return {}
            fresh = {name: part for name, (part, at) in self._parts.items() if now - at <= STALE_S}
            return {**fresh, "game": self._game} if self._game is not None else fresh

    def _from_the_log(self, foot, mission, shows):
        """The mission with all its objectives, the other contracts and the one that has just ended;
        and the helmet, on `foot`. Of a capture that is played, what the log said then (AppServices)."""
        log = self._log() if shows else None
        contracts = list(log["active"]) if log else []
        if foot is not None:
            foot["helmet"] = log["helmet"] if log else None
        if mission is not None:
            ident, title = self._details.get("contract_id"), _title(mission["title"])
            found = next((one for one in contracts if ident and one["contract"] == ident), None) or next(
                (one for one in reversed(contracts) if _title(one["title"]) == title), None)
            mission["objectives"] = found["objectives"] if found else []
            contracts = [one for one in contracts if one is not found]
        return {"mission": mission, "others": [_other(one) for one in reversed(contracts)], "ended": log["ended"] if log else None}

    def art(self, ship):
        """Which game the drawings are of, and the one of the ship: "" when it has none."""
        atlas = self._atlas()
        return None if atlas is None else {"build": atlas.build, "ship": ship_of(atlas, ship["class"]) if ship else ""}

    def _link(self, fresh):
        """live with a frame now; passphrase when the game asks for it; waiting
        when frames came and are not here now; no_game otherwise."""
        status = self._status or {}
        state = status.get("state")
        if state == "error":
            return "passphrase" if status.get("code") == "UNAUTHENTICATED" else "no_game"
        if fresh:
            return "live"
        if state == "connected":
            return "waiting"
        if state == "connecting":
            return "passphrase" if self._passphrase else "no_game"
        if state == "stopped":
            return "no_game"
        return "waiting" if self._frame_at is not None else "no_game"

    def _fresh_weapons(self, now):
        """The weapons message of the last frame that brought one, or None when
        that was more than 3 s ago: a ship that carries no countermeasures says
        0, and a weapons message that stopped coming says nothing."""
        weapons = self._parts.get("weapons")
        if weapons is not None and now - weapons[1] <= STALE_S:
            return weapons[0]
        return None

    def _mission(self):
        """The tracked contract as the page shows it: the last details heard,
        with the contract's end in unix seconds from the cache."""
        if self._cache.mission is None or self._details is None:
            return None
        details = self._details
        objective = details.get("current_objective")
        return {"title": details.get("title") or "",
                "giver": details.get("giver_name") or "",
                "objective": (objective.get("text") or "") if isinstance(objective, dict) else "",
                "done": _count(details.get("objectives_completed")),
                "total": _count(details.get("objectives_total")),
                "ends": self._cache.ends}

    # -- the ship and the foot ------------------------------------------------------

    def _ship(self, part, weapons):
        """The ship dict from the vehicle sub-frame: what it is, how it flies,
        what it carries and which of its parts are on. A message that is not
        there says nothing (None); one that is there says its zeros and falses."""
        v = part.get("state") if isinstance(part.get("state"), dict) else {}
        flight = v.get("flight") if isinstance(v.get("flight"), dict) else {}
        flight_state = flight.get("state") if isinstance(flight.get("state"), dict) else {}
        instruments = flight.get("instruments") if isinstance(flight.get("instruments"), dict) else None
        master = v.get("master_mode") if isinstance(v.get("master_mode"), dict) else {}
        mode = MODES.get(master.get("mode"))
        quantum = v.get("quantum_travel") if isinstance(v.get("quantum_travel"), dict) else None
        quantum_state = quantum.get("state") if quantum else None
        on = {
            "power": _flag(v.get("power"), "powerplants"),
            "engines": _flag(v.get("power"), "engines"),
            "shields": _flag(v.get("power"), "shield_generators"),
            "weapons": _flag(v.get("power"), "weapons"),
            "lights": bool(v.get("lights_enabled")),  # a direct field: left out is false
            "gear": self._gear_on(flight_state, "gear"),
            "vtol": self._gear_on(flight_state, "vtol"),
            "quantum": None if quantum is None else quantum_state in (QT_ALIGNING, QT_TRAVELING),
            "decoupled": self._opposite(_active(flight, "ifcs_coupled")),
            "gsafe": _active(flight, "ifcs_g_safe"),
            "limiter": _active(flight, "ifcs_speed_limiter"),
            "doors": self._door_state(v.get("doors"), "open_state", "DOOR_OPEN_STATE_OPENED", "DOOR_OPEN_STATE_CLOSED"),
            "locks": self._door_state(v.get("doors"), "lock_state", "DOOR_LOCK_STATE_LOCKED", "DOOR_LOCK_STATE_UNLOCKED"),
        }
        height, sea = _height(instruments) if instruments is not None else (None, False)
        return {"name": (v.get("name") or "").strip() or ship_name(v.get("class_name")),
                "class": v.get("class_name") or "",
                "hull": _hundred(figure(v.get("health"))),
                "altitude": height, "sea": sea,
                "climb": _reading(instruments, "vertical_speed_indicator") if instruments is not None else None,
                "landed": bool(flight_state.get("is_landed")),
                "mode": mode,
                "spooling": mode == "NAV" and not bool(master.get("spooled")),
                "h2": _hundred(_reading(instruments, "hydrogen_fuel")) if instruments is not None else None,
                "quantum": _hundred(figure(instruments.get("quantum_fuel"))) if instruments is not None
                           and instruments.get("quantum_fuel") is not None else None,
                "decoys": _counter(weapons, "DECOY") if weapons is not None else None,
                "noise": _counter(weapons, "NOISE") if weapons is not None else None,
                "on": on,
                "moving": [part_name for part_name in ("gear", "vtol")
                           if _gear_word(flight_state, part_name) in GEAR_MOVING],
                "jump": self._jump(quantum, quantum_state)}

    @staticmethod
    def _gear_on(flight_state, part):
        """DEPLOYED in, RETRACTED out; in or out (DEPLOYING, RETRACTING) and
        what the game says nothing of are not known as one or the other."""
        word = _gear_word(flight_state, part)
        if word == "DEPLOYED":
            return True
        if word == "RETRACTED":
            return False
        return None

    @staticmethod
    def _opposite(active):
        """DECoupled is the opposite of IFCS coupled: None stays None."""
        return None if active is None else not active

    @staticmethod
    def _door_state(message, key, wanted, shut):
        """True for the wanted state (open, locked), False for the shut one
        (closed, unlocked), and None (not known) when the game says nothing of
        it: the key left out, UNSPECIFIED, or no message at all."""
        if not isinstance(message, dict):
            return None
        state = message.get(key)
        if state == wanted:
            return True
        if state == shut:
            return False
        return None

    @staticmethod
    def _jump(quantum, quantum_state):
        """The jump under way: where to, the time and the distance left, and how
        ready the drive is while it aligns. None while the drive is idle."""
        if quantum is None or quantum_state not in (QT_ALIGNING, QT_TRAVELING):
            return None
        destination = quantum.get("destination")
        to = (destination.get("display_name") or "") if isinstance(destination, dict) else ""
        jump = {"state": "aligning" if quantum_state == QT_ALIGNING else "travelling",
                "to": to,
                "eta": None, "left": None,
                "ready": _hundred(figure(quantum.get("calibration_ratio")))}
        if quantum_state == QT_TRAVELING:
            jump["eta"] = figure(quantum.get("eta_seconds"))
            jump["left"] = figure(quantum.get("remaining_distance_m"))
        return jump

    def _foot(self, part, seated=False):
        """The on-foot dict from the actor sub-frame: the body's figures, what
        the suit says and the place. Health is the body's own figure, never
        over its ceiling (which tells the max); oxygen comes 0 to 1 in the
        frame; food and drink are 0 to 100. `seated`: in somebody else's ship
        (no vehicle of its own), not on foot."""
        state = part.get("state") if isinstance(part.get("state"), dict) else {}
        vitals = part.get("vitals") if isinstance(part.get("vitals"), dict) else None
        environment = part.get("environment") if isinstance(part.get("environment"), dict) else None
        location = state.get("location") if isinstance(state.get("location"), dict) else None
        current, maximum = _gauge(vitals, "health")
        if current is None:
            health = None
        else:
            # the body's own figure, never over its max: 95 of 95 says 95, and
            # the ceiling tells the max; over 100 is allowed (a max over 100)
            if maximum is not None and maximum > 0:
                current = min(current, maximum)
            health = _hundred(current / 100.0)
        oxygen, _ = _gauge(vitals, "oxygen")
        food, _ = _gauge(vitals, "hunger")
        drink, _ = _gauge(vitals, "thirst")
        return {"eva": state.get("locomotion") == LOCO_EVA,
                "seated": seated,
                "health": health,
                "ceiling": None if maximum is None else _hundred(maximum / 100.0),
                "oxygen": None if oxygen is None else _hundred(oxygen),
                "breathable": None if environment is None else bool(environment.get("breathable_atmosphere")),
                "armistice": None if location is None else bool(location.get("armistice_zone")),
                "crimes": _count(state.get("crime_stat")),
                "food": None if food is None else _hundred(food / 100.0),
                "drink": None if drink is None else _hundred(drink / 100.0),
                "heart": _whole_in(vitals, "heart_rate"),
                "outside": _round_in(environment, "external_temperature")}
