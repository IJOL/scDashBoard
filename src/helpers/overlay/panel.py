"""The approved overlay panel: one compact window with everything.

Design decision of 2026-11-24 (user): "mucho más sucinto, un solo panel
para todo, nada de 3D y misiones de todos el que participe" — one panel,
own ship plus every participant with their mission, no 3D. It comes from
the trials of that month, redrawn here in the project style.

Design decision of 2026-12-19 (user): show my location, shard and combat
tags, and the same for every participant, each participant on ONE line
("las líneas de participantes no tengan el texto en 2 líneas"); a bigger
overlay is fine ("si tienes que hacer el overlay más grande, así sea").
So the panel is 840 px wide, the own block keeps its look, a location line
sits under it, and participant rows are single 21 px lines.

All coordinates are logical pixels at scale 1. The canvas is the
immediate-mode GDI+ canvas in canvas.py; the state is a PanelState from
state.py. `Changes` implements the coalescing required by revision.md:
the overlay redraws at a fixed rate only when the drawn values changed.
"""

import math
from typing import NamedTuple

from ..atlas.spots import far, surface_km
from .state import ANNUNCIATORS, CHAT_LINES, FACE_NAMES, MeetLine, PHASE_GAME, PHASE_LOADING, PHASE_MENU, mode_tag, short_shard

# --- geometry ----------------------------------------------------------------

W = 840
OWN_H = 84       # own ship block
LOCATION_H = 18  # own location, combat tags and shard
MISSION_H = 19   # own mission line
ROW_H = 21       # one participant row, a single line
ORDERS_H = 21    # the orders' line, in a group that takes them (orders_line.py)
WAY_H = 21       # the way back to a saved spot, while there is one (way_line.py)
EVENT_H = 18     # event line
NO_EVENT_H = 3   # the panel's end without one
MAX_PARTICIPANTS = 8
HMAX = OWN_H + LOCATION_H + MISSION_H + ROW_H * MAX_PARTICIPANTS + EVENT_H

# Participant row columns: (x, width) on one text line. Measured with the
# GDI+ canvas: "ARM" 20.8 px and "CS 5" 20.5 px at size 10 bold, and the
# short shard "euw1b-230" 53 px at size 11, so both tags fit between the
# location and a shard cut to 60 px.
COL_HANDLE = (25, 96)
COL_SHIP = (126, 70)
COL_BARS = (200, 70)
COL_STATUS = (278, 70)
COL_MISSION = (354, 220)
COL_LOCATION = (582, 130)
COL_TAGS = 716
COL_SHARD_W = 60

# The compact layout (2026-12-19, user: "una disposición nueva sin bajar
# tamaños ni cambiar escalas"): half the width, the same font sizes. Its
# own block is two lines; participant rows keep handle, status, location,
# tags and shard.
CW = 420
COMPACT_OWN_H = 48
CHMAX = COMPACT_OWN_H + LOCATION_H + MISSION_H + ROW_H * MAX_PARTICIPANTS + EVENT_H
COMPACT_BARS = (200, 70)
CCOL_HANDLE = (25, 92)
CCOL_STATUS = (122, 70)
CCOL_LOCATION = (197, 96)
CCOL_TAGS = 298
CCOL_SHARD_W = 56

# --- palette -------------------------------------------------------------------

CYAN = (53, 224, 255)
AMBER = (255, 176, 0)
RED = (255, 59, 48)
GREEN = (60, 230, 138)
TEXT = (224, 238, 245)
DIM = (126, 152, 166)
DARK = (7, 11, 17)
WHITE = (255, 255, 255)

FACE_ANGLE = [0, 180, 270, 90]  # front, rear, left, right

SHORT_SHIPS = {"AVENGER TITAN": "TITAN", "CONSTELLATION TAURUS": "TAURUS"}

STATUS_COLORS = {
    "UNDER FIRE": RED, "MISSILE": RED, "DISABLED": RED, "DOWN": RED,
    "QUANTUM": CYAN, "TUNNEL": CYAN, "FLYING": CYAN, "LANDED": GREEN, "ON FOOT": DIM,
    "SEATED": DIM, "MENU": DIM, "LOADING": DIM,
}
# A peer outside the game (main menu, loading screen): no bars, no mode tag.
PHASE_STATUSES = ("MENU", "LOADING")

# kind -> (prefix word, color); empty word means the text stands alone
EVENT_STYLES = {
    "downed": ("", RED), "respawn": ("", GREEN),
    "kill": ("Destroyed", RED), "payment": ("Payment", GREEN),
    "mission_complete": ("", GREEN), "objective_complete": ("Done:", GREEN),
    "contract_accepted": ("Accepted:", AMBER), "objective_new": ("New:", AMBER),
    "ship_destroyed": ("Lost", RED), "repair": ("", GREEN),
    "hangar_granted": ("", GREEN), "hangar_queue": ("", AMBER),
}
EVENT_LINE_MAX_AGE_S = 8.0

# The group's chat, under the pilots (2026-12-25, user): the last messages, each for a
# while, and the line being written. They go under what the overlay's corner holds, so
# your own block does not move for them; the bitmap has room for them all.
CHAT_SHOW_S = 15.0
CHAT_FADE_S = 2.0
CHAT_LINE_H = 19
CHAT_GAP_H = 4
BOX_H = 30
CHAT_MAX_H = CHAT_GAP_H + CHAT_LINES * CHAT_LINE_H + BOX_H
BITMAP_H = HMAX + ORDERS_H + WAY_H + CHAT_MAX_H
CHAT_NAME = (25, 96)
CHAT_TEXT_X = 126
MEET_WORDS_X = CHAT_TEXT_X + 12  # a meeting's words, after the ring with its dot (plan 2026-12-27-meeting)
MAP_H = {W: 252, CW: 262}   # the map, in each layout, while it is open
# The line being written: its frame and what its keys do are drawn here, and the words go in
# a window of their own over box_rect (chat_box.py), for it has the keyboard.
BOX_WORDS = (31, 18)        # x, height
BOX_HINT = "ENTER sends \u00b7 ESC closes"
BOX_WORDS_MIN = 130         # what a long reason leaves them
MISSION_EVENTS = ("contract_accepted", "objective_new", "objective_complete", "mission_complete", "payment")

# The overlay's mode (`overlay.mode`): with the missions, or without them and with
# how the group is holding up (pvp.py). The overlay puts it on the state it draws.
PVE, PVP = "pve", "pvp"

# Where a contract takes place (design of 2026-12-27, section 3): a ring with its dot, and
# the words. Amber on my line, the colour of the title on the rows.
RING_R, RING_STROKE, RING_DOT = 3.6, 1.3, 1.3
RING_X, RING_Y = 9, 4        # the ring's centre: so far before its words, and above their baseline
MARK_AIR = 20                # from the words before a mark to its own: the ring is in it
WORDS_KEEP = {W: 330, CW: 200}  # of my line for the mission's words, however long the mark is
SEPARATOR = "  >  "         # between a contract's title and its objective
PLACE_MIN = 30               # a name cut to less than this says nothing
ROW_TITLE = (214, 170, 84)
RING_SIZE, SIGN_SIZE = 19, 10  # the figure in the compass or in the health's ring, and its %
ROW_TITLE_PART = 0.4         # of a row's column for the title, when the place needs the rest


def A(color, alpha=1.0):
    """Clamped (r, g, b, a) with a in 0..1."""
    return (color[0], color[1], color[2], max(0.0, min(1.0, alpha)))


def blink(t, hz=2.0, duty=0.55):
    return (t * hz) % 1.0 < duty


def pulse(t, hz=1.6):
    return 0.5 + 0.5 * math.sin(t * hz * 2 * math.pi)


def polar(cx, cy, radius, deg):
    angle = math.radians(deg - 90)
    return cx + radius * math.cos(angle), cy + radius * math.sin(angle)


def level_color(value):
    return CYAN if value > 0.6 else (AMBER if value > 0.25 else RED)


def hull_color(value):
    return GREEN if value > 0.75 else (AMBER if value > 0.4 else RED)


def fit(canvas, s, size, width, weight=400):
    """Ellipsize `s` so it fits `width` pixels. The letter where it is cut is looked for by
    halves: a line of everybody's names may have thousands."""
    if canvas.text_width(s, size, weight) <= width:
        return s
    fits, over = 0, len(s)
    while over - fits > 1:
        middle = (fits + over) // 2
        if canvas.text_width(s[:middle] + "...", size, weight) <= width:
            fits = middle
        else:
            over = middle
    return s[:fits].rstrip() + "..."


def fit_place(canvas, place, size, width, weight=400):
    """A place as the overlay writes it (review item 329): whole when it fits; when
    it does not, only what comes after its last " › " — the most specific part, where
    the pilot is rather than which system — itself cut by `fit` when that is too long
    as well. "-" without a place."""
    if not place:
        return "-"
    if canvas.text_width(place, size, weight) <= width:
        return place
    tail = place.rsplit(" › ", 1)[-1]  # after the last separator: the innermost name
    return fit(canvas, tail or place, size, width, weight)


# --- content derived from the state -------------------------------------------

def alarms(S):
    """Active alarms only. WPN and SHLD sit at "minor" whenever they are
    powered, and THR is "major" during every quantum jump: those are normal."""
    out = []
    for name in ANNUNCIATORS:
        level, flashing = S.ann[name]
        if level not in ("minor", "major"):
            continue
        if name in ("wpn", "shld") and level == "minor":
            continue
        if name == "thr" and S.in_quantum:
            continue
        out.append((name, level, flashing))
    return out


def _view(S) -> str:
    return getattr(S, "view", PVE)


def in_pvp(S) -> bool:
    return _view(S) == PVP


def event_line(S):
    """The newest event still worth showing, or None; in PVP no mission's."""
    for age, kind, text in S.events:
        if in_pvp(S) and kind in MISSION_EVENTS:
            continue
        if kind in EVENT_STYLES and age < EVENT_LINE_MAX_AGE_S:
            word, color = EVENT_STYLES[kind]
            return f"{word} {text}".strip(), color, age
    return None


def chat_lines(S) -> list:
    """The messages that show now, the oldest first: the group's, (at, handle, text, own,
    lost), and the meetings once told, MeetLine, together."""
    lines = [line for line in getattr(S, "chat", ()) if S.t - line[0] < CHAT_SHOW_S]
    lines += [line for line in getattr(S, "meet_lines", ()) if S.t - line[0] < CHAT_SHOW_S]
    return sorted(lines, key=lambda line: line[0])[-CHAT_LINES:]  # there is room for so many, whatever they are


def writing(S) -> bool:
    """Whether the player is writing to the group."""
    return bool(getattr(S, "writing", False))


def _said_height(S) -> int:
    lines = len(chat_lines(S))
    return CHAT_GAP_H + CHAT_LINE_H * lines if lines else 0


def chat_height(S) -> int:
    """What the group said, and the line being written."""
    return _said_height(S) + (BOX_H if writing(S) else 0)


def orders_height(S) -> int:
    """The line about the orders: only while one is in a group that takes them."""
    return ORDERS_H if getattr(getattr(S, "orders", None), "role", "") else 0


def way_height(S) -> int:
    """The line of the way back to a saved spot, under the orders."""
    return WAY_H if getattr(S, "way", None) is not None else 0


def map_height(S, compact: bool = False) -> int:
    """The map's band, under the pilots and the orders and above the messages: only while it
    is open. map_panel.py draws what is in it."""
    return MAP_H[CW if compact else W] if getattr(S, "map", None) is not None else 0


def _chat_alpha(S, at) -> float:
    """Whole until its last CHAT_FADE_S seconds; then it goes out in eight steps."""
    left = min(1.0, (CHAT_SHOW_S - (S.t - at)) / CHAT_FADE_S)
    return max(0.2, math.ceil(left * 8) / 8)


def in_game(S) -> bool:
    """Whether the game is in play: not at the main menu, not loading."""
    return getattr(S, "phase", PHASE_GAME) == PHASE_GAME


def own_block_height(S, compact: bool = False) -> int:
    """The own block's height: none at the main menu or while loading (the
    game sends no player there; 2026-12-21, user: no PILOT DOWN for a usual
    place), the full or compact block in game."""
    if not in_game(S):
        return 0
    return COMPACT_OWN_H if compact else OWN_H


PHASE_WORDS = {PHASE_MENU: "MENU", PHASE_LOADING: "LOADING"}


def phase_tag(S) -> str:
    """`<install> · MENU` or `<install> · LOADING` outside the game, where the
    shard goes (the menu's shard is only local_shard); `MENU` / `LOADING`
    without an install; "" in game. The overlay puts the install on the state."""
    word = PHASE_WORDS.get(getattr(S, "phase", PHASE_GAME), "")
    if not word:
        return ""
    install = (getattr(S, "install", "") or "").strip()
    return f"{install} \u00b7 {word}" if install else word


def _above_rows(S) -> int:
    """What goes between my location and the pilots: my mission, or in PVP the
    names of the columns, when there is a pilot to read under them."""
    if not in_pvp(S):
        return MISSION_H
    from .pvp import HEAD_H  # pvp.py is made of this module's pieces
    return HEAD_H if S.participants else 0


def shown_pilots(S) -> list:
    """The pilots with a row: Everyone has no limit of them, and the bitmap has room
    for MAX_PARTICIPANTS, with the group's messages under them."""
    return S.participants[:MAX_PARTICIPANTS]


def _box_says(S, width):
    """(what the box says at its right, its colour, its width): what the keys do, or
    why the last line was not taken."""
    note = getattr(S, "chat_note", "")
    text, colour = (note, AMBER) if note else (BOX_HINT, DIM)
    canvas = _measure()
    text = fit(canvas, text, 10, width - 28 - BOX_WORDS[0] - BOX_WORDS_MIN, 600)
    return text, colour, canvas.text_width(text, 10, 600)


def map_top(S, compact: bool = False) -> int:
    """Where the map's band begins: under the pilots and the orders."""
    return own_block_height(S, compact) + LOCATION_H + _above_rows(S) + ROW_H * len(shown_pilots(S)) + orders_height(S) + way_height(S)


def box_rect(S, compact: bool = False):
    """(x, y, w, h) of the words being written, in logical pixels: what the box's own
    window covers."""
    width, (x, tall) = CW if compact else W, BOX_WORDS
    top = map_top(S, compact) + map_height(S, compact) + _said_height(S)
    return x, top + 5, width - 28 - math.ceil(_box_says(S, width)[2]) - x, tall


def height(S, compact: bool = False):
    """Panel height in logical pixels for the current state."""
    return map_top(S, compact) + map_height(S, compact) + chat_height(S) + (EVENT_H if event_line(S) else NO_EVENT_H)


def settled_height(S, compact: bool = False) -> int:
    """The height that the overlay's corner holds: with the event's line, there or
    not, and without the messages, so that neither moves anything."""
    return height(S, compact) - chat_height(S) + (0 if event_line(S) else EVENT_H - NO_EVENT_H)


ALERT_STATUSES = ("UNDER FIRE", "MISSILE")


def participant_shard_color(own_shard: str, other: str):
    """Amber when a participant is on another shard than mine (both known)."""
    return AMBER if own_shard and other and own_shard != other else DIM


def own_shard(S) -> str:
    """My shard for the comparison with the group's: only in game. At the main
    menu the game's shard is only local_shard, which no peer is on."""
    return S.shard if in_game(S) else ""


def tags(armistice: bool, crime_stat: int, short: bool = False):
    """[(text, color)]: armistice in green, CrimeStat amber (1-2) or red (3+)."""
    out = []
    if armistice:
        out.append(("ARM" if short else "ARMISTICE", GREEN))
    if crime_stat:
        out.append((f"CS {crime_stat}", AMBER if crime_stat < 3 else RED))
    return out


def own_bars(S):
    """The own block's three bars, [(label, value 0..1, color)]: HULL, BOOST
    and H2 in a ship; on foot HEALTH, FOOD (hunger) and DRINK (thirst), each
    on its own. The blood oxygen is not one: it reads 100 nearly always."""
    if S.ship:
        return [
            ("HULL", S.hull, hull_color(S.hull)),
            ("BOOST", S.boost, AMBER if S.boost_on or S.boost < 0.3 else CYAN),
            ("H2", S.h2, CYAN if S.h2 > 0.25 else RED),
        ]
    food, drink = S.hunger / 100, S.thirst / 100
    return [
        ("HEALTH", S.health / 100, hull_color(S.health / 100)),
        ("FOOD", food, CYAN if food > 0.3 else AMBER),
        ("DRINK", drink, CYAN if drink > 0.3 else AMBER),
    ]


def own_chips(S):
    """[(text, color)] for the own block's chip row on foot: NO AIR where the
    air cannot be breathed, so the helmet is needed; whether it is on, which only the
    Game.log says (S.helmet, None when it is not known), in red when it is off there;
    the blood's oxygen once it is under 95 (the design of
    2026-12-27: it reads 100 nearly always, so it gets no cell), and the
    intoxication, amber at 1 and red over it. In a ship none of them shows, as
    NO AIR does not."""
    if S.ship or S.dead:
        return []
    out = []
    airless, helmet = not getattr(S, "breathable", True), getattr(S, "helmet", None)
    if helmet is not None and not helmet["on"] and airless:
        out.append(("NO HELMET", RED))
    if airless:
        out.append(("NO AIR", AMBER))
    if helmet is not None and helmet["on"]:
        out.append(("HELMET ON", GREEN))
    elif helmet is not None and not airless:
        out.append(("HELMET OFF", DIM))
    person = getattr(S, "person", None)
    oxygen = getattr(person, "oxygen", None)
    if oxygen is not None and oxygen < 95:
        out.append((f"O2 {round(oxygen)}", AMBER))
    drunk = getattr(person, "drunk", 0) or 0
    if drunk:
        out.append(("INTOXICATED", AMBER if drunk == 1 else RED))
    return out


def participant_tags(p):
    """[(text, color)] of a participant row: its game mode's tag first (AC,
    MENU), then the short ARM and CS tags. Next to a MENU or LOADING status
    the MENU tag would repeat it and is left out; AC stays (a peer loading
    into Arena Commander still says where they are going)."""
    out = []
    tag = mode_tag(p.get("game_mode") or "")
    if tag and not (tag == "MENU" and p.get("status") in PHASE_STATUSES):
        out.append((tag, CYAN))
    out.extend(tags(bool(p.get("armistice")), p.get("crime_stat") or 0, short=True))
    return out


def replay_tag(S) -> str:
    """The REPLAY tag while a capture plays in the app, with the speed when it
    is not 1x; "" for live data. The pause is drawn as two bars after it."""
    if not S.replay:
        return ""
    return "REPLAY" if S.replay_speed == 1 else f"REPLAY {S.replay_speed:g}\u00d7"


PAUSE_W = 9  # the two pause bars after the REPLAY tag


def health_ceiling(S) -> int:
    """The most that the pilot's health can reach, as it reads: 100 when nothing
    keeps it down."""
    return round(getattr(getattr(S, "person", None), "ceiling", 100.0))


def status_line(S):
    """The one sentence that matters right now, and its colour."""
    if S.dead:
        return "PILOT DOWN", RED
    if not S.ship:
        word = "SEATED" if S.seated else "EVA" if S.loco == 2 else "ON FOOT"
        ceiling = health_ceiling(S)
        if ceiling < 100:  # what lowers it has not been seen in play yet: it says what the game says
            return f"{word} - MAX HEALTH {ceiling}", AMBER
        return word, DIM
    if S.disabled:
        return "SHIP DISABLED - POWER PLANT OFFLINE", RED
    if S.missile:
        return "MISSILE" if getattr(S, "missile_coming", False) else "LOCKED", RED
    if S.under_fire and S.nav_shields_off:
        return "SHIELDS OFF IN NAV - SWITCH TO SCM", RED
    if S.under_fire:
        parts = [
            f"{FACE_NAMES[k]} DOWN"
            for k, face in enumerate(S.faces)
            if S.n == 4 and face <= 0.005
        ]
        if S.tz is not None and S.n == 4:
            parts.append(f"{FACE_NAMES[S.tz_face]} 0 IN {S.tz:.0f}s")
        elif S.hit_face is not None and S.n == 4 and S.faces[S.hit_face] > 0.005:
            parts.append(f"HIT {FACE_NAMES[S.hit_face]} {S.faces[S.hit_face] * 100:.0f}")
        if not parts:
            parts = [f"UNDER FIRE - SHIELD {S.shield * 100:.0f}"]
        return " - ".join(parts[:2]), RED
    if S.in_tunnel:
        return "JUMP TUNNEL", CYAN
    if S.in_quantum:
        qt = S.qt or {}
        parts = ["QT"] + ([qt["dest"]] if qt.get("dest") else [])
        distance = qt.get("dist")
        if distance is not None:
            if distance >= 1e9:
                parts.append(f"{distance / 1e9:.1f} Gm")
            elif distance >= 1e6:
                parts.append(f"{distance / 1e6:.0f} Mm")
            else:
                parts.append(f"{distance / 1e3:.0f} km")
        if qt.get("eta") is not None:
            parts.append(f"{int(qt['eta'] // 60)}:{int(qt['eta'] % 60):02d}")
        return " - ".join(parts) if len(parts) > 1 else "QUANTUM TRAVEL", CYAN
    if S.ship and S.qt and S.qt["state"] == "QUANTUM_TRAVEL_STATE_ALIGNING":
        return f"QT ALIGNING {S.qt['dest']}".strip(), CYAN
    if S.nav_shields_off:
        return "SHIELDS OFF (NAV)", AMBER
    if S.faces and min(S.faces) < 0.98 and max(S.rates[:len(S.faces)]) > 0.004:
        return f"SHIELDS RECHARGING {min(S.faces) * 100:.0f}", CYAN
    if S.hull < 0.6:
        return f"HULL DAMAGED {S.hull * 100:.0f}", AMBER
    return ("LANDED", GREEN) if S.landed else ("NOMINAL", DIM)


def g_text(S) -> str:
    """The G meter; not in the tunnel of a jump gate, where it says up to 200."""
    return "G --" if S.in_tunnel else f"G {S.g:.1f}"


def time_left(S):
    """How long the contract has left, (text, color), or None: a contract
    without a limit, one whose end has gone, one over a hundred hours away, a
    capture played later (no time of day) and PVP, which shows no mission, all
    say nothing. Amber under ten minutes, red under two."""
    if in_pvp(S):
        return None
    ends = (getattr(S, "mission", None) or {}).get("ends")
    wall = getattr(S, "wall", None)
    if ends is None or wall is None:
        return None
    left = ends - wall
    if left <= 0 or left > 360000:
        return None
    total = int(left)
    hours, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, 60)
    text = f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"
    color = RED if left < 120 else AMBER if left < 600 else DIM
    return text, color


# --- telemetry status, drawn while there is no live data ------------------------
# 2026-12-19 (user): with the game closed the overlay stayed empty and the
# connection error only reached the log. Without live data the overlay shows
# the telemetry state (helpers.core.telemetry_client statuses) instead.

TELEMETRY_TITLES = {
    "UNAVAILABLE": "GAME NOT REACHABLE",
    "UNAUTHENTICATED": "WRONG OR MISSING PASSPHRASE",
    "RESOURCE_EXHAUSTED": "TOO MANY WRONG PASSPHRASES",
    "LOCAL": "TELEMETRY CLIENT ERROR",
}
STATUS_H = 26       # the state line
STATUS_HINT_H = 18  # the hint line under it, when there is one


def telemetry_status_lines(status):
    """(title, color, hint) for a telemetry status dict, or for None when
    nothing has been heard yet."""
    status = status or {}
    state = status.get("state")
    if state == "connecting":
        return f"CONNECTING TO {status.get('target') or '?'}", CYAN, ""
    if state == "connected":
        return "CONNECTED, WAITING FOR DATA", CYAN, ""
    if state == "error":
        code = status.get("code") or "UNKNOWN"
        title = TELEMETRY_TITLES.get(code, "TELEMETRY ERROR")
        return f"{title} ({code})", RED, status.get("hint") or status.get("details") or ""
    if state == "stopped":
        return "TELEMETRY STOPPED", DIM, ""
    return "WAITING FOR TELEMETRY", DIM, ""


_measure_canvas = None


def _measure():
    """A canvas used only to measure text widths; created lazily."""
    global _measure_canvas
    if _measure_canvas is None:
        from .canvas import GdipCanvas  # lazy: the panel stays toolkit-free
        _measure_canvas = GdipCanvas(W, HMAX)
    return _measure_canvas


def hint_lines(c, hint, width):
    """The hint wrapped to `width`: one line at the full layout, up to two
    at the compact one, never an ellipsis (review item 44)."""
    if not hint:
        return []
    limit = width - 37
    if c.text_width(hint, 11, 400) <= limit:
        return [hint]
    lines, current = [], ""
    for word in hint.split():
        candidate = f"{current} {word}".strip()
        if current and c.text_width(candidate, 11, 400) > limit:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    if len(lines) > 2:
        lines = [fit(c, line, 11, limit) for line in lines[:2]]
    return lines


def status_height(status, width=W):
    """Height of the status panel: one line, plus one per hint line."""
    _title, _color, hint = telemetry_status_lines(status)
    lines = hint_lines(_measure(), hint, width) if hint else []
    return STATUS_H + STATUS_HINT_H * len(lines)


class Changes:
    """Tells whether the panel would look any different from the last time
    it was drawn.

    Values are rounded to what the eye can see; noisy numbers (speed, g)
    refresh five times per second instead of every frame. This is the
    coalescing the overlay requires: redraw from the latest frame at a
    fixed rate, and only when the drawn values change. One serves one layout:
    the compact one shows less.
    """

    def __init__(self, compact=False):
        self.compact = compact
        self.last = None
        self.held = None
        self.held_at = -1e9

    def visible(self, S):
        t = S.t
        if t - self.held_at >= 0.2 or t < self.held_at:
            self.held = (
                round(S.speed), g_text(S),
                round(S.boost * 100), round(S.h2 * 100),
                self._figures(S),
            )
            self.held_at = t
        any_fire = any(p["status"] in ALERT_STATUSES for p in S.participants)
        flashing = S.ship and any(
            on_flash and level in ("minor", "major")
            for level, on_flash in S.ann.values()
        )
        # LOCKED and MISSILE are the red status lines that the other `hot`
        # conditions do not cover, and they blink too.
        hot = (S.ship and S.under_fire) or S.dead or S.disabled or S.missile
        event = event_line(S)
        signature = (
            getattr(S, "phase", PHASE_GAME), getattr(S, "install", ""),
            S.ship, S.dead, S.name, S.mode, S.in_quantum, S.boost_on,
            S.hit_face, S.hit_face is not None and S.hit_age < 0.35,
            round(S.hull * 100),
            tuple(round(v * 50) for v in S.faces),
            self.held, round(S.health), S.decoy, S.noise,
            getattr(S, "handle", ""),
            health_ceiling(S),
            tuple(own_chips(S)),
            self._of_the_place(S),
            status_line(S),
            tuple(alarms(S)) if S.ship else (
                round(S.hunger), round(S.thirst), S.breathable, str(getattr(S, "helmet", None))
            ),
            (blink(t, 2.2), blink(t, 2.2, 0.75)) if hot or any_fire or flashing else 0,
            blink(t, 4) if S.under_fire else 0,
            round(pulse(t, 2) * 4) if S.under_fire and any(v <= 0.01 for v in S.faces) else 0,
            (event[0], round(min(1.0, event[2] / 0.25) * 4),
             round(max(0.0, event[2] - 7) * 4)) if event else None,
            *self._of_the_mode(S),
            self._of_the_orders(S), getattr(S, "way", None),
            tuple((line, _chat_alpha(S, line[0])) for line in chat_lines(S)), writing(S), getattr(S, "chat_note", ""),
            S.location, S.shard, S.crime_stat, S.armistice, S.missile, getattr(S, "missile_coming", False),
            time_left(S),
            self._of_the_marks(S),
            self._of_the_jump(S),
            getattr(S, "map", None),  # a value: the same one is not drawn again
            S.replay, S.replay_speed, S.replay_paused,
            tuple(
                (p["handle"], p["ship"],
                 tuple(round(v * 20) for v in p["faces"]),
                 round(p["hull"] * 42), round(p["health"]),
                 p["status"],
                 p["location"], p["shard"], p["crime_stat"], p["armistice"])
                for p in S.participants
            ),
        )
        if signature == self.last:
            return False
        self.last = signature
        return True

    def _of_the_orders(self, S):
        if not orders_height(S):
            return None
        from .orders_line import says  # made of this module's pieces
        return says(S, self.compact)

    @staticmethod
    def _of_the_jump(S):
        """Where the ship is along its jump, by steps, and whether the planet is there."""
        if getattr(S, "jump", None) is None:
            return None
        from .jump import steps  # made of this module's pieces
        return steps(S), getattr(S, "disc", None) is not None

    @staticmethod
    def _of_the_place(S):
        """What the pilot's cells say that changes seldom: whose law it is, and the
        balance when it shows."""
        person = getattr(S, "person", None)
        if S.ship or person is None:
            return None
        return person.law, person.lawless, person.balance if getattr(S, "show_balance", True) else None

    @staticmethod
    def _figures(S):
        """The numbers that move all the time, as the eye reads them; in a ship
        there are none, and foot.py draws the pilot's."""
        if S.ship:
            return ()
        from . import foot  # made of this module's pieces
        return foot.figures(S)

    def _of_the_mode(self, S):
        """What only one of the two modes shows."""
        if in_pvp(S):
            from .pvp import signature
            return PVP, tuple(signature(p, self.compact) for p in S.participants)
        return PVE, str(S.mission), tuple(p["mission"] for p in S.participants)

    def _of_the_marks(self, S):
        """What the marks say. The compact rows have none, and PVP shows no mission."""
        if in_pvp(S):
            return None
        return contract_mark(S), None if self.compact else tuple(pilot_mark(S, p) for p in shown_pilots(S))


# --- drawing --------------------------------------------------------------------

def percent(c, cx, y, value, color):
    """A figure in the middle of its ring, large and with its sign: the first thing that is looked
    for (2026-12-28, user, after gutiforall's panel)."""
    number = f"{value:.0f}"
    wide, sign = c.text_width(number, RING_SIZE, 700), c.text_width("%", SIGN_SIZE, 700)
    left = cx - (wide + sign) / 2
    c.text(left, y, number, RING_SIZE, A(color), "l", 700)
    c.text(left + wide, y, "%", SIGN_SIZE, A(color, 0.85), "l", 700)


def _compass(c, S, cx, cy):
    """Shield compass around the hull number. On foot there is a health ring
    instead, and foot.py draws it."""
    t = S.t
    radius, stroke = 27, 6
    shields_off = S.nav_shields_off or S.disabled
    if S.n == 4:
        sectors = [(FACE_ANGLE[k], 76, S.faces[k], k) for k in range(4)]
    elif S.n == 1:
        sectors = [(0, 350, S.faces[0], 0)]
    else:
        sectors = []
    for angle, span, level, face_index in sectors:
        hit = S.hit_face == face_index and S.hit_age < 0.35
        c.arc(cx, cy, radius, angle - span / 2, span, A(CYAN, 0.16), stroke)
        if level > 0.01:
            color = WHITE if hit else (DIM if shields_off else level_color(level))
            c.arc(
                cx, cy, radius, angle - span * level / 2, span * level,
                A(color), stroke,
                glow=(5, A(RED if hit else level_color(level), 0.6)),
            )
        else:
            color = A(AMBER, 0.7) if shields_off and not S.under_fire else \
                A(RED, 0.45 + 0.55 * pulse(t, 2))
            segments = 3 if S.n == 4 else 9
            for q in range(segments):
                step = span / segments
                c.arc(cx, cy, radius,
                      angle - span / 2 + (q + 0.22) * step, step * 0.56, color, 3)
        if S.under_fire and (S.hit_face == face_index or S.n == 1):
            bases = [angle] if S.n == 4 else [0, 90, 180, 270]
            for base in bases:
                p0 = polar(cx, cy, 38, base - 8)
                p1 = polar(cx, cy, 33, base)
                p2 = polar(cx, cy, 38, base + 8)
                c.poly([p0, p1, p2], A(RED, 0.95 if blink(t, 4) else 0.5), None, 0, True)

    hull_color_value = (
        RED if S.disabled else (TEXT if S.hull > 0.9 else hull_color(S.hull))
    )
    percent(c, cx, cy + 6.5, S.hull * 100, hull_color_value)


def _own(c, S):
    """Own ship block: compass, name, mode, speed, bars, alarms, status. On
    foot the block is the pilot's, and foot.py draws it."""
    if not S.ship:
        from . import foot  # made of this module's pieces
        foot.own(c, S)
        return
    t = S.t
    x0 = 82
    x_right = W - 12
    _compass(c, S, 41, 42)
    c.text(x0, 21, S.name, 13, A(TEXT), "l", 600)
    mode = "QT" if S.in_quantum else (S.mode or "-")
    mode_color = AMBER if S.mode == "NAV" and not S.in_quantum else CYAN
    c.rect(x_right - 31, 10, 31, 14, A(mode_color, 0.16), A(mode_color, 0.75), 1, 2)
    c.text(x_right - 15.5, 21, mode, 11, A(mode_color), "c", 600)
    c.text(
        x_right - 38, 21,
        "--" if S.in_quantum else f"{S.speed:.0f} m/s",
        12, A(AMBER if S.boost_on else TEXT), "r", 600,
    )
    for i, (label, value, color) in enumerate(own_bars(S)):
        x = x0 + i * 95
        c.text(x, 36, label, 10, A(DIM), "l", 600)
        c.text(x + 86, 36, f"{value * 100:.0f}", 11, A(TEXT), "r", 600)
        c.rect(x, 40, 86, 3, A(color, 0.18))
        if value > 0.005:
            c.rect(x, 40, 86 * min(1, value), 3, A(color))
    x = x0
    for name, level, flashing in alarms(S):
        color = AMBER if level == "minor" else RED
        width = 29 if len(name) < 4 else 33
        if x + width > x_right - 92:
            break
        # RADR is not a damage light: it says somebody has you targeted, so
        # it is written TGT, in both halves of its flash; the others keep
        # their names.
        word = "TGT" if name == "radr" else name.upper()
        if not flashing or blink(t, 2.2):
            c.rect(x, 49, width, 13, A(color, 0.92), None, 0, 2)
            c.text(x + width / 2, 59, word, 10, A(DARK), "c", 700)
        else:
            c.rect(x, 49, width, 13, None, A(color, 0.7), 1, 2)
            c.text(x + width / 2, 59, word, 10, A(color, 0.7), "c", 700)
        x += width + 3
    c.text(
        x_right, 59, f"{g_text(S)}   CM {S.decoy}/{S.noise}", 11,
        A(DIM if S.decoy > 8 else AMBER), "r", 600,
    )
    if getattr(S, "jump", None) is not None:
        from . import jump  # made of this module's pieces
        jump.draw(c, S)
    text, color = status_line(S)
    urgent = color == RED
    c.text(
        x0, 77, text, 12.5,
        A(color, 1.0 if not urgent or blink(t, 2.2, 0.75) else 0.55),
        "l", 700 if urgent else 600,
    )


def _mission_text(c, x, y, title, objective, width, size, title_color, objective_color):
    """`title > objective` on one line; the title gives way first when space is short."""
    if not title:
        c.text(x, y, "No mission", size, A(DIM, 0.75), "l", 400)
        return
    objective_width = c.text_width(objective, size, 400) if objective else 0
    separator_width = c.text_width(SEPARATOR, size, 400) if objective else 0
    title_max = min(
        c.text_width(title, size, 600),
        max(width * 0.45, width - objective_width - separator_width),
    )
    title = fit(c, title, size, title_max, 600)
    c.text(x, y, title, size, A(title_color), "l", 600)
    if objective:
        x2 = x + c.text_width(title, size, 600)
        c.text(x2, y, SEPARATOR, size, A(DIM), "l", 400)
        c.text(
            x2 + separator_width, y,
            fit(c, objective, size, width - (x2 - x) - separator_width),
            size, A(objective_color), "l", 400,
        )


def objective_of(S) -> str:
    """The objective that my line shows: the last one not done, else the last."""
    objectives = S.mission["objectives"] if S.mission else ()
    todo = [o for o in objectives if not o[1]]
    return todo[-1][0] if todo else (objectives[-1][0] if objectives else "")


def contract_mark(S):
    """(place, planet, distance): what the mark on my line adds to its words, each "" when
    there is nothing to say. The finder remembers what it has been asked: this goes at every
    redraw."""
    finder, goal = getattr(S, "places", None), getattr(S, "goal", None)
    if finder is None or goal is None or in_pvp(S):
        return "", "", ""
    km = surface_km(finder.atlas, getattr(S, "here", None), goal)
    return *finder.mark(goal, objective_of(S)), "" if km is None else far(km)


def pilot_mark(S, p):
    """(place, planet) that a pilot's row says where the objective was, or two "" when the
    objective stays: with nothing to say, and when only the moon is known and the objective
    says it, and more."""
    finder, goal = getattr(S, "places", None), p.get("goal")
    if finder is None or goal is None or not p["mission"]:
        return "", ""
    place, planet = finder.mark(goal, "")
    if not place and finder.mark(goal, p["mission"][1]) == ("", ""):
        return "", ""
    return place, planet


def _fit_mark(c, place, planet, distance, size, width):
    """The words of a mark in `width`: first the distance goes, then the place's name is cut;
    the planet stays whole, for without it a name says little."""
    def says(name, how_far=""):
        return "  ".join(part for part in (", ".join(one for one in (name, planet) if one), how_far) if part)

    words = says(place, distance)
    if c.text_width(words, size, 600) <= width:
        return words
    room = width - (c.text_width(f", {planet}", size, 600) if planet else 0)
    return says(fit(c, place, size, room, 600) if place and room >= PLACE_MIN else "")


def _ring(c, x, y, color, alpha=1.0):
    """The ring with its dot before the words that begin at `x`, on the baseline `y`."""
    c.circle(x - RING_X, y - RING_Y, RING_R, None, A(color, alpha), RING_STROKE)
    c.circle(x - RING_X, y - RING_Y, RING_DOT, A(color, alpha))


def _row_place(c, x, y, title, place, planet, width, size=11.5):
    """A pilot's contract with the place where its objective was: `title (o) place, planet`."""
    least = c.text_width(fit(c, title, size, width * ROW_TITLE_PART - MARK_AIR, 600), size, 600)
    words = _fit_mark(c, place, planet, "", size, width - MARK_AIR - least)
    title = fit(c, title, size, width - MARK_AIR - c.text_width(words, size, 600), 600)
    c.text(x, y, title, size, A(ROW_TITLE), "l", 600)
    x += c.text_width(title, size, 600) + MARK_AIR
    _ring(c, x, y, ROW_TITLE)
    c.text(x, y, words, size, A(TEXT, 0.9), "l", 600)


def _location_line(c, S, y, width=W):
    """My location, then the ARMISTICE and CS tags, and on the right my shard,
    or `LIVE · MENU` / `LIVE · LOADING` in cyan outside the game."""
    if y:
        c.line(10, y, width - 10, y, A(CYAN, 0.22), 1)  # no own block above: the edge is the line
    base = y + 13
    c.circle(14, y + 9, 3, None, A(CYAN, 0.8 if S.location else 0.4), 1.2)
    right = width - 12
    where = phase_tag(S)  # outside the game the shard is only local_shard
    right_text = where or short_shard(S.shard)
    if right_text:
        right_text = fit(c, right_text, 11, 160, 600)
        c.text(right, base, right_text, 11, A(CYAN if where else DIM), "r", 600)
        right -= c.text_width(right_text, 11, 600) + 16
    own_tags = tags(S.armistice, S.crime_stat)
    replay = replay_tag(S)
    replay_width = 0
    if replay:
        replay_width = c.text_width(replay, 10, 700) + (PAUSE_W if S.replay_paused else 0) + 14
    tags_width = replay_width + sum(c.text_width(text, 10, 700) + 8 for text, _ in own_tags)
    location = fit_place(c, S.location, 12, right - 25 - 10 - tags_width, 600)
    c.text(25, base, location, 12, A(TEXT if S.location else DIM), "l", 600)
    x = 25 + c.text_width(location, 12, 600) + 10
    if replay:
        # A chip, so a replay is never taken for live data.
        c.rect(x, y + 3, replay_width - 8, 13, A(CYAN, 0.16), r=2)
        c.text(x + 3, base, replay, 10, A(CYAN), "l", 700)
        if S.replay_paused:
            bars = x + 3 + c.text_width(replay, 10, 700) + 3
            c.rect(bars, y + 5, 2, 9, A(CYAN))
            c.rect(bars + 4, y + 5, 2, 9, A(CYAN))
        x += replay_width
    for text, color in own_tags:
        c.text(x, base, text, 10, A(color), "l", 700)
        x += c.text_width(text, 10, 700) + 8


def _row_start(c, S, p, y, panel_width, handle_col):
    """A participant row's background, dot and handle; returns (color, alert, gone)."""
    t = S.t
    color = STATUS_COLORS.get(p["status"], DIM)
    alert = p["status"] in ALERT_STATUSES
    gone = p["status"] in ("DOWN", "DISABLED")
    if alert:
        c.rect(1, y + 1, panel_width - 2, ROW_H - 1, A(RED, 0.16 if blink(t, 2.2) else 0.06))
    c.circle(14, y + 10.5, 3.5, A(color, 1 if not alert or blink(t, 2.2) else 0.35))
    x, width = handle_col
    c.text(x, y + 14.5, fit(c, p["handle"], 12.5, width, 600), 12.5,
           A(DIM if gone else TEXT), "l", 600)
    return color, alert, gone


def _row_end(c, S, p, y, panel_width, location_col, tags_x, shard_width):
    """A participant row's location, ARM/CS tags and shard (amber when it is not mine)."""
    base = y + 14.5
    x, width = location_col
    location = p["location"]
    c.text(x, base, fit_place(c, location, 11, width), 11,
           A(DIM, 1 if location else 0.6), "l", 400)
    x = tags_x
    for text, tag_color in participant_tags(p):
        c.text(x, base, text, 10, A(tag_color), "l", 700)
        x += c.text_width(text, 10, 700) + 5
    if p["shard"]:
        c.text(panel_width - 12, base, fit(c, short_shard(p["shard"]), 11, shard_width, 600), 11,
               A(participant_shard_color(own_shard(S), p["shard"])), "r", 600)


def _participant_row(c, S, p, y):
    """One participant on one line: dot, handle, ship, shield and hull bars,
    status, mission, location, tags and shard."""
    t = S.t
    base = y + 14.5
    color, alert, gone = _row_start(c, S, p, y, W, COL_HANDLE)
    x, width = COL_SHIP
    c.text(x, base, fit(c, SHORT_SHIPS.get(p["ship"], p["ship"]), 11, width, 600),
           11, A(DIM), "l", 600)

    x, width = COL_BARS
    if p["status"] in PHASE_STATUSES:
        pass  # at the main menu or loading: no shield, hull or health to show
    elif p["ship"]:
        face_count = max(1, len(p["faces"]))
        segment = (width - 2 * (face_count - 1)) / face_count
        for k in range(face_count):
            value = p["faces"][k] if p["faces"] else 0.0
            face_x = x + k * (segment + 2)
            c.rect(face_x, y + 6, segment, 4,
                   A(CYAN, 0.18) if value > 0.01 or not (alert or gone)
                   else A(RED, 0.25 + 0.5 * pulse(t, 2)))
            if value > 0.01:
                c.rect(face_x, y + 6, segment * value, 4, A(level_color(value)))
        c.rect(x, y + 12, width, 3, A(GREEN, 0.18))
        c.rect(x, y + 12, width * p["hull"], 3, A(hull_color(p["hull"])))
    else:
        c.rect(x, y + 8.5, width, 4, A(GREEN, 0.18))
        c.rect(x, y + 8.5, width * p["health"] / 100, 4, A(GREEN))

    x, width = COL_STATUS
    c.text(x, base, fit(c, p["status"], 10.5, width, 700), 10.5, A(color), "l", 700)
    x, width = COL_MISSION
    mission = p["mission"]
    title, objective = mission or ("", "")
    place, planet = pilot_mark(S, p)
    if planet:
        _row_place(c, x, base, title, place, planet, width)
    else:
        _mission_text(c, x, base, title, objective, width, 11.5, ROW_TITLE, (182, 200, 210))
    _row_end(c, S, p, y, W, COL_LOCATION, COL_TAGS, COL_SHARD_W)


def _compact_row(c, S, p, y):
    """One participant in the compact layout: dot, handle, status, location,
    tags and shard."""
    color, _alert, _gone = _row_start(c, S, p, y, CW, CCOL_HANDLE)
    x, width = CCOL_STATUS
    c.text(x, y + 14.5, fit(c, p["status"], 10.5, width, 700), 10.5, A(color), "l", 700)
    _row_end(c, S, p, y, CW, CCOL_LOCATION, CCOL_TAGS, CCOL_SHARD_W)


def _compact_own(c, S):
    """The compact own block: hull (or health), name, shield and hull bars, mode
    and speed on one line, the status line under it. On foot the block is the
    pilot's, and foot.py draws it."""
    if not S.ship:
        from . import foot  # made of this module's pieces
        foot.compact_own(c, S)
        return
    t = S.t
    x_right = CW - 12
    number = f"{S.hull * 100:.0f}%"
    number_color = RED if S.disabled else (TEXT if S.hull > 0.9 else hull_color(S.hull))
    c.text(12, 21, number, 13, A(number_color), "l", 700)
    c.text(46, 21, fit(c, S.name, 13, 146, 600), 13, A(TEXT), "l", 600)
    x, width = COMPACT_BARS
    faces = list(S.faces) or [0.0]
    segment = (width - 2 * (len(faces) - 1)) / len(faces)
    for k, value in enumerate(faces):
        face_x = x + k * (segment + 2)
        c.rect(face_x, 9, segment, 4, A(CYAN, 0.18))
        if value > 0.01:
            c.rect(face_x, 9, segment * min(1.0, value), 4, A(level_color(value)))
    c.rect(x, 15, width, 3, A(GREEN, 0.18))
    c.rect(x, 15, width * min(1.0, S.hull), 3, A(hull_color(S.hull)))
    mode = "QT" if S.in_quantum else (S.mode or "-")
    mode_color = AMBER if S.mode == "NAV" and not S.in_quantum else CYAN
    c.rect(x_right - 31, 10, 31, 14, A(mode_color, 0.16), A(mode_color, 0.75), 1, 2)
    c.text(x_right - 15.5, 21, mode, 11, A(mode_color), "c", 600)
    c.text(x_right - 38, 21, "--" if S.in_quantum else f"{S.speed:.0f} m/s", 12,
           A(AMBER if S.boost_on else TEXT), "r", 600)
    text, color = status_line(S)
    urgent = color == RED
    weight = 700 if urgent else 600
    text = fit(c, text, 12.5, CW - 24, weight)
    c.text(12, 41, text, 12.5,
           A(color, 1.0 if not urgent or blink(t, 2.2, 0.75) else 0.55), "l", weight)
    if getattr(S, "jump", None) is not None:
        from . import jump  # made of this module's pieces
        jump.draw_compact(c, S, 12 + c.text_width(text, 12.5, weight))


def _outline(panel_height, width, cut):
    """The panel's cut-corner outline."""
    return [
        (cut, 0.5), (width - 0.5, 0.5), (width - 0.5, panel_height - cut),
        (width - cut, panel_height - 0.5), (0.5, panel_height - 0.5), (0.5, cut),
    ]


def _frame(c, S, panel_height, width):
    """The panel's background and edge; the edge blinks red when it is hot."""
    t = S.t
    hot = (S.ship and S.under_fire) or S.dead or S.disabled
    edge = RED if hot else CYAN
    edge_alpha = (0.95 if blink(t, 2.2) else 0.45) if hot else 0.4
    c.poly(
        _outline(panel_height, width, 9), A(DARK, 0.68), A(edge, edge_alpha), 1, True,
        glow=(6, A(RED, 0.55)) if hot and edge_alpha > 0.9 else None,
    )


def _mission_line(c, S, y, width):
    """My tracked mission, `title > objective` with its progress on the right
    and, when the contract has a limit and the day is known, the time that has
    left standing at the end, after the progress; before both, the mark of where
    the contract takes place. Returns the y under it."""
    c.line(10, y, width - 10, y, A(CYAN, 0.22), 1)
    c.poly(
        [(14, y + 5.5), (18, y + 9.5), (14, y + 13.5), (10, y + 9.5)],
        A(AMBER if S.mission else DIM, 1 if S.mission else 0.6), None, 0, True,
    )
    title = objective = progress = ""
    if S.mission:
        objectives = S.mission["objectives"]
        title, objective = S.mission["title"], objective_of(S)
        if objectives:
            done = sum(1 for o in objectives if o[1])
            progress = f"{done}/{S.mission.get('total') or len(objectives)}"
    left = time_left(S)
    right = width - 12
    if left:
        c.text(right, y + 13.5, left[0], 11, A(left[1]), "r", 600)
        right -= c.text_width(left[0], 11, 600) + 10
    if progress:
        c.text(right, y + 13.5, progress, 11, A(DIM), "r", 600)
        right -= c.text_width(progress, 11, 600) + 20
    mark = contract_mark(S)
    if any(mark):
        needs = c.text_width(title, 12, 600) + (c.text_width(f"{SEPARATOR}{objective}", 12, 400) if objective else 0)
        mark = _fit_mark(c, *mark, 12, right - 25 - MARK_AIR - min(needs, WORDS_KEEP[width]))
        x = right - c.text_width(mark, 12, 600)
        c.text(x, y + 13.5, mark, 12, A(TEXT), "l", 600)
        _ring(c, x, y + 13.5, AMBER)
        right = x - MARK_AIR
    else:
        mark = ""
    # with neither a time left nor a mark the words keep the room they always had
    mission_width = right - 25 if left or mark else width - 25 - (40 if progress else 12)
    _mission_text(
        c, 25, y + 13.5, title, objective,
        max(mission_width, 0), 12, AMBER, TEXT,
    )
    y += MISSION_H
    c.line(10, y, width - 10, y, A(CYAN, 0.22), 1)
    return y


def _event_line(c, S, y, width):
    """The newest event, fading in and out."""
    event = event_line(S)
    if event:
        text, color, age = event
        fade = min(1.0, age / 0.25) * (1.0 if age < 7 else 8 - age)
        c.line(10, y + 1, width - 10, y + 1, A(CYAN, 0.22), 1)
        c.rect(10, y + 6, 3, 8, A(color, fade))
        c.text(20, y + 14, fit(c, text, 11.5, width - 34, 600), 11.5, A(color, fade), "l", 600)


class Grab(NamedTuple):
    """What the grabbed overlay says of its zoom: the one it has, and the largest
    that fits its screen."""

    zoom: float = 1
    largest: float = 4
    chat: bool = False  # whether one can write to the group from here
    map: bool = False   # whether there is a map to open
    locate: bool = False  # whether the game can be asked where one is


def mode_button_rect(width, height=HMAX):
    """(x, y, w, h) of the full/compact button in a panel of that size. It covers
    the mode badge (SCM/NAV/QT) while the overlay is grabbed, and it is lower in
    a panel of one line, to stay inside."""
    h, w = min(20, height - 4), 40 if width < W else 66
    return width - 12 - w, min(6, (height - h) / 2), w, h


def view_button_rect(width, height=HMAX):
    """(x, y, w, h) of the PVE / PVP button, at the left of the layout's."""
    x, y, _w, h = mode_button_rect(width, height)
    return x - 42, y, 38, h


def zoom_button_rects(width, height=HMAX):
    """(minus, number, plus) of the zoom, each (x, y, w, h), at the left of those two."""
    x, y, _w, h = view_button_rect(width, height)
    return (x - 96, y, 22, h), (x - 74, y, 44, h), (x - 30, y, 22, h)


def chat_button_rect(width, height=HMAX):
    """(x, y, w, h) of CHAT, at the left of the zoom's."""
    x, y, _w, h = zoom_button_rects(width, height)[0]
    return x - 50, y, 44, h


def map_button_rect(width, height=HMAX, chat=True):
    """(x, y, w, h) of MAP, at the left of CHAT, or in its place when there is none."""
    x, y, w, h = chat_button_rect(width, height)
    return (x - 44 if chat else x + w - 40), y, 40, h


def locate_button_rect(width, height=HMAX, chat=True):
    """(x, y, w, h) of LOCATE, at the left of MAP."""
    x, y, _w, h = map_button_rect(width, height, chat)
    return x - 62, y, 58, h


def save_button_rect(width, height=HMAX, chat=True):
    """(x, y, w, h) of SAVE, at the left of LOCATE."""
    x, y, _w, h = locate_button_rect(width, height, chat)
    return x - 48, y, 44, h


def _grab_marks(c, panel_height, width, view, grab, cut=9):
    """While Alt+Shift grabs the overlay: a bright edge and its buttons. The zoom's
    two are at the sides of the one there is, dim when there is no further; CHAT opens
    the line to write in, MAP the map, LOCATE asks where one is and SAVE keeps it; the others say what they change to: the
    other mode, and the other layout."""
    grab = grab if isinstance(grab, Grab) else Grab()
    minus, number, plus = zoom_button_rects(width, panel_height)
    chat, planet = chat_button_rect(width, panel_height), map_button_rect(width, panel_height, grab.chat)
    locate = locate_button_rect(width, panel_height, grab.chat)
    save = save_button_rect(width, panel_height, grab.chat)
    left = (save if grab.locate else planet if grab.map else chat if grab.chat else minus)[0] - 6
    c.rect(left, 4, width - 8 - left, 22, A(DARK))  # what is under them does not show around
    c.poly(_outline(panel_height, width, cut), None, A(CYAN, 1.0), 2, True)
    x, y, w, h = number
    c.rect(x, y, w, h, None, A(CYAN, 0.35), 1)
    c.text(x + w / 2, y + h - 5, f"{grab.zoom:g}×", 12, A(TEXT), "c", 700)
    for (x, y, w, h), text, size, works in (*([(save, "SAVE", 12, True), (locate, "LOCATE", 12, True)] if grab.locate else []), *([(planet, "MAP", 12, True)] if grab.map else []), *([(chat, "CHAT", 12, True)] if grab.chat else []),
                                            (minus, "−", 15, grab.zoom > 1), (plus, "+", 15, grab.zoom < grab.largest),
                                            (view_button_rect(width, panel_height), PVE.upper() if view == PVP else PVP.upper(), 12, True),
                                            (mode_button_rect(width, panel_height), "FULL" if width < W else "COMPACT", 12, True)):
        c.rect(x, y, w, h, A(DARK, 0.92), A(CYAN, 1.0 if works else 0.3), 1, 3)
        c.text(x + w / 2, y + h - 5, text, size, A(CYAN, 1.0 if works else 0.3), "c", 700)


def status_panel(c, status, width=W, grab=False, view=PVE):
    """The panel without live data: the telemetry state, then its hint."""
    title, color, hint = telemetry_status_lines(status)
    panel_height = status_height(status, width)
    cut = 7
    edge = A(RED, 0.6) if color == RED else A(CYAN, 0.4)
    c.poly(_outline(panel_height, width, cut), A(DARK, 0.68), edge, 1, True)
    c.circle(14, 13, 3.5, A(color))
    c.text(25, 17.5, fit(c, title, 12.5, width - 37, 700), 12.5, A(color), "l", 700)
    for i, line in enumerate(hint_lines(c, hint, width)):
        c.text(25, 35 + i * STATUS_HINT_H, line, 11, A(DIM), "l", 400)
    if grab:
        _grab_marks(c, panel_height, width, view, grab, cut)


def _rows(c, S, y, width, compact):
    """My mission and everybody's rows, or their PVP form, the orders and what the
    group said. Returns the y under them."""
    if in_pvp(S):
        from . import pvp  # made of this module's pieces
        if S.participants:
            pvp.head(c, y, width)
        y, draw = y + _above_rows(S), pvp.compact_row if compact else pvp.row
    else:
        y, draw = _mission_line(c, S, y, width), _compact_row if compact else _participant_row
    for p in shown_pilots(S):
        draw(c, S, p, y)
        y += ROW_H
    if orders_height(S):
        from . import orders_line  # made of this module's pieces
        orders_line.draw(c, S, y, width)
        y += ORDERS_H
    if way_height(S):
        from . import way_line  # made of this module's pieces
        way_line.draw(c, S, y, width)
        y += WAY_H
    if getattr(S, "map", None) is not None:
        from . import map_panel  # made of this module's pieces
        y = map_panel.draw(c, S, y, width)
    return _chat(c, S, y, width)


def _chat(c, S, y, width):
    """What the group said last: who, in cyan, or in amber for me, and the words; a meeting
    as in the picture, who in the colour of always, then the ring with its dot and the words
    in green. Returns the y under them."""
    lines = chat_lines(S)
    if lines:
        c.line(10, y + 1, width - 10, y + 1, A(CYAN, 0.22), 1)
    for number, line in enumerate(lines):
        at, handle, text, own = line[:4]
        base, alpha = y + 16 + number * CHAT_LINE_H, _chat_alpha(S, at)
        x, room = CHAT_NAME
        c.text(x, base, fit(c, handle, 11.5, room, 700), 11.5, A(AMBER if own else CYAN, alpha), "l", 700)
        if isinstance(line, MeetLine):
            _ring(c, MEET_WORDS_X, base, GREEN, alpha)
            c.text(MEET_WORDS_X, base, fit(c, text, 12, width - MEET_WORDS_X - 14, 600), 12,
                   A(GREEN, alpha), "l", 600)
        else:
            lost = line[4]
            words = f"not sent: {text}" if lost else text
            c.text(CHAT_TEXT_X, base, fit(c, words, 12, width - CHAT_TEXT_X - 14, 600), 12,
                   A(RED if lost else TEXT, alpha), "l", 600)
    if writing(S):
        _box(c, S, y + _said_height(S), width)
    return y + chat_height(S)


def _box(c, S, y, width):
    """The line being written, but for its words: the frame, the prompt, and what the
    keys do or why the last one was not taken."""
    c.rect(10, y + 3, width - 20, BOX_H - 8, A(DARK), A(CYAN, 0.9), 1, 3)
    c.text(19, y + 18.5, ">", 12.5, A(CYAN), "l", 700)
    text, colour, _w = _box_says(S, width)
    c.text(width - 18, y + 18, text, 10, A(colour), "r", 600)


def compact_height(S):
    """Height of the compact layout for the current state."""
    return height(S, compact=True)


def compact_panel(c, S, grab=False):
    """Draw the compact layout (CW wide, the same font sizes) at the origin;
    outside the game it starts at the location line (no own block)."""
    panel_height = compact_height(S)
    own = own_block_height(S, compact=True)
    _frame(c, S, panel_height, CW)
    if own:
        _compact_own(c, S)
    _location_line(c, S, own, CW)
    y = _rows(c, S, own + LOCATION_H, CW, compact=True)
    _event_line(c, S, y, CW)
    if grab:
        _grab_marks(c, panel_height, CW, _view(S), grab)


def panel(c, S, region=None, grab=False):
    """Draw the whole panel at the origin; outside the game it starts at the
    location line (no own block). `region` is unused (kept for compatibility
    with the spike's concept signature)."""
    panel_height = height(S)
    own = own_block_height(S)
    _frame(c, S, panel_height, W)
    if own:
        _own(c, S)
    _location_line(c, S, own, W)
    y = _rows(c, S, own + LOCATION_H, W, compact=False)
    _event_line(c, S, y, W)
    if grab:
        _grab_marks(c, panel_height, W, _view(S), grab)
