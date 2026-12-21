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
so this app never shares presence or broadcast traffic with
SCLogAnalyzer users on the same Supabase project (code map §8 warning).
"""

import base64
import json
import math

# Panel status vocabulary (helpers.overlay.panel STATUS_COLORS keys).
STATUS_DOWN = "DOWN"
STATUS_ON_FOOT = "ON FOOT"
STATUS_DISABLED = "DISABLED"
STATUS_MISSILE = "MISSILE"  # incoming missile warning (a missile is locked on)
STATUS_UNDER_FIRE = "UNDER FIRE"
STATUS_QUANTUM = "QUANTUM"
STATUS_LANDED = "LANDED"
STATUS_FLYING = "FLYING"
# Outside the game (2026-12-21): the main menu and the loading screen send no
# player, which is not DOWN. Keyed by helpers.overlay.state's phases.
STATUS_MENU = "MENU"
STATUS_LOADING = "LOADING"
PHASE_STATUS = {"menu": STATUS_MENU, "loading": STATUS_LOADING}


def supabase_url_from_key(api_key: str):
    """Derive https://<ref>.supabase.co from the anon key's JWT `ref` claim.

    Returns None for anything that is not a three-part JWT with a ref.
    """
    if not api_key:
        return None
    try:
        parts = api_key.split(".")
        if len(parts) != 3:
            return None
        payload = parts[1]
        payload += "=" * ((4 - len(payload) % 4) % 4)
        decoded = base64.urlsafe_b64decode(payload).decode("utf-8")
        ref = json.loads(decoded).get("ref")
        return f"https://{ref}.supabase.co" if ref else None
    except Exception:
        return None


PUBLISHABLE_PREFIX = "sb_publishable_"


def is_publishable_key(api_key: str) -> bool:
    """True for a new-style client key (sb_publishable_...), which is not a JWT."""
    return bool(api_key) and api_key.strip().startswith(PUBLISHABLE_PREFIX)


def resolve_supabase_url(api_key: str, url_override: str = ""):
    """The project URL: the configured one, else the legacy JWT's ref.

    A publishable key carries no project URL, so with one of those the URL
    must be configured (realtime.supabase_url); only a legacy anon JWT can
    still be decoded for its ref.
    """
    override = (url_override or "").strip().rstrip("/")
    if override:
        return override
    return supabase_url_from_key(api_key)


def participant_status(S) -> str:
    """The participant-row status word for one panel state."""
    outside = PHASE_STATUS.get(getattr(S, "phase", ""))
    if outside:
        return outside
    if S.dead:
        return STATUS_DOWN
    if not S.ship:
        return STATUS_ON_FOOT
    if S.disabled:
        return STATUS_DISABLED
    if getattr(S, "missile", False):
        return STATUS_MISSILE
    if S.under_fire:
        return STATUS_UNDER_FIRE
    if S.in_quantum:
        return STATUS_QUANTUM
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
    return {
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
    }


def presence_payload(handle: str) -> dict:
    return {"handle": handle, "status": "online"}


# Text from other clients is drawn on ONE overlay line, so it is kept to one
# line of at most PEER_TEXT_MAX characters, far more than any column shows.
# Final review of 2026-12-19: a non-text shard froze the overlay's redraw, a
# line break drew into the next participant's row, and a 12,000-character
# text stalled the wx main loop for ~0.4 s on every redraw.
PEER_TEXT_MAX = 120


def _text(value) -> str:
    """Peer text as one bounded line: "" unless it is a string, every run of
    whitespace (line breaks included) one space, at most PEER_TEXT_MAX characters."""
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:PEER_TEXT_MAX]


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


def participant_from_envelope(handle: str, event_data: dict) -> dict:
    """Rebuild a panel participant row from a received player_state.

    Clients older than the location fields send none of them: those rows
    get an unknown location, CrimeStat 0 and no armistice. Every text the
    row draws goes through _text and every number through _number, so
    whatever a peer sends stays one bounded line with bars in range.
    """
    from ..overlay.state import MENU_SHARD, ship_name  # local import: keeps this module dependency-light
    shard = _text(event_data.get("shard"))
    return {
        "handle": peer_handle(handle),
        # a v0.1.2 peer at the menu still sends the menu's local_shard: nobody's shard
        "shard": "" if shard == MENU_SHARD else shard,
        "ship": ship_name(_text(event_data.get("cls"))),
        "faces": _faces(event_data.get("faces")),
        "hull": _number(event_data.get("hull"), 0.0, 1.0),
        "health": _number(event_data.get("health"), 0.0, 100.0),
        "status": _text(event_data.get("status")) or STATUS_FLYING,
        "mission": _mission(event_data.get("mission")),
        "location": _text(event_data.get("location")),
        "crime_stat": _crime_stat(event_data.get("crime_stat")),
        "armistice": event_data.get("armistice") is True,
        "game_mode": _text(event_data.get("game_mode")),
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