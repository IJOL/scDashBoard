"""Panel state derived from telemetry frames.

One frame dict — what helpers.core.telemetry_client publishes on the
frame channel: MessageToDict with proto field names preserved, enums as
their names, uint64 as strings, proto3 defaults omitted — becomes a
PanelState the panel draws.

The tracker keeps the little history the panel needs between frames:
shield rates (the "recharging" hint), the face hit last, event ages, and
the cached tracked-contract details (ActorContract.details is
revision-gated: the game sends it only when the revision changes, so the
last one received is kept while the contract is tracked).

Participants (the other half of the panel design) arrive from the
realtime layer, which does not exist yet; set_participants() is the hook.
"""

import math
import re
import time
from collections import deque
from typing import NamedTuple

from ..atlas.spots import ContractSpot, Spot, far, surface_km
from ..services.capture import REPLAY_KEY

# --- annunciators ---------------------------------------------------------

ANNUNCIATORS = ["pwr", "wpn", "thr", "shld", "cool", "qdrv", "radr", "prox", "hit", "misl"]

ANN_LEVEL = {
    "ANNUNCIATOR_STATE_UNSPECIFIED": "none",
    "ANNUNCIATOR_STATE_NOMINAL": "nominal",
    "ANNUNCIATOR_STATE_OFF": "off",
    "ANNUNCIATOR_STATE_MINOR_FLASHING": "minor",
    "ANNUNCIATOR_STATE_MINOR_ON": "minor",
    "ANNUNCIATOR_STATE_MAJOR_FLASHING": "major",
    "ANNUNCIATOR_STATE_MAJOR_ON": "major",
}
ANN_FLASHING = {"ANNUNCIATOR_STATE_MINOR_FLASHING", "ANNUNCIATOR_STATE_MAJOR_FLASHING"}

# --- enums the panel reads --------------------------------------------------

MODES = {
    "VEHICLE_MASTER_MODE_NAVIGATION": "NAV",
    "VEHICLE_MASTER_MODE_SCM": "SCM",
}
QT_TRAVELING = "QUANTUM_TRAVEL_STATE_TRAVELING"
NOWHERE = ("SolarSystem", "Star")  # how the ids end of a location that is no place
NEAR_ONE = re.compile(r"(near|about) |\d[\d.,]* k?m from ")  # a spot that is only near a place (helpers.overlay.whereabouts)
SYSTEM_ID = re.compile(r"(\w+?)(?:SolarSystem|Star)")

CHAT_LINES = 3  # the group's last messages that show, and so the ones to keep
MEET_EVERY_S = 10.0  # another meeting of the same pilot counts so long after the one before
QT_ALIGNING = "QUANTUM_TRAVEL_STATE_ALIGNING"

LOCO_ON_FOOT = "ACTOR_LOCOMOTION_STATE_ON_FOOT"
LOCO_EVA = "ACTOR_LOCOMOTION_STATE_EVA"
LOCO_SEATED = "ACTOR_LOCOMOTION_STATE_SEATED"

# The crew role's word for the PVP overlay (ActorState.crew_role); a role this
# version does not know says nothing.
CREW_ROLES = {
    "ACTOR_CREW_ROLE_GUNNER": "Gunner",
    "ACTOR_CREW_ROLE_CREW": "Crew",
    "ACTOR_CREW_ROLE_PILOT": "Pilot",
}

# Where the game is, from GameFrame.game.state (2026-12-21, user: the main menu
# is a usual place, not a death). In the 5.0 capture the main menu (FRONT_END)
# and the loading screen (LOADING) send no actor at all, so only the game phase
# can have a dead player; a frame without a state keeps the last phase.
PHASE_MENU = "menu"
PHASE_LOADING = "loading"
PHASE_GAME = "game"

# The shard id the game reports at the main menu and early in the loading (5.0
# capture). It is nobody's shard: not kept, not broadcast, dropped from peers.
MENU_SHARD = "local_shard"
GAME_PHASES = {
    "GAME_STATE_FRONT_END": PHASE_MENU,
    "GAME_STATE_LOADING": PHASE_LOADING,
    "GAME_STATE_IN_GAME": PHASE_GAME,
}

FACE_NAMES = ["FRONT", "REAR", "LEFT", "RIGHT"]  # official face order

# The tunnel of a jump gate, which the game does not name (a recording of 2026-12-25): NAV,
# 0 m/s, the drive idle and the place of the first gate. But the quantum fuel goes down all
# the time, and with the drive idle it does nowhere else: this many times in this long.
TUNNEL_DROPS, TUNNEL_WINDOW_S = 3, 2.0

SHIP_NAMES = {
    "AEGS_Avenger_Titan": "AVENGER TITAN",
    "RSI_Constellation_Taurus_GS": "CONSTELLATION TAURUS",
}

# Telemetry events (the schema's discrete GAME_EVENT_TYPE_*); kills,
# payments and mission milestones come from the Game.log analyzer later.
EVENT_KINDS = {
    "GAME_EVENT_TYPE_ACTOR_DOWNED": "downed",
    "GAME_EVENT_TYPE_ACTOR_DEAD": "downed",
    "GAME_EVENT_TYPE_ACTOR_RESPAWN": "respawn",
}
EVENT_TEXT = {"downed": "PILOT DOWN", "respawn": "RESPAWNED"}
EVENT_MAX_AGE_S = 9.0  # the panel shows event lines younger than 8 s

# The game fills some float fields with FLT_MAX when it has no value
# (seen live on altitude); treat anything that large as missing.
NO_DATA_FLOAT = 1e38


def real(value):
    """None when the game sent its no-data marker, else the value."""
    if value is None:
        return None
    if isinstance(value, (int, float)) and abs(value) >= NO_DATA_FLOAT:
        return None
    return value


class Person(NamedTuple):
    """What the telemetry says of the person on foot: the eight figures of the
    body and of the place, the health's ceiling, whose law applies and the
    player's own balance. None means "unknown"; a message that is there but
    leaves a key out is a zero, as proto3 omits it (weightless, airless)."""

    ceiling: float = 100.0
    oxygen: float | None = None
    heart: float | None = None
    heat: float | None = None
    outside: float | None = None
    pressure: float | None = None
    gravity: float | None = None
    radiation: float | None = None
    drunk: int = 0
    law: str = ""
    lawless: bool = False
    balance: int | None = None


class Jump(NamedTuple):
    """The jump under way: from the place where it began, "" for nowhere with a name; to
    where, "" when the game does not say; how much of it has gone, from 0 to 1; and the
    destination on the atlas (helpers.atlas.spots.Spot), or None."""

    origin: str
    to: str
    gone: float
    spot: tuple | None


class Called(NamedTuple):
    """A meeting the state knows of (plan 2026-12-27-meeting, Task 2): whose handle says it,
    the meeting, and whether it is one's own."""

    handle: str
    meet: tuple
    own: bool


class MeetLine(NamedTuple):
    """A meeting once told, kept as the chat's lines are: when it was told, who says it, the
    words, and whether it is one's own."""

    at: float
    handle: str
    text: str
    own: bool


def meet_words(finder, here, meet) -> str:
    """The line's words: `meet at <place>, <planet>, <far> from you`, without what is not
    known: the planet when this atlas has it, and the distance only when both are on it."""
    spot = meet.spot
    words = f"meet {'' if NEAR_ONE.match(spot.name) else 'at '}{spot.name}"
    body = finder.atlas.bodies.get(spot.body) if finder is not None else None
    if body is None:
        return words
    words += f", {body.name}"
    km = surface_km(finder.atlas, here, spot)
    return f"{words}, {far(km)} from you" if km is not None else words


def figure(value):
    """A real figure the game wrote, or None. Bools, texts, NaN, Infinity and
    FLT_MAX are not figures: protobuf's JSON writes them so, and an int64
    arrives as text, which `money` reads and no gauge does."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    if value != value or abs(value) >= NO_DATA_FLOAT:  # NaN; FLT_MAX and more
        return None
    return value


def money(value):
    """The balance, an int64 the game writes as text: the whole number, or None
    when it is not one."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if abs(value) < NO_DATA_FLOAT else None
    if isinstance(value, float):
        return None if value != value or abs(value) >= NO_DATA_FLOAT else int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


def _reading(message, key):
    """A key of a message that is there: the figure, 0 when proto3 leaves it
    out, None when what comes is no figure."""
    value = message.get(key)
    return 0 if value is None else figure(value)


def _gauge(vitals, key):
    """(what a gauge reads, its maximum). A gauge that the game did not send is
    unknown, and not a zero: that would be a pilot without blood."""
    gauge = vitals.get(key)
    if not isinstance(gauge, dict):
        return None, None
    return _reading(gauge, "current"), figure(gauge.get("max"))


def read_person(actor: dict, before: Person) -> Person:
    """What one frame says of the person, over the last one: a frame without
    the vitals keeps the last body, one without the environment the last
    outside and radiation, as the air is kept."""
    state = actor.get("state") or {}
    vitals = actor.get("vitals")
    environment = actor.get("environment")
    has_vitals = isinstance(vitals, dict)
    has_env = "environment" in actor and isinstance(environment, dict)
    p = before
    if has_vitals:
        maximum = _gauge(vitals, "health")[1]
        blood, full = _gauge(vitals, "oxygen")
        p = Person(
            ceiling=maximum if maximum is not None and 0 < maximum <= 100 else 100.0,
            oxygen=100 * blood / full if blood is not None and full and full > 0 else None,
            heart=_reading(vitals, "heart_rate"),
            heat=_gauge(vitals, "body_temperature")[0],
            outside=p.outside, radiation=p.radiation,
            pressure=_reading(vitals, "pressure"), gravity=_reading(vitals, "gravity"),
            drunk=vitals.get("intoxication_level") if isinstance(vitals.get("intoxication_level"), int)
                  and not isinstance(vitals.get("intoxication_level"), bool) else 0,
            law=p.law, lawless=p.lawless, balance=p.balance,
        )
    if has_env:
        p = p._replace(outside=_reading(environment, "external_temperature"),
                       radiation=_reading(environment, "ambient_radiation_rate"))
    jurisdiction = (state.get("location") or {}).get("jurisdiction")
    if isinstance(jurisdiction, dict):
        law = (jurisdiction.get("display_name") or "").strip()
        p = p._replace(law=law, lawless=jurisdiction.get("id") == "UnclaimedSpace" or not law)
    else:
        p = p._replace(law="", lawless=True)
    if state:
        balance = state.get("uec_balance")
        p = p._replace(balance=0 if balance is None else money(balance))
    return p


def place_name(hierarchy) -> str:
    """The innermost name of a location, "" when it is only a system or its star."""
    level = next((level for level in reversed(hierarchy or []) if isinstance(level, dict)), {})
    if str(level.get("id") or "").endswith(NOWHERE):
        return ""
    return (level.get("display_name") or level.get("name") or "").strip()


def system_of(hierarchy) -> str:
    """The system of a location as the game's files call it, "nyx"; "" when it is not said."""
    for level in hierarchy or []:
        found = SYSTEM_ID.fullmatch(str(level.get("id") or "")) if isinstance(level, dict) else None
        if found:
            return found[1].lower()
    return ""


def location_text(location) -> str:
    """The two innermost names of an ActorLocation, e.g. "Nyx › People's Service Station Alpha".

    The hierarchy runs outermost first (system, planet, moon, local
    place); one level shows alone; an unknown location is "".
    """
    names = [
        (level.get("display_name") or level.get("name") or "").strip()
        for level in ((location or {}).get("hierarchy") or [])
        if isinstance(level, dict)
    ]
    names = [name for name in names if name]
    return " › ".join(names[-2:])


_SHARD_ID = re.compile(r"^[a-z]+_([a-z0-9]+)_\d+_(\d+)$")

# The game mode (GameFrame.game_mode, e.g. "SC_Default"), as the app names it.
# Seen live: SC_Default in game and SC_Frontend at the main menu; Electronic
# Access (Arena Commander, Star Marine) ids start with "EA_", e.g.
# EA_SquadronBattle. (short name for the window, tag for a participant)
GAME_MODES = {
    "SC_Default": ("PU", ""),
    "SC_Frontend": ("MENU", "MENU"),
}
ELECTRONIC_ACCESS = "EA_"


def mode_tag(game_mode: str) -> str:
    """A participant's tag: AC in Electronic Access, MENU at the main menu,
    nothing in the Persistent Universe or when unknown."""
    game_mode = (game_mode or "").strip()
    if game_mode.startswith(ELECTRONIC_ACCESS):
        return "AC"
    return GAME_MODES.get(game_mode, ("", ""))[1]


def mode_short(game_mode: str) -> str:
    """The window subtitle's short form: PU, AC, MENU, or ""."""
    game_mode = (game_mode or "").strip()
    if game_mode in GAME_MODES:
        return GAME_MODES[game_mode][0]
    return mode_tag(game_mode)


def short_shard(raw: str) -> str:
    """pub_euw1b_13459838_230 -> euw1b-230; names and other forms as they come."""
    match = _SHARD_ID.match(raw or "")
    return f"{match.group(1)}-{match.group(2)}" if match else (raw or "")


def ship_name(class_name):
    if not class_name:
        return ""
    known = SHIP_NAMES.get(class_name)
    if known:
        return known
    return " ".join(class_name.split("_")[1:]).upper()


class PanelState:
    """What the panel may draw. Plain attributes; None means "no data"."""


class MissionCache:
    """Revision-gated cache of the tracked contract mission.

    ActorContract.details is sent only when the revision changes, so the
    last details received are kept while the contract is tracked; a
    missing tracked_contract ends the mission. Shared by the overlay
    tracker and the main window's mission view.
    """

    def __init__(self):
        self.mission = None
        self.ends = None          # the contract's end in unix seconds, or None
        self.ident = ""           # the game's own name for it, "" when it has none

    def update(self, frame: dict):
        """Update from one telemetry frame.

        A frame without the actor sub-frame — or without its state — is
        unknown, not "contract ended": proto3 omits sub-frames that do
        not apply, and reading them as an ended contract wipes good
        state (review item 30).
        """
        actor = frame.get("actor")
        if not isinstance(actor, dict) or "state" not in actor:
            return self.mission
        actor_state = actor.get("state") or {}
        tracked = actor_state.get("tracked_contract")
        if tracked is None:
            self.mission = None  # contract ended
            self.ends = None
            return self.mission
        details = tracked.get("details")
        if details is None:
            return self.mission  # revision-gated: keep the last details
        title = details.get("title") or ""
        if not title:
            self.mission = None
            self.ends = None
            return self.mission
        self.ident = details.get("contract_id") or ""
        completed = int(details.get("objectives_completed") or 0)
        current = details.get("current_objective") or {}
        objective = current.get("text") or ""
        objectives = [("done", True)] * completed
        if objective:
            objectives.append((objective, False))
        # The contract's end, in unix seconds, or None: a limit that is not one
        # ("0", text, NaN, a past epoch in ms) says nothing, as proto3's zeros
        # and the JSON's NaNs are. It rides beside the mission, not inside it:
        # the mission dict keeps the shape the window's view reads.
        raw = details.get("ends_at_unix_ms")
        self.ends = None
        if raw is not None and not isinstance(raw, bool):
            try:
                ms = float(raw)
            except (TypeError, ValueError):
                ms = float("nan")
            if ms == ms and abs(ms) < NO_DATA_FLOAT and ms > 0:
                self.ends = ms / 1000.0
        self.mission = {
            "title": title,
            "objectives": objectives,
            "total": int(details.get("objectives_total") or 0) or len(objectives),
        }
        return self.mission


class Tracker:
    """Turns consecutive frame dicts into PanelState objects.

    Call update(frame, t) once per frame with t the seconds elapsed since
    the overlay started (blink/pulse animations and event ages ride on it).

    `places` is the function that gives the finder there is (helpers.atlas),
    or None: with it the state also says where the contract takes place
    (`S.goal`) and where the player is (`S.here`), and the finder itself
    (`S.places`) rides on the state for whoever draws it.

    `meeting` is the function that gives my own meeting (helpers.services.
    Meeting.meet), or None: with it the state also knows of the meetings,
    `S.meets`, and tells the ones it did not know once to its chat's lines.

    `exact` (Whereabouts.place) puts the player's exact spot on a state, or
    None: only the overlay's own tracker has it, never the group's.
    """

    def __init__(self, places=None, meeting=None, exact=None):
        self._places = places       # the function that gives the finder there is, or None
        self._meeting = meeting     # the function that gives my own meeting, or None
        self._exact = exact         # the one that knows the player's exact spot, or None
        self._known_moments = {}    # handle -> the last meeting moment it knows of
        self._taken = {}            # handle -> (when, the pilot's meeting that counts, or None: it is no longer said)
        self._meet_lines = deque(maxlen=CHAT_LINES)  # the meetings once told, for the chat's lines
        self._contract = ContractSpot()  # where the contract takes place, while it lasts
        self._here = None           # where the player is, from the telemetry's place
        self._place = ""            # ... and its name, when it is one
        self._place_ids = ()        # the telemetry's ids of the place, the innermost last
        self._system = ""           # the system, for as long as the game says no other
        self._arrived = None        # where the last jump that went to its end left them, on the atlas
        self._near = False          # ... and whether "near" it still holds, until the game names else
        self._jump = None           # the jump under way: ((id, name) of its destination, origin, greatest distance, gone)
        self._history = deque()   # (t, f0, f1, f2, f3, hull, hit)
        self._hit_face = None
        self._hit_at = -1e9
        self._events = deque()    # (kind, text, at), telemetry events
        self._external = []       # (kind, text, at), Game.log events
        self._chat = deque(maxlen=CHAT_LINES)  # (at, handle, text, own, lost), the group's last messages
        self._mission_cache = MissionCache()
        self._participants = []
        self._session_state = None  # game state: shard cache scope
        self._session_name = None   # last non-empty player name
        self._shard = ""
        self._game_mode = ""        # the last game mode heard (proto3 omits an empty one)
        self._phase = PHASE_GAME    # menu, loading or game; the last one heard
        self._vitals = None         # (health, o2, hunger, thirst, locomotion) of the last actor seen
        self._person = Person()     # the eight figures of the body and of the place
        self._handle = ""           # the last name heard, kept over every game state
        self._crew = ""             # the crew role's word, cached like the vitals
        self._seated = False        # sitting without a vehicle of one's own, and alive
        self._breathable = True     # the air where the player stands; unknown: no alarm
        self._location = ""         # cached like the shard (actor-less frames)
        self._crime_stat = 0
        self._armistice = False
        self._last_t = None
        self._last_faces = None
        self._fuel = None, False    # (quantum fuel, the drive was travelling) of the last frame
        self._burns = deque()       # when it went down with the drive idle

    # -- participants (realtime layer later) ---------------------------------

    def set_participants(self, participants):
        """Replace the participant rows; each is the dict the panel expects."""
        self._participants = list(participants)

    # -- external events (Game.log residual patterns) --------------------------

    def add_event(self, kind: str, text: str, t: float):
        """Append a Game.log event at tracker time `t`; the panel shows it
        for as long as its age is under EVENT_MAX_AGE_S."""
        self._external.append((kind, text, t))

    def add_chat(self, handle: str, text: str, t: float, own: bool = False, lost: bool = False):
        """Append a message of the group at tracker time `t`. The panel decides how
        long it shows, with the time it is drawn at."""
        self._chat.append((t, handle, text, own, lost))

    def chat(self):
        """The messages it keeps, oldest first: (at, handle, text, own, lost). What a
        new tracker is given when a capture starts, so the talk does not end with the
        frame that made it (review item 309)."""
        return tuple(self._chat)

    # -- frame ---------------------------------------------------------------

    def update(self, frame: dict, t: float) -> PanelState:
        S = PanelState()
        S.t = t
        get = frame.get

        # The shard rides on GameDebugInfo. Measured on the first live
        # capture (build 13461600, 2026-12-18; review item 31): debug is
        # present in EVERY frame (25,263 of 25,263, menus included), so
        # the cache below is harmless but not needed against flicker; it
        # stays anyway. On that build shard_name never arrived and only
        # shard_id did, so the overlay and the broadcast show the shard id.
        game = get("game") or {}
        debug = game.get("debug") or {}
        shard = (debug.get("shard_name") or "").strip() or (debug.get("shard_id") or "").strip()
        state = game.get("state")
        name = (((get("actor") or {}).get("state") or {}).get("player_name") or "").strip()
        # A frame without player_name must not change the session: proto3
        # omits empty strings and the actor sub-frame is present only while
        # it applies, so a missing name would clear the cache and bring back
        # the flicker (review item 27).
        if state != self._session_state or (name and name != self._session_name):
            self._session_state = state
            if name:
                self._session_name = name
            self._shard = ""
            self._location, self._crime_stat, self._armistice = "", 0, False
            self._here, self._place = None, ""  # another state of the game forgets where they are
            self._jump = None
            self._arrived, self._near = None, False  # nor where the last jump left them
            self._vitals = None  # a death never outlives the game state it happened in
            self._crew, self._seated = "", False  # nor does a seat or a role
        finder = self._places() if self._places is not None else None
        if name:
            self._handle = name
        if shard and shard != MENU_SHARD:
            self._shard = shard
        S.shard = self._shard
        self._phase = GAME_PHASES.get(state, self._phase)
        S.phase = self._phase
        game_mode = (game.get("game_mode") or "").strip()
        if game_mode:  # absent while loading: the last one stays
            self._game_mode = game_mode
        S.game_mode = self._game_mode

        actor = get("actor") or {}
        vitals = actor.get("vitals") or {}
        actor_state = actor.get("state") or {}

        # Location, CrimeStat and armistice live on ActorState. Some in-game
        # frames carry no actor at all (26 in the live capture): keep the
        # last values then. With an actor, proto3's omitted defaults mean
        # unknown location, CrimeStat 0 and outside any armistice zone.
        if actor:
            if "environment" in actor:
                # proto3 leaves a false flag out: an environment without it is not breathable
                self._breathable = bool((actor.get("environment") or {}).get("breathable_atmosphere"))
            location = actor_state.get("location") or {}
            self._location = location_text(location)
            # Where they are, from the names the telemetry gives; kept over the
            # frames without a pilot, like the location, and forgotten with the state.
            self._here = finder.of_location(location.get("hierarchy")) if finder else None
            self._place = place_name(location.get("hierarchy"))
            self._system = system_of(location.get("hierarchy")) or self._system
            self._place_ids = tuple(str(level.get("id") or "") for level in location.get("hierarchy") or () if isinstance(level, dict))
            self._armistice = bool(location.get("armistice_zone"))
            try:
                self._crime_stat = max(0, int(actor_state.get("crime_stat") or 0))
            except (TypeError, ValueError):
                self._crime_stat = 0
        S.location = self._location
        S.here, S.system, S.place_ids = self._here, self._system, self._place_ids
        S.crime_stat = self._crime_stat
        S.breathable = self._breathable
        S.armistice = self._armistice
        # The vitals, like the location: an actor-less frame in game (the 26 of
        # the respawn gap) keeps the last actor's; nothing seen yet is unknown.
        if actor:
            loco = actor_state.get("locomotion")
            self._vitals = (
                float(real((vitals.get("health") or {}).get("current")) or 0.0),
                float(real((vitals.get("oxygen") or {}).get("current")) or 0.0),
                float(real((vitals.get("hunger") or {}).get("current")) or 0.0),
                float(real((vitals.get("thirst") or {}).get("current")) or 0.0),
                1 if loco == LOCO_ON_FOOT else (2 if loco == LOCO_EVA else 0),
            )
        S.health, S.o2, S.hunger, S.thirst, S.loco = self._vitals or (0.0, 0.0, 0.0, 0.0, 0)
        # Dead only in game, from an actor seen there: at the main menu and on the
        # loading screen the game sends no actor, which is not a death.
        S.dead = S.phase == PHASE_GAME and self._vitals is not None and S.health <= 0
        # The person, like the vitals: an actor-less frame in game keeps the last
        # one; another state of the game forgets it, the name never (the design
        # of 2026-12-27: the block on foot reads it).
        if self._phase != PHASE_GAME:
            self._person = Person()
        elif actor:
            self._person = read_person(actor, self._person)
        S.person = self._person
        S.handle = self._handle

        vehicle = (get("vehicle") or {}).get("state") or {}
        S.ship = bool(vehicle) and not S.dead
        # Who sits and what they do there (the PVP mode, 2026-12-25): seated is
        # the player sitting without a vehicle of their own and alive; crew is
        # the crew role's word. Like the vitals, an actor-less frame in game
        # keeps the last ones and a new game state forgets them.
        if actor:
            self._crew = CREW_ROLES.get(actor_state.get("crew_role"), "")
            self._seated = (actor_state.get("locomotion") == LOCO_SEATED
                            and not vehicle and not S.dead)
        S.crew = self._crew
        S.seated = self._seated
        class_name = vehicle.get("class_name") or ""
        S.cls = class_name
        # The official schema carries the localized display name (VehicleState.name);
        # derive from the class name only when it is missing.
        S.name = (vehicle.get("name") or "").strip() or ship_name(class_name)
        S.hull = float(real(vehicle.get("health")) or 0.0)

        flight = vehicle.get("flight") or {}
        flight_state = flight.get("state") or {}
        instruments = flight.get("instruments") or {}
        boost = instruments.get("boost") or {}
        S.landed = bool(flight_state.get("is_landed"))
        S.mode = MODES.get((vehicle.get("master_mode") or {}).get("mode"), "")
        S.speed = float(real(instruments.get("speed")) or 0.0)
        S.boost = float(real(boost.get("reserves")) or 0.0)
        S.boost_on = bool(boost.get("engaged"))
        S.h2 = float(real(instruments.get("hydrogen_fuel")) or 0.0)
        S.g = min(float(real((instruments.get("g_meter") or {}).get("current")) or 0.0), 25.0)

        shields = vehicle.get("shields") or {}
        faces = [real(f) or 0.0 for f in (shields.get("faces") or [])]
        count = len(faces)
        # The panel draws one bubble or four quadrants; normalize anything else.
        S.n = count if count in (1, 4) else (4 if count > 4 else (1 if count else 0))
        S.faces = faces[:4]
        S.shield = float(real(shields.get("level")) or 0.0)

        power = vehicle.get("power") or {}
        S.power = {
            "plant": bool(power.get("powerplants")),
            "eng": bool(power.get("engines")),
            "wpn": bool(power.get("weapons")),
            "cool": bool(power.get("coolers")),
            "life": bool(power.get("life_support")),
            "sens": bool(power.get("sensors")),
            "shgen": bool(power.get("shield_generators")),
        }
        annunciators = vehicle.get("annunciators") or {}
        S.ann = {
            a: (
                ANN_LEVEL.get(annunciators.get(a), "none"),
                annunciators.get(a) in ANN_FLASHING,
            )
            for a in ANNUNCIATORS
        }

        quantum = vehicle.get("quantum_travel") or {}
        qt_state = quantum.get("state")
        S.qt = {
            "state": qt_state,
            "dest": (quantum.get("destination") or {}).get("display_name") or "",
            "eta": figure(quantum.get("eta_seconds")),
            "dist": figure(quantum.get("remaining_distance_m")),
        } if qt_state else None

        S.jump = self._track_jump(S, quantum.get("destination") or {}, finder, t)
        # Where one came to, and whether one is still near it (design of 2026-12-27, §5): once
        # at least 99 % of a jump has gone, its destination on the atlas is where one arrived,
        # and "near" it holds while the game names no place and no other planet.
        if S.jump is not None and S.jump.gone >= 0.99 and S.jump.spot is not None:
            self._arrived, self._near = S.jump.spot, True
        S.arrived = self._arrived
        if self._near and self._arrived is not None:
            told = self._here  # what the telemetry says this frame
            if told is not None and finder is not None:
                body = finder.atlas.bodies.get(self._arrived.body)
                if told.body != self._arrived.body or not (told.km is None and (body is None or told.name == body.name)):
                    self._near = False  # it names a place, or another planet
            if self._near and self._arrived.km:
                S.here = Spot(self._arrived.body, f"near {self._arrived.name}", self._arrived.km)
        S.named = S.here is not None and S.here is self._here and S.here.km is not None  # the game itself says the place

        weapons = get("weapons") or {}
        countermeasures = weapons.get("countermeasures") or []
        S.decoy = sum(int(c.get("amount") or 0) for c in countermeasures
                      if c.get("type") == "COUNTERMEASURE_TYPE_DECOY")
        S.noise = sum(int(c.get("amount") or 0) for c in countermeasures
                      if c.get("type") == "COUNTERMEASURE_TYPE_NOISE")

        # --- derived ---------------------------------------------------------
        S.under_fire = S.ship and S.ann["hit"][0] == "major"
        # A missile is locking on or on its way (the closest thing to
        # "combat lock" the API offers); the red light that blinks is one on its way.
        S.missile = S.ship and S.ann["misl"][0] in ("minor", "major")
        S.missile_coming = S.ship and S.ann["misl"] == ("major", True)
        S.in_quantum = bool(S.qt and S.qt["state"] == QT_TRAVELING)
        if not S.in_quantum and S.ship:
            # Fallback heuristic when the quantum drive reports nothing:
            # NAV master mode, thruster annunciator major, standing still.
            S.in_quantum = (
                S.mode == "NAV" and S.ann["thr"][0] == "major"
                and S.speed < 1 and S.power["plant"]
            )
        S.in_tunnel = self._track_tunnel(S, real(instruments.get("quantum_fuel")), t)
        S.in_quantum = S.in_quantum or S.in_tunnel  # the drive works, and the game reads 0 m/s
        S.disabled = S.ship and not S.power["plant"] and S.hull < 0.999
        S.nav_shields_off = (
            S.ship and S.mode == "NAV" and not S.power["shgen"] and not S.disabled
        )

        self._track_history(S, t)
        self._track_hit(S, t)
        S.hit_age = t - self._hit_at
        self._track_events(frame, t)
        self._external = [e for e in self._external if t - e[2] <= EVENT_MAX_AGE_S]
        S.events = sorted(
            [(t - at, kind, text) for kind, text, at in reversed(self._events)
             if t - at <= EVENT_MAX_AGE_S]
            + [(t - at, kind, text) for kind, text, at in reversed(self._external)],
            key=lambda event: event[0],
        )
        S.mission = self._mission_cache.update(frame)
        if S.mission is not None:  # the contract's time left rides on the state
            S.mission = {**S.mission, "ends": self._mission_cache.ends, "id": self._mission_cache.ident}
        S.places = finder
        S.goal = self._contract.update(S.mission, finder)
        S.participants = self._participants
        S.chat = tuple(self._chat)
        # A capture played in the app (helpers.services.capture). The overlay
        # sets the speed and the pause from the player's state on each tick.
        S.replay = bool(get(REPLAY_KEY))
        S.replay_speed = 1.0
        S.replay_paused = False
        if self._exact is not None:
            self._exact(S)  # before the meetings: their lines say how far they are
        # The meetings, newest first, and the ones whose moment is later than the last one
        # known of that pilot, told once to the chat's lines (plan 2026-12-27-meeting).
        S.meets = self._collect_meets(S)
        self._tell_meets(S, finder)
        S.meet_lines = tuple(self._meet_lines)
        self._last_t = t
        self._last_faces = S.faces
        return S

    # -- internals -----------------------------------------------------------

    def _collect_meets(self, S) -> tuple:
        """The meetings the state knows of, the newest first: the pilots' rows' and mine. Of
        one pilot, another one, or the same that is back, counts MEET_EVERY_S after the last:
        a stream of them would take the lines of the chat and everybody's map."""
        said = {str(p.get("handle", "")): p["meet"] for p in S.participants if isinstance(p, dict) and p.get("meet") is not None}
        out = []
        for handle, meet in said.items():
            since, held = self._taken.get(handle, (-math.inf, None))
            if meet != held and S.t - since >= MEET_EVERY_S:
                since, held = self._taken[handle] = S.t, meet
            if held is not None:
                out.append(Called(handle, held, False))
        for handle in [handle for handle in self._taken if handle not in said]:
            since, _held = self._taken.pop(handle)
            if S.t - since < MEET_EVERY_S:
                self._taken[handle] = since, None
        if self._meeting is not None:
            mine = self._meeting()
            if mine is not None:
                out.append(Called(S.handle, mine, True))
        return tuple(sorted(out, key=lambda called: called.meet.at, reverse=True))

    def _tell_meets(self, S, finder):
        """The meetings whose moment is later than the last one known of that pilot go once
        to the chat's lines. A tracker made for a capture that plays says nothing of the
        ones that there were: its first frame knows them all."""
        first = self._last_t is None
        for called in S.meets:
            known = self._known_moments.get(called.handle)
            if known is not None and called.meet.at <= known:
                continue
            self._known_moments[called.handle] = called.meet.at
            if S.replay and first:
                continue
            self._meet_lines.append(
                MeetLine(S.t, called.handle, meet_words(finder, S.here, called.meet), called.own))

    def _track_history(self, S, t):
        if self._last_t is not None and (t < self._last_t or t - self._last_t > 2.0):
            self._history.clear()  # seek or segment cut
        faces = (S.faces + [0.0] * 4)[:4] if S.n == 4 else (
            [S.faces[0]] * 4 if S.n == 1 else [0.0] * 4
        )
        self._history.append(
            (t, faces[0], faces[1], faces[2], faces[3],
             S.hull if S.ship else 0.0, 1 if S.under_fire else 0)
        )
        while self._history and self._history[0][0] < t - 60.0:
            self._history.popleft()
        S.rates = self._rates(t)
        # Time to zero of the weakest falling face while under fire.
        S.tz = None
        S.tz_face = None
        for k, level in enumerate(S.faces):
            rate = S.rates[k]
            if rate < -0.008 and level > 0.01 and S.under_fire:
                eta = level / -rate
                if eta < 25 and (S.tz is None or eta < S.tz):
                    S.tz, S.tz_face = eta, k

    def _rates(self, t):
        """Shield change per second per face over the last three seconds."""
        past = None
        for entry in self._history:
            if entry[0] >= t - 3.0:
                past = entry
                break
        if past is None or t - past[0] < 0.5:
            return [0.0] * 4
        now = self._history[-1]
        dt = t - past[0]
        return [(now[1 + k] - past[1 + k]) / dt for k in range(4)]

    def _track_hit(self, S, t):
        """Which face was hit last, for the compass and the status line."""
        prev_faces = self._last_faces
        if (
            prev_faces is not None and S.ship and S.under_fire
            and len(prev_faces) == len(S.faces)
        ):
            drops = [(before - after, k) for k, (before, after)
                     in enumerate(zip(prev_faces, S.faces))]
            if drops and max(drops)[0] > 0.0015:
                self._hit_face, self._hit_at = max(drops)[1], t
        if S.under_fire and t - self._hit_at > 2.0:
            zeroed = [k for k, face in enumerate(S.faces) if face <= 0.001]
            if zeroed and S.mode == "SCM":
                self._hit_face, self._hit_at = zeroed[0], t
        S.hit_face = self._hit_face if S.under_fire and t - self._hit_at < 3.0 else None

    def _track_jump(self, S, destination, finder, t):
        """The jump under way, or None. How much has gone is what is left against the most that
        there has been: the game does not say how long the way is."""
        if not S.ship:
            return None  # out of the seat, and the ship goes on: the jump is not forgotten
        if S.qt is None or S.qt["state"] != QT_TRAVELING:
            self._jump = None
            return None
        to = destination.get("id"), S.qt["dest"]
        if self._jump is None or self._jump[0] != to or (self._last_t is not None and t < self._last_t):
            self._jump = to, self._place, 0.0, 0.0
            self._arrived, self._near = None, False  # another jump begins: nowhere near the last one
        _to, origin, most, gone = self._jump
        left = S.qt["dist"]
        if left is not None:
            most = max(most, left)
            gone = min(1.0, max(0.0, 1 - left / most)) if most > 0 else gone
        self._jump = to, origin, most, gone
        spot = finder.of_id(to[0]) if finder else None
        return Jump(origin, to[1] or (spot.name if spot else ""), gone, spot)

    def _track_tunnel(self, S, fuel, t) -> bool:
        """Whether the ship is in the tunnel of a jump gate."""
        travels = S.qt is not None and S.qt["state"] == QT_TRAVELING
        (before, travelled), self._fuel = self._fuel, (fuel, travels)
        if fuel is not None and before is not None and fuel < before and not (travels or travelled):
            self._burns.append(t)
        while self._burns and not 0 <= t - self._burns[0] <= TUNNEL_WINDOW_S:
            self._burns.popleft()
        return S.ship and S.mode == "NAV" and S.speed < 1 and len(self._burns) >= TUNNEL_DROPS

    def _track_events(self, frame, t):
        for event in (frame.get("events") or {}).get("events") or []:
            kind = EVENT_KINDS.get(event.get("type"))
            if kind:
                self._events.append((kind, EVENT_TEXT.get(kind, ""), t))
        while self._events and t - self._events[0][2] > EVENT_MAX_AGE_S:
            self._events.popleft()
