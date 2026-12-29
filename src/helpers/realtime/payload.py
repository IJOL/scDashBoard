"""Realtime payload shaping: pure functions, no network, no wx.

Port of the SCLogAnalyzer broadcast design (code map §3) in this
project's style. One broadcast event carries every player's state at
about 1 Hz; presence carries who is online. The panel's participant rows
are rebuilt from received envelopes, so everything here is dict in,
dict out and testable without a connection.

Envelope shape (received inside `payload`):

    {"username": handle, "timestamp": iso, "event_data": {...}}

`event_data` types: "ping" (liveness) and "player_state" (the row the
panel draws). The channel and event names default to values of our own
not SCLogAnalyzer's (code map §8 warning).
"""

import math
import re
import time
import unicodedata
from typing import NamedTuple

# Panel status vocabulary (helpers.overlay.panel STATUS_COLORS keys).
STATUS_DOWN = "DOWN"
STATUS_SEATED = "SEATED"
STATUS_ON_FOOT = "ON FOOT"
STATUS_DISABLED = "DISABLED"
STATUS_MISSILE = "MISSILE"  # incoming missile warning (a missile is locked on)
STATUS_UNDER_FIRE = "UNDER FIRE"
STATUS_QUANTUM = "QUANTUM"
STATUS_TUNNEL = "TUNNEL"  # of a jump gate
STATUS_LANDED = "LANDED"
STATUS_FLYING = "FLYING"
# Outside the game (2026-12-21): the main menu and the loading screen send no
# player, which is not DOWN. Keyed by helpers.overlay.state's phases.
STATUS_MENU = "MENU"
STATUS_LOADING = "LOADING"
PHASE_STATUS = {"menu": STATUS_MENU, "loading": STATUS_LOADING}


def participant_status(S) -> str:
    """The participant-row status word for one panel state."""
    outside = PHASE_STATUS.get(getattr(S, "phase", ""))
    if outside:
        return outside
    if S.dead:
        return STATUS_DOWN
    if S.seated:
        return STATUS_SEATED
    if not S.ship:
        return STATUS_ON_FOOT
    if S.disabled:
        return STATUS_DISABLED
    if getattr(S, "missile", False):
        return STATUS_MISSILE
    if S.under_fire:
        return STATUS_UNDER_FIRE
    if S.in_quantum:
        return STATUS_TUNNEL if S.in_tunnel else STATUS_QUANTUM
    if S.landed:
        return STATUS_LANDED
    return STATUS_FLYING


def mission_pair(mission):
    """(title, objective) for the broadcast; the objective is the last one not done."""
    if not mission:
        return None
    objectives = mission.get("objectives") or []
    todo = [o for o in objectives if not o[1]]
    objective = todo[-1][0] if todo else (objectives[-1][0] if objectives else "")
    return [mission.get("title") or "", objective]


def player_state_payload(S, handle: str) -> dict:
    """The `event_data` broadcast for one frame's state (about 1 Hz)."""
    payload = {
        "type": "player_state",
        "handle": handle,
        "shard": S.shard,
        "cls": S.cls,
        "faces": [round(face, 4) for face in S.faces],
        "hull": round(S.hull, 4),
        "health": round(S.health, 2),
        "status": participant_status(S),
        "mission": mission_pair(S.mission),
        "location": S.location,
        "crime_stat": S.crime_stat,
        "armistice": S.armistice,
        "game_mode": getattr(S, "game_mode", ""),
        "combat": combat_payload(S),
    }
    goal = spot_payload(getattr(S, "goal", None))  # where the contract takes place, when there is one
    if goal is not None:
        payload["goal"] = goal
    spot = spot_payload(getattr(S, "here", None))  # where I am, for the maps of the group
    if spot is not None:
        payload["spot"] = spot
    return payload


def presence_payload(handle: str) -> dict:
    return {"handle": handle, "status": "online"}


# Text from other clients is drawn on ONE overlay line, so it is kept to one
# line of at most PEER_TEXT_MAX characters, far more than any column shows.
# Final review of 2026-12-19: a non-text shard froze the overlay's redraw, a
# line break drew into the next participant's row, and a 12,000-character
# text stalled the wx main loop for ~0.4 s on every redraw.
PEER_TEXT_MAX = 120
MARKS_MAX = 2


def unpiled(text: str) -> str:
    """`text` with MARKS_MAX accents at most on each letter. They are drawn one over
    another: a pile of them climbs out of its line, over the hull, the mission and
    the pilots of everybody's overlay (2026-12-25, final review of the chat)."""
    kept, marks = [], 0
    for ch in text:
        marks = marks + 1 if unicodedata.category(ch) in ("Mn", "Me") else 0
        if marks <= MARKS_MAX:
            kept.append(ch)
    return "".join(kept)


def _text(value) -> str:
    """Peer text as one bounded line: "" unless it is a string, every run of
    whitespace (line breaks included) one space, at most PEER_TEXT_MAX characters,
    and no pile of accents."""
    if not isinstance(value, str):
        return ""
    return unpiled(" ".join(value.split())[:PEER_TEXT_MAX])


def peer_handle(value) -> str:
    """A peer's handle as one bounded line; "Unknown" when it is missing or not text."""
    return _text(value) or "Unknown"


def _mission(value):
    """(title, objective) from a peer's mission pair, or None without a usable title."""
    if not isinstance(value, (list, tuple)) or not value:
        return None
    title = _text(value[0])
    if not title:
        return None
    objective = _text(value[1]) if len(value) > 1 else ""
    return title, objective


# Numbers from other clients are kept in the range the row draws: a value
# that is not a number, not finite, or out of range must neither raise
# (realtime runs our callback inside its receive loop) nor draw outside its
# bar or column. Real ships send 1 or 4 shield faces; real CrimeStat is 0-5,
# and one digit keeps the CS tag inside its column.
PEER_FACES_MAX = 8
PEER_CRIME_STAT_MAX = 9


def _number(value, low: float, high: float) -> float:
    """A peer number clamped to [low, high]; text, bools, None, NaN and
    infinities read as `low`."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return low
    try:
        number = float(value)
    except OverflowError:  # an int too large for a float
        return low
    if not math.isfinite(number):
        return low
    return min(high, max(low, number))


def _faces(value) -> list:
    """Shield face levels in 0..1, at most PEER_FACES_MAX of them."""
    if not isinstance(value, (list, tuple)):
        return []
    return [_number(level, 0.0, 1.0) for level in value[:PEER_FACES_MAX]]


def _crime_stat(value) -> int:
    """A sane CrimeStat from any sender: 0..PEER_CRIME_STAT_MAX, else 0.
    Text reads as 0, like the other peer numbers (_number, review item 56)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    try:
        return min(PEER_CRIME_STAT_MAX, max(0, int(value)))
    except (TypeError, ValueError, OverflowError):  # NaN, infinity, huge ints
        return 0


# The combat part of the payload (the overlay's PVP mode, 2026-12-25): how a
# ship and its pilot are holding up. Whatever a peer sends is checked here with
# this module's own _text and _number, so it can neither raise nor draw outside
# its column; cm and each alarm come back as tuples.
# The warning lights that tell of the ship itself. Not RADR: it is not a damage light.
# The game's RADR goes red when somebody has the ship targeted, and stays red for the
# whole fight (2026-12-25, the user); in a recorded fight it was red on a ship that
# nobody had hit and hid what was damaged. It travels on its own instead: a ship's
# combat has one more key, "lock".
SYSTEMS = ("pwr", "wpn", "thr", "shld", "cool", "qdrv")
COMBAT_MODES = ("SCM", "NAV", "QT")
LEVELS = ("minor", "major")
SPEED_MAX = 9999    # a speed of at most four figures
CM_MAX = 999        # countermeasures: decoys and noises
ALARMS_READ = 32    # of a peer's list, which has four at most when it is honest
CREW_TEXT_MAX = 40  # a crew role is one short line
HIT_FACES = 4       # the sides a ship can be hit on


def combat_payload(S):
    """How this ship and pilot are holding up, for the group's PVP overlay.

    None outside the game or dead. In a ship: the mode (QT in quantum travel),
    the speed as an int, the boost to two decimals, the countermeasures, the
    alarms of SYSTEMS (the red ones first, four at most), the side hit in the
    last second, and whether somebody has the ship targeted (lock, the RADR
    light on its own). On foot: the EVA, the air and the crew role, the blood's
    oxygen when it is known, and the health's ceiling when it is not whole. The
    alarms come from panel.alarms, a local import: this module stays light.
    """
    if getattr(S, "phase", "") in ("menu", "loading") or S.dead:
        return None
    if S.ship:
        from ..overlay.panel import alarms  # local import: keeps this module light
        found = [(name, level) for name, level, _flash in alarms(S) if name in SYSTEMS]
        found.sort(key=lambda alarm: 0 if alarm[1] == "major" else 1)
        return {
            "mode": "QT" if S.in_quantum else S.mode,
            "speed": int(S.speed),
            "boost": round(S.boost, 2),
            "cm": [S.decoy, S.noise],
            "alarms": [[name, level] for name, level in found[:4]],
            "hit": _side_hit(S),
            # The RADR light on its own: red, steady or flashing, is somebody
            # who has the ship targeted; nothing else is.
            "lock": S.ann["radr"][0] == "major",
        }
    person, body = getattr(S, "person", None), {}
    if person is not None and person.oxygen is not None:
        body["oxygen"] = round(person.oxygen)
    if person is not None and round(person.ceiling) < 100:
        body["ceiling"] = round(person.ceiling)
    return {"eva": S.loco == 2, "air": S.breathable, "crew": S.crew, **body}


def _side_hit(S):
    """The side that lost shield in the last second. Not one with nothing left to
    lose: the tracker can only guess which of those is being hit, and the row shows
    that it is gone. Nor one of the ship the player was in before."""
    side = S.hit_face
    if side is None or S.hit_age > 1.0 or side >= len(S.faces) or S.faces[side] <= 0.001:
        return None
    return side


def _mode(value):
    return value if value in COMBAT_MODES else ""


def _speed(value) -> int:
    return int(_number(value, 0.0, SPEED_MAX))


def _cm(value):
    if not isinstance(value, (list, tuple)):
        return (0, 0)
    decoy = _number(value[0], 0.0, CM_MAX) if len(value) > 0 else 0.0
    noise = _number(value[1], 0.0, CM_MAX) if len(value) > 1 else 0.0
    return (int(decoy), int(noise))


def _alarms(value):
    """The known systems and levels, each once, the red ones first, four at
    most; anything else a peer can send is dropped."""
    if not isinstance(value, list):
        return []
    seen, out = set(), []
    for entry in value[:ALARMS_READ]:
        if not isinstance(entry, (list, tuple)) or len(entry) < 2:
            continue
        name, level = entry[0], entry[1]
        if name not in SYSTEMS or level not in LEVELS or name in seen:
            continue
        seen.add(name)
        out.append((name, level))
    out.sort(key=lambda alarm: 0 if alarm[1] == "major" else 1)
    return out[:4]


def _hit(value):
    return (value if isinstance(value, int) and not isinstance(value, bool)
            and 0 <= value < HIT_FACES else None)


def _crew_text(value) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:CREW_TEXT_MAX]


def _ship_combat(value):
    return {
        "mode": _mode(value.get("mode")),
        "speed": _speed(value.get("speed")),
        "boost": _number(value.get("boost"), 0.0, 1.0),
        "cm": _cm(value.get("cm")),
        "alarms": _alarms(value.get("alarms")),
        "hit": _hit(value.get("hit")),
        # Only what says so exactly: an older version sends none, and anything
        # else is nobody having them targeted.
        "lock": value.get("lock") is True,
    }


def _percent(value):
    """A percentage as a whole number from 0 to 100; None for what is no number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return None
    return int(_number(value, 0.0, 100.0))


def _person_combat(value):
    """The oxygen and the health's ceiling are there only when they came: an older version
    sends neither, and an oxygen that is not known is not an empty one."""
    eva, air = value.get("eva"), value.get("air")
    body = {key: _percent(value.get(key)) for key in ("oxygen", "ceiling")}
    return {
        "eva": eva if isinstance(eva, bool) else False,
        "air": air if isinstance(air, bool) else True,  # unknown air is no alarm
        "crew": _crew_text(value.get("crew")),
        **{key: figure for key, figure in body.items() if figure is not None},
    }


def _combat(value, has_ship):
    """A participant's combat part: the ship's or the person's keys, per the
    row's own ship; None when it is missing or not a dict."""
    if not isinstance(value, dict):
        return None
    return _ship_combat(value) if has_ship else _person_combat(value)


# The orders of a group's creator (2026-12-25): a member that follows them says so with the
# id of theirs in that group, and what their game answered to the last few.
FOLLOWER_ID = re.compile(r"[0-9a-f]{8}")
DID_MAX, DID_TEXT_MAX = 4, 40


def _follower(value) -> str:
    return value if isinstance(value, str) and FOLLOWER_ID.fullmatch(value) else ""


def _did(value) -> tuple:
    """((order id, answer), ...) of the last orders; what is not a pair of texts is dropped."""
    if not isinstance(value, list):
        return ()
    return tuple((_text(one[0])[:DID_TEXT_MAX], _text(one[1])[:DID_TEXT_MAX]) for one in value[:DID_MAX]
                 if isinstance(one, list) and len(one) == 2 and all(isinstance(part, str) for part in one))


# Somewhere on a planet or a moon (helpers.atlas.spots.Spot), as it goes to the group: the
# km from the centre of the body, for each player has the names in the game's language of
# theirs. Whether there is such a body, the atlas of whoever draws it says.
BODY_ID = re.compile(r"\w{1,64}")
KM_MAX = 100_000.0   # no planet is as large


def spot_payload(spot):
    """A spot as it travels, the km to ten metres; None when there is none."""
    if spot is None:
        return None
    sent = {"body": spot.body, "name": spot.name}
    if spot.km is not None:
        sent["km"] = [round(km, 2) for km in spot.km]
    return sent


def read_spot(value):
    """A peer's spot, or None: of what is no spot, nothing. Km that are not three figures of
    this side of the system leave the body alone."""
    from ..atlas.spots import Spot  # local import: keeps this module dependency-light
    if not isinstance(value, dict):
        return None
    body, name = value.get("body"), _text(value.get("name"))
    if not isinstance(body, str) or not BODY_ID.fullmatch(body) or not name:
        return None
    return Spot(body, name, _km(value.get("km")))


def _km(value):
    if not isinstance(value, (list, tuple)) or len(value) != 3 or any(isinstance(km, bool) or not isinstance(km, (int, float)) for km in value):
        return None
    if not all(-KM_MAX <= km <= KM_MAX for km in value) or not any(value):  # NaN is in no range
        return None
    return tuple(float(km) for km in value)


# A place to meet (plan 2026-12-27-meeting): a spot with its km on the ground and the moment
# it was set, by its author's clock. It travels inside its author's state, as the spot does.
MEET_AHEAD_S = 600.0  # no more than ten minutes ahead of this PC's clock
MEET_LASTS_S = 12 * 3600.0  # nor older than a long day of playing: everybody's map goes to it


class Meet(NamedTuple):
    """A meeting: where, and the moment it was set by its author's clock."""

    spot: tuple
    at: float


def meet_payload(meet) -> dict | None:
    """A meeting as it travels: its spot's as spot_payload does, and its moment."""
    sent = spot_payload(meet.spot)
    return None if sent is None else {**sent, "at": meet.at}


def read_meet(value, now=None):
    """A peer's meeting, or None: a spot with its km on the ground (one meets at a place), and
    a moment that is a number, no older than MEET_LASTS_S and no more than MEET_AHEAD_S ahead
    of `now`, or of this PC's clock when there is none."""
    spot = read_spot(value)
    if spot is None or spot.km is None:
        return None
    at = value.get("at")
    if isinstance(at, bool) or not isinstance(at, (int, float)):
        return None
    now = time.time() if now is None else now
    if not now - MEET_LASTS_S <= at <= now + MEET_AHEAD_S:  # as it comes: it may have hundreds of digits, and NaN is in no range
        return None
    return Meet(spot, float(at))


def participant_from_envelope(handle: str, event_data: dict) -> dict:
    """Rebuild a panel participant row from a received player_state.

    Clients older than the location fields send none of them: those rows
    get an unknown location, CrimeStat 0 and no armistice. Every text the
    row draws goes through _text and every number through _number, so
    whatever a peer sends stays one bounded line with bars in range.
    """
    from ..overlay.state import MENU_SHARD, ship_name  # local import: keeps this module dependency-light
    shard = _text(event_data.get("shard"))
    ship = ship_name(_text(event_data.get("cls")))
    return {
        "handle": peer_handle(handle),
        # a v0.1.2 peer at the menu still sends the menu's local_shard: nobody's shard
        "shard": "" if shard == MENU_SHARD else shard,
        "ship": ship,
        "cls": _text(event_data.get("cls")),  # the game's name for it, for its drawing
        "faces": _faces(event_data.get("faces")),
        "hull": _number(event_data.get("hull"), 0.0, 1.0),
        "health": _number(event_data.get("health"), 0.0, 100.0),
        "status": _text(event_data.get("status")) or STATUS_FLYING,
        "mission": _mission(event_data.get("mission")),
        "location": _text(event_data.get("location")),
        "crime_stat": _crime_stat(event_data.get("crime_stat")),
        "armistice": event_data.get("armistice") is True,
        "game_mode": _text(event_data.get("game_mode")),
        "combat": _combat(event_data.get("combat"), bool(ship)),
        "follow": _follower(event_data.get("follow")),
        "did": _did(event_data.get("did")),
        "goal": read_spot(event_data.get("goal")),
        "spot": read_spot(event_data.get("spot")),
        "meet": read_meet(event_data.get("meet")),
    }


def merge_participants(states, online, now, stale_after_s, own_handle):
    """The participant rows to draw right now.

    `states` maps handle -> (monotonic arrival, row); `online` the handles
    presence currently reports. Rows of the own handle, of handles no
    longer online, and of states older than `stale_after_s` are dropped.
    """
    rows = []
    for handle, (arrived, row) in states.items():
        if handle == own_handle or handle not in online:
            continue
        if now - arrived > stale_after_s:
            continue
        rows.append(row)
    return rows
