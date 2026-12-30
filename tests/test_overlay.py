r"""Regression tests for the overlay state model, coalescing and drawing.

Run from the project root:  .venv\Scripts\python.exe tests\test_overlay.py

Headless by design: no window is created. The GDI+ smoke test renders
the panel into a plain memory buffer (gdiplus.dll is part of Windows),
which is exactly how the overlay draws. One wx.App instance is created
for the timer test of review item 40 (wx.Timer needs an app, not a
window).

Frame dicts are shaped like what helpers.core.telemetry_client publishes:
MessageToDict with proto field names preserved, enums as their names,
proto3 defaults omitted.
"""

import ctypes
import sys
import tempfile
import wx
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.core import config_utils  # noqa: E402

# Never the settings of whoever runs this: with a compact overlay in theirs, a check of its height failed.
_OWN = tempfile.TemporaryDirectory(prefix="scdash-settings-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"

from helpers.overlay.panel import (  # noqa: E402
    AMBER,
    DIM,
    EVENT_H,
    HMAX,
    LOCATION_H,
    MISSION_H,
    OWN_H,
    RED,
    ROW_H,
    W,
    Changes,
    alarms,
    event_line,
    fit,
    height,
    panel,
    participant_shard_color,
    status_line,
)
from helpers.overlay.state import MissionCache, Tracker, real  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


def frame(**overrides):
    """A calm SCM ship in game, in MessageToDict shape."""
    base = {
        "header": {"sequence": "1"},
        "game": {"state": "GAME_STATE_IN_GAME", "game_mode": "SC_Default"},
        "actor": {
            "vitals": {"health": {"current": 100.0, "max": 100.0}},
            "state": {"locomotion": "ACTOR_LOCOMOTION_STATE_SEATED", "player_name": "Nachito"},
        },
        "vehicle": {
            "state": {
                "name": "RSI Constellation Taurus GS",
                "class_name": "RSI_Constellation_Taurus_GS",
                "health": 0.9,
                "shields": {"level": 0.9, "faces": [0.95, 0.9, 1.0, 0.85]},
                "power": {
                    "powerplants": True, "engines": True, "weapons": True,
                    "coolers": True, "life_support": True, "sensors": True,
                    "shield_generators": True,
                },
                "annunciators": {"pwr": "ANNUNCIATOR_STATE_NOMINAL"},
                "master_mode": {"mode": "VEHICLE_MASTER_MODE_SCM", "spooled": True},
                "flight": {
                    "state": {"is_landed": False},
                    "instruments": {
                        "speed": 120.0, "hydrogen_fuel": 0.8,
                        "boost": {"engaged": False, "reserves": 0.7},
                        "g_meter": {"current": 1.1},
                    },
                },
            },
        },
        "weapons": {
            "countermeasures": [
                {"type": "COUNTERMEASURE_TYPE_DECOY", "amount": 4},
                {"type": "COUNTERMEASURE_TYPE_NOISE", "amount": 2},
            ],
        },
    }
    for key, value in overrides.items():
        base[key] = value
    return base


def participant(handle="Pilot_2", ship="TAURUS", status="FLYING", mission=None,
                location="Nyx › Levski", shard="pub_euw1b_13459838_230", crime_stat=0, armistice=False):
    return {
        "handle": handle, "ship": ship,
        "faces": [0.9, 0.8, 1.0, 0.7], "hull": 0.85, "health": 100.0,
        "status": status, "mission": mission,
        "location": location, "shard": shard, "crime_stat": crime_stat, "armistice": armistice,
    }


# 1. the mapper reads what the game sends --------------------------------------

tracker = Tracker()
S = tracker.update(frame(), 1.0)
check("ship recognized, display name preferred", S.ship and S.name == "RSI Constellation Taurus GS")
check("mode SCM", S.mode == "SCM")
nameless = frame()
del nameless["vehicle"]["state"]["name"]
check("class-name derivation when the display name is missing",
      Tracker().update(nameless, 1.0).name == "CONSTELLATION TAURUS")
check("hull and faces", abs(S.hull - 0.9) < 1e-9 and S.n == 4 and len(S.faces) == 4)
check("boost reserves read from instruments", abs(S.boost - 0.7) < 1e-9 and not S.boost_on)
check("countermeasures counted", (S.decoy, S.noise) == (4, 2))
check("calm status is nominal", status_line(S) == ("NOMINAL", (126, 152, 166)))

under_fire = frame(vehicle={"state": dict(
    frame()["vehicle"]["state"],
    annunciators={"hit": "ANNUNCIATOR_STATE_MAJOR_FLASHING"},
)})
S2 = Tracker().update(under_fire, 1.0)
check("under fire from the hit annunciator", S2.under_fire)
check("alarms list the hit", any(a[0] == "hit" for a in alarms(S2)))

nav = frame(vehicle={"state": dict(
    frame()["vehicle"]["state"],
    master_mode={"mode": "VEHICLE_MASTER_MODE_NAVIGATION"},
    power=dict(frame()["vehicle"]["state"]["power"], shield_generators=False),
)})
S3 = Tracker().update(nav, 1.0)
check("shields off in NAV", S3.nav_shields_off and status_line(S3) == ("SHIELDS OFF (NAV)", (255, 176, 0)))

quantum = frame(vehicle={"state": dict(
    frame()["vehicle"]["state"],
    quantum_travel={
        "state": "QUANTUM_TRAVEL_STATE_TRAVELING",
        "destination": {"display_name": "Lorville"},
        "eta_seconds": 95.0,
        "remaining_distance_m": 2.5e9,
    },
)})
S4 = Tracker().update(quantum, 1.0)
text, color = status_line(S4)
check("quantum travel detected", S4.in_quantum and "Lorville" in text and "2.5 Gm" in text and "1:35" in text)

# 2. the tracked contract is revision-gated: keep the last details received ----

contract = {
    "tracked_contract": {
        "revision": 1,
        "details": {
            "title": "A Chance to Impress",
            "current_objective": {"text": "Go to Glaciem Ring"},
            "objectives_completed": 1,
            "objectives_total": 3,
        },
    },
}
with_contract = frame(actor={"vitals": {"health": {"current": 100.0}},
                             "state": dict(frame()["actor"]["state"], **contract)})
t2 = Tracker()
S5 = t2.update(with_contract, 1.0)
check("mission read from contract details",
      S5.mission and S5.mission["title"] == "A Chance to Impress"
      and S5.mission["objectives"] == [("done", True), ("Go to Glaciem Ring", False)]
      and S5.mission["total"] == 3)

same_revision = frame(actor={"vitals": {"health": {"current": 100.0}},
                             "state": dict(frame()["actor"]["state"],
                                           tracked_contract={"revision": 2})})
S6 = t2.update(same_revision, 1.1)
check("mission cached while details are absent", S6.mission == S5.mission)

no_contract = frame(actor={"vitals": {"health": {"current": 100.0}}, "state": frame()["actor"]["state"]})
S7 = t2.update(no_contract, 1.2)
check("mission cleared when the contract ends", S7.mission is None)

# 3. events ---------------------------------------------------------------------

with_events = frame(events={"events": [
    {"type": "GAME_EVENT_TYPE_ACTOR_DOWNED"},
    {"type": "GAME_EVENT_TYPE_ACTOR_RESPAWN"},
]})
S8 = Tracker().update(with_events, 5.0)
line = event_line(S8)
check("events become event lines", line is not None and line[0] == "RESPAWNED")

# 4. coalescing: redraw only when the drawn values change -----------------------

changes = Changes()
t3 = Tracker()
base_state = t3.update(frame(), 10.0)
check("first draw always visible", changes.visible(base_state))
check("identical frame just after is not visible",
      not changes.visible(t3.update(frame(), 10.05)))

faster = frame(vehicle={"state": dict(
    frame()["vehicle"]["state"],
    flight=dict(frame()["vehicle"]["state"]["flight"],
                instruments=dict(frame()["vehicle"]["state"]["flight"]["instruments"],
                                 speed=100.6)),
)})
# Speed 100.0 -> 100.6 rounds differently, but the held tuple (speed, g,
# boost, H2) only refreshes every 0.2 s: inside the hold window the change
# must not trigger a redraw.
check("speed-only change inside the hold window is not visible",
      not changes.visible(t3.update(faster, 10.1)))
check("the held values refresh after 0.2 s",
      changes.visible(t3.update(faster, 10.3)))

damaged = frame(vehicle={"state": dict(frame()["vehicle"]["state"], health=0.5)})
S9 = t3.update(damaged, 11.0)
check("hull change is visible", changes.visible(S9))

# 5. geometry --------------------------------------------------------------------

S10 = t3.update(frame(), 30.0)
S10.participants = [participant(), participant("Pilot_3", "TITAN"),
                    participant("Pilot_4", status="UNDER FIRE"),
                    participant("Pilot_5", status="DOWN")]
# 2026-12-19, user: a bigger overlay is fine, and each participant on one line.
check("wider panel with one-line rows and the own location line",
      W == 840 and ROW_H == 21 and LOCATION_H == 18)
check("height with four participants, no event line",
      height(S10) == OWN_H + LOCATION_H + MISSION_H + 4 * ROW_H + 3 == 208)
S10.events = [(1.0, "kill", "Enemy Taurus")]
check("four participants plus an event line",
      height(S10) == OWN_H + LOCATION_H + MISSION_H + 4 * ROW_H + EVENT_H == 223)
S10.participants = []
S10.events = []
check("height without participants or events", height(S10) == OWN_H + LOCATION_H + MISSION_H + 3)
eight_with_event = t3.update(frame(), 31.0)
eight_with_event.participants = [participant(f"Pilot_{i}", status="MISSILE" if i == 3 else "FLYING",
                                             mission=("A very long contract title that goes on", "and an objective too"),
                                             location="Nyx › People's Service Station Alpha With A Long Name",
                                             crime_stat=i % 5, armistice=bool(i % 2))
                                 for i in range(8)]
eight_with_event.events = [(1.0, "kill", "Enemy Taurus")]
check("the tallest panel is HMAX", height(eight_with_event) == HMAX == 307)

missile_frame = frame()
missile_frame["vehicle"]["state"]["annunciators"] = {"misl": "ANNUNCIATOR_STATE_MAJOR_FLASHING"}
missile_state = Tracker().update(missile_frame, 1.0)
check("a missile on its way tops the own status line", status_line(missile_state) == ("MISSILE", RED) and missile_state.missile_coming is True)
for level in ("MAJOR_ON", "MINOR_ON", "MINOR_FLASHING"):
    locking = frame()
    locking["vehicle"]["state"]["annunciators"] = {"misl": "ANNUNCIATOR_STATE_" + level}
    locked = Tracker().update(locking, 1.0)
    check(f"one that is locking says so ({level})", status_line(locked) == ("LOCKED", RED) and locked.missile and locked.missile_coming is False)
    told = Changes()
    told.visible(locked)
    check(f"... and is drawn again when it comes ({level})", told.visible(Tracker().update(missile_frame, 1.0)))
check("with no light there is neither", not Tracker().update(frame(), 1.0).missile and Tracker().update(frame(), 1.0).missile_coming is False)
dead_missile = Tracker().update(dict(missile_frame, actor={"vitals": {"health": {"current": 0.0}}}), 1.0)
check("dead still outranks missile lock", status_line(dead_missile)[0] == "PILOT DOWN")
# A steady (not flashing) misl annunciator: nothing else in the frame
# blinks, so only the blink of LOCKED itself can ask for a redraw.
steady_missile = frame()
steady_missile["vehicle"]["state"]["annunciators"] = {"misl": "ANNUNCIATOR_STATE_MAJOR_ON"}
steady_changes = Changes()
steady_changes.visible(Tracker().update(steady_missile, 0.0))
check("a steady missile lock still blinks the status line",
      steady_changes.visible(Tracker().update(steady_missile, 0.4)))

check("no amber participant shard while mine is unknown",
      participant_shard_color("", "pub_euw1b_1_2") == DIM)
check("a different shard is amber", participant_shard_color("pub_euw1b_1_2", "pub_euw1b_1_3") == AMBER)
check("the same shard is dim", participant_shard_color("pub_euw1b_1_2", "pub_euw1b_1_2") == DIM)
check("an unknown participant shard is dim", participant_shard_color("pub_euw1b_1_2", "") == DIM)

located_actor_c = {"vitals": {"health": {"current": 100.0}},
                   "state": {"player_name": "Nachito",
                             "location": {"hierarchy": [{"display_name": "Nyx"}, {"display_name": "Levski"}]}}}
moved_actor_c = {"vitals": {"health": {"current": 100.0}},
                 "state": {"player_name": "Nachito",
                           "location": {"hierarchy": [{"display_name": "Nyx"}, {"display_name": "Elsewhere"}]}}}
c_changes = Changes()
c_tracker = Tracker()
c_changes.visible(c_tracker.update(frame(actor=located_actor_c), 50.0))
check("same location just after is not visible",
      not c_changes.visible(c_tracker.update(frame(actor=located_actor_c), 50.05)))
check("a new own location is visible", c_changes.visible(c_tracker.update(frame(actor=moved_actor_c), 50.1)))
row_state = c_tracker.update(frame(actor=moved_actor_c), 50.15)
row_state.participants = [participant()]
c_changes.visible(row_state)
row_state2 = c_tracker.update(frame(actor=moved_actor_c), 50.2)
row_state2.participants = [participant(location="Pyro › Ruin Station")]
check("a participant's new location is visible", c_changes.visible(row_state2))

# 6. the game's no-data float is missing, not a number ---------------------------

check("FLT_MAX reads as missing", real(3.4028235e38) is None and real(0.5) == 0.5)

# 7. GDI+ smoke test: the panel draws into memory, deterministically -------------

from helpers.overlay.canvas import GdipCanvas  # noqa: E402  (loads gdiplus.dll)

S11 = t3.update(frame(), 40.0)
S11.participants = [participant(), participant("Pilot_3", "TITAN", mission=("Support Ship Under Attack", "Protect the Ship"))]
canvas = GdipCanvas(W, 241)
canvas.begin()
panel(canvas, S11)
first = bytes(canvas.buffer)
check("panel draws non-transparent pixels", any(first[i] for i in range(0, len(first), 61)))
canvas.begin()
panel(canvas, S11)
check("same state draws the same bytes", bytes(canvas.buffer) == first)

check("a long location is fitted within its column",
      canvas.text_width(fit(canvas, "X" * 200, 11, 130), 11) <= 130)
tall = GdipCanvas(W, HMAX)
tall.begin()
try:
    panel(tall, eight_with_event)
    drew = any(bytes(tall.buffer)[i] for i in range(0, W * HMAX * 4, 97))
except Exception as exc:  # the tallest panel must draw inside its buffer
    drew = False
    print("draw error:", exc)
check("eight participants, long texts, tags and an event line draw", drew)
located = Tracker().update(frame(actor={"vitals": {"health": {"current": 100.0}},
                                        "state": {"player_name": "N",
                                                  "location": {"hierarchy": [{"display_name": "Nyx"},
                                                                             {"display_name": "Levski"}],
                                                               "armistice_zone": True},
                                                  "crime_stat": 3}}), 60.0)
tall.begin()
try:
    panel(tall, located)
    check("the own location line with tags draws", True)
except Exception as exc:
    check("the own location line with tags draws", False, str(exc))

# A peer's row comes from the network (final review of 2026-12-19): whatever
# it sends must neither break the redraw nor draw into the next row.
from helpers.realtime.payload import participant_from_envelope  # noqa: E402


def second_row_bytes(first_location):
    """The bytes of the second participant row when the first peer sends `first_location`."""
    S = Tracker().update(frame(), 70.0)
    S.participants = [participant_from_envelope("Peer_1", {"type": "player_state", "location": first_location}),
                      participant("Pilot_2")]
    tall.begin()
    panel(tall, S)
    top = (OWN_H + LOCATION_H + MISSION_H + ROW_H) * W * 4
    return bytes(tall.buffer)[top:top + ROW_H * W * 4]


check("a peer location with line breaks stays in its own row",
      second_row_bytes("Nyx\nLevski\nArea18\nRow\nTwo") == second_row_bytes("Nyx Levski Area18 Row Two"))
try:
    hostile = participant_from_envelope("Peer_9", {
        "type": "player_state", "shard": {"id": "x"}, "status": ["x"], "cls": 5,
        "mission": ["only a title"], "location": "L" * 12000,
    })
    S_hostile = Tracker().update(frame(), 71.0)
    S_hostile.participants = [hostile]
    tall.begin()
    panel(tall, S_hostile)
    check("a hostile peer row draws without an exception", True)
except Exception as exc:
    check("a hostile peer row draws without an exception", False, repr(exc))

# 7a. the shard is cached within a session (review item 24)

shard_tracker = Tracker()
S_a = shard_tracker.update(
    frame(game={"state": "GAME_STATE_IN_GAME", "debug": {"shard_name": "Cato"}}), 1.0)
check("shard read from debug", S_a.shard == "Cato")
S_b = shard_tracker.update(frame(game={"state": "GAME_STATE_IN_GAME"}), 1.1)
check("shard survives frames without debug", S_b.shard == "Cato")
S_d = shard_tracker.update(frame(game={"state": "GAME_STATE_IN_GAME"}, actor=None), 1.15)
check("missing player name does not clear the shard", S_d.shard == "Cato")
S_c = shard_tracker.update(
    frame(game={"state": "GAME_STATE_IN_GAME"},
          actor={"vitals": {"health": {"current": 100.0}},
                 "state": {"locomotion": "ACTOR_LOCOMOTION_STATE_SEATED",
                           "player_name": "Otro"}}), 1.2)
check("session change clears the shard", S_c.shard == "")

# 7b. the mission cache is revision-gated (main window and overlay share it)

cache = MissionCache()
contract_state = {"tracked_contract": {
    "revision": 1,
    "details": {
        "title": "A Chance to Impress",
        "current_objective": {"text": "Go to Glaciem Ring"},
        "objectives_completed": 1,
        "objectives_total": 3,
    },
}}


def contract_frame(actor_state):
    return {"header": {"sequence": "1"},
            "game": {"state": "GAME_STATE_IN_GAME"},
            "actor": {"vitals": {"health": {"current": 100.0}},
                      "state": dict(actor_state, player_name="Nachito")}}


mission = cache.update(contract_frame(contract_state))
check("mission cache reads the contract",
      mission == {"title": "A Chance to Impress",
                  "objectives": [("done", True), ("Go to Glaciem Ring", False)],
                  "total": 3})
check("details absent keeps the cached mission",
      cache.update(contract_frame({"tracked_contract": {"revision": 2}})) == mission)
check("contract gone clears the mission", cache.update(contract_frame({})) is None)
# Review item 30: a frame without the actor sub-frame is unknown, not ended.
gap = MissionCache()
first = gap.update(contract_frame(contract_state))
no_actor = frame()
no_actor.pop("actor")
check("frame without actor is unknown, not ended", gap.update(no_actor) == first)
check("contract still tracked after the gap",
      gap.update(contract_frame(contract_state)) == first)
tracker_gap = Tracker()
with_contract = frame(actor={"vitals": {"health": {"current": 100.0}},
                             "state": {"locomotion": "ACTOR_LOCOMOTION_STATE_SEATED",
                                       "player_name": "Nachito",
                                       "tracked_contract": contract_state["tracked_contract"]}})
S1 = tracker_gap.update(with_contract, 1.0)
S2 = tracker_gap.update(no_actor, 1.1)
S3 = tracker_gap.update(with_contract, 1.2)
check("tracker keeps the mission across a frame without actor",
      S2.mission == S1.mission and S3.mission == S1.mission)

# 8. per-frame processing (review item 11): the tracker sees every frame
#    between two ticks; an event in the middle frame is not lost, and a
#    frame repeated with the same header.sequence is skipped.
from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.overlay.overlay import Overlay, _Tick  # noqa: E402

bus = MessageBus()
overlay = Overlay(bus)


def with_header(seq, **overrides):
    base = frame(**overrides)
    base["header"] = {"sequence": seq}
    return base


respawn = {"events": {"events": [{"type": "GAME_EVENT_TYPE_ACTOR_RESPAWN"}]}}
overlay._on_frame(with_header("1"))
overlay._on_frame(with_header("2", **respawn))
overlay._on_frame(with_header("2", **respawn))  # duplicate delivery
overlay._on_frame(with_header("3"))
check("event in the middle frame is not lost",
      any(kind == "respawn" for _age, kind, _text in overlay._state.events))
check("duplicate frame (same sequence) is skipped", len(overlay._state.events) == 1)
overlay._on_tick(None)  # no window yet: must be a no-op, not a crash
check("tick without window is a no-op", overlay._state is not None)
# The ownerless _Tick calls the callback with no arguments (wx does the
# same), so the tick must also accept being called without one.
try:
    overlay._on_tick()
    check("tick callable without an event argument", True)
except TypeError as exc:
    check("tick callable without an event argument", False, str(exc))

# 8b. the timer through its real call path (review item 40): test the
# invoker, not the callee. _Tick.Notify() calls the callback with no
# arguments and needs no wx loop; wx.Timer does need an app instance,
# which is created here without any window.
wx_app = wx.App(False)
timer = _Tick(overlay._on_tick)
try:
    timer.Notify()
    check("Notify invokes the tick callback with no arguments", True)
except TypeError as exc:
    check("Notify invokes the tick callback with no arguments", False, str(exc))

# 8c. without live data the overlay shows the telemetry status --------------------
# 2026-12-19 (user): with the game closed the overlay stayed empty and the
# connection error only reached the log ("no se ve el error de conexión";
# "me refiero al overlay"). Without live data the overlay draws a short
# status panel: the telemetry state, and the client's hint under it.
from helpers.overlay.panel import CYAN, status_height, status_panel, telemetry_status_lines  # noqa: E402

UNAVAILABLE = {"state": "error", "code": "UNAVAILABLE", "details": "connection refused",
               "hint": "The game is not reachable with telemetry on."}
check("status: nothing heard yet", telemetry_status_lines(None)[0] == "WAITING FOR TELEMETRY")
# 2026-12-19 (user): the game is LIVE now and will not be PTU again, so the
# hints the overlay shows carry no PTU notes.
from helpers.core.telemetry_client import STATUS_HINTS  # noqa: E402

check("the telemetry hints carry no PTU notes",
      not [code for code, hint in STATUS_HINTS.items() if "PTU" in hint],
      [code for code, hint in STATUS_HINTS.items() if "PTU" in hint])
check("status: connecting names the target",
      telemetry_status_lines({"state": "connecting", "target": "127.0.0.1:2942"})
      == ("CONNECTING TO 127.0.0.1:2942", CYAN, ""))
check("status: an unreachable game in red, with its hint",
      telemetry_status_lines(UNAVAILABLE)
      == ("GAME NOT REACHABLE (UNAVAILABLE)", RED, "The game is not reachable with telemetry on."))
check("status: a wrong passphrase is named as such",
      telemetry_status_lines({"state": "error", "code": "UNAUTHENTICATED", "hint": "h"})[0]
      == "WRONG OR MISSING PASSPHRASE (UNAUTHENTICATED)")
check("status: an unknown code falls back to the details",
      telemetry_status_lines({"state": "error", "code": "INTERNAL", "details": "boom"})
      == ("TELEMETRY ERROR (INTERNAL)", RED, "boom"))
check("status: connected but no frames yet",
      telemetry_status_lines({"state": "connected", "target": "x"})[0] == "CONNECTED, WAITING FOR DATA")
check("status: the hint adds a line",
      status_height(UNAVAILABLE) > status_height({"state": "connecting", "target": "x"}))
status_canvas = GdipCanvas(W, HMAX)
status_canvas.begin()
status_panel(status_canvas, UNAVAILABLE)
drawn = bytes(status_canvas.buffer)
status_rows = status_height(UNAVAILABLE)
check("the status panel draws, and nothing below its height",
      any(drawn[i] for i in range(0, W * status_rows * 4, 7)) and not any(drawn[W * (status_rows + 2) * 4:]))

from helpers.overlay.overlay import STALE_AFTER_S  # noqa: E402


class FakeWindow:
    """Records what the overlay shows; no Win32 window is created."""

    def __init__(self):
        self.shown = False
        self.presented = []
        self.on_mouse = None
        self.grab_cursor = False

    def show(self):
        self.shown = True

    def hide(self):
        self.shown = False

    def present(self, height=None, width=None, at=None):
        self.presented.append(height)

    def rect(self):
        return 1000, 600, W, self.presented[-1] if self.presented else HMAX

    def set_click_through(self, enabled):
        pass


class NoKeys:
    """Input with no key held and the cursor far away: the overlay is never grabbed."""

    def keys(self):
        return False, False

    def key(self, _vk):  # ... and the key that opens the map
        return False

    def button(self):  # the poll reads the primary button on every tick
        return False

    def cursor(self):
        return -10_000, -10_000

    def bounds(self):
        return 0, 0, 2560, 1440

    def monitor(self, _point):
        return self.bounds()


def check_shown(name, cond, detail):
    """check() that prints what was presented only when it fails."""
    check(name, cond, "" if cond else detail)


blank = Overlay(MessageBus(), inputs=NoKeys())
blank._window = FakeWindow()
blank._canvas = GdipCanvas(W, HMAX)
blank._on_status(UNAVAILABLE)
blank._on_tick()
pixels = bytes(blank._canvas.buffer)
check_shown("no frame yet: the telemetry status is drawn and shown",
            blank._window.shown and blank._window.presented[-1:] == [status_height(UNAVAILABLE) + 1]
            and any(pixels[i] for i in range(0, W * status_height(UNAVAILABLE) * 4, 7)),
            blank._window.presented)
blank._on_status({"state": "connecting", "target": "127.0.0.1:2942"})
check_shown("a retry keeps the last error on screen", blank._status == UNAVAILABLE, blank._status)
blank._on_frame(with_header("10"))
blank._on_tick()
check_shown("the first frame brings the live panel back",
            blank._window.presented[-1:] == [int(height(blank._state)) + 1], blank._window.presented)
blank._last_frame_at -= STALE_AFTER_S + 1  # the stream went quiet
blank._on_tick()
check_shown("stale frames show the telemetry status, not an empty window",
            blank._window.shown and blank._window.presented[-1:] == [status_height(blank._status) + 1],
            blank._window.presented)

# 9. location, shard and combat signals in the state --------------------------------

from helpers.overlay.state import location_text, short_shard  # noqa: E402

LOC = {"hierarchy": [{"name": "nyx", "display_name": "Nyx System"}, {"display_name": "Nyx"},
                     {"display_name": "People's Service Station Alpha"}], "armistice_zone": True}
check("location: the two innermost levels", location_text(LOC) == "Nyx › People's Service Station Alpha")
check("location: one level alone", location_text({"hierarchy": [{"display_name": "Nyx System"}]}) == "Nyx System")
check("location: falls back to the record name", location_text({"hierarchy": [{"name": "stanton"}]}) == "stanton")
check("location: unknown is empty", location_text(None) == "" and location_text({"hierarchy": []}) == "")
check("shard id shortened to region and instance", short_shard("pub_euw1b_13459838_230") == "euw1b-230")
check("other shard forms shown as they come",
      short_shard("") == "" and short_shard("local") == "local" and short_shard("EU West 230") == "EU West 230")

located_actor = {"vitals": {"health": {"current": 100.0}},
                 "state": {"player_name": "Nachito", "location": LOC, "crime_stat": 2}}
loc_tracker = Tracker()
S = loc_tracker.update(frame(actor=located_actor), 1.0)
check("location, armistice and crime stat read",
      S.location == "Nyx › People's Service Station Alpha" and S.armistice is True and S.crime_stat == 2)
S = loc_tracker.update({k: v for k, v in frame(actor=located_actor).items() if k != "actor"}, 1.1)
check("an actor-less frame keeps them", S.location.startswith("Nyx") and S.armistice and S.crime_stat == 2)
S = loc_tracker.update(frame(actor={"vitals": {"health": {"current": 100.0}},
                                    "state": {"player_name": "Nachito"}}), 1.2)
check("an actor without location or crime stat means unknown, none and outside",
      S.location == "" and S.crime_stat == 0 and S.armistice is False)
loc_tracker.update(frame(actor=located_actor), 1.3)
S = loc_tracker.update(frame(game={"state": "GAME_STATE_LOADING"}, actor=None), 1.4)
check("a new game session clears them", S.location == "" and S.armistice is False and S.crime_stat == 0)
missile_frame = frame()
missile_frame["vehicle"]["state"]["annunciators"] = {"misl": "ANNUNCIATOR_STATE_MAJOR_FLASHING"}
check("missile lock read from the misl annunciator", Tracker().update(missile_frame, 2.0).missile is True)
check("no missile warning, no missile lock", Tracker().update(frame(), 2.0).missile is False)

# 10. the compact layout and the grab drawing -------------------------------------
# 2026-12-19 (user): a compact view at about half the size, "una disposición
# nueva sin bajar tamaños ni cambiar escalas", switched by a button that shows
# while Alt+Shift grabs the overlay.
from helpers.overlay.panel import CW, COMPACT_OWN_H, compact_height, compact_panel, mode_button_rect  # noqa: E402

four = t3.update(frame(), 40.0)
four.participants = [participant(), participant("Pilot_3", "TITAN"),
                     participant("Pilot_4", status="UNDER FIRE"), participant("Pilot_5", status="DOWN")]
check("the compact layout is 420 px wide", CW == 420)
check("compact height: own block, location, mission and one line per participant",
      compact_height(four) == COMPACT_OWN_H + LOCATION_H + MISSION_H + 4 * ROW_H + 3)
check("the tallest compact panel fits the window's bitmap", compact_height(eight_with_event) <= HMAX)


def drawn_beyond_compact(draw, edge_alpha_max=0):
    """Whether `draw` paints anything past the presented width CW.

    Everything from x = CW + 1 on must be untouched in all checks. At
    x == CW the grabbed and status draws may carry the antialiasing of the
    2 px bright edge (alpha up to `edge_alpha_max`); the calm and hot
    compact panels measure zero there (review item 49)."""
    canvas = GdipCanvas(W, HMAX)
    canvas.begin()
    draw(canvas)
    data = bytes(canvas.buffer)
    if any(data[(y * W + x) * 4 + 3] for x in range(CW + 1, W) for y in range(HMAX)):
        return True
    return any(data[(y * W + CW) * 4 + 3] > edge_alpha_max for y in range(HMAX))


check("the compact panel draws nothing beyond 420 px (eight long rows, an event)",
      not drawn_beyond_compact(lambda c: compact_panel(c, eight_with_event)))
hot_compact = Tracker().update(frame(), 42.0)
hot_compact.participants = [participant("Pilot_2", status="UNDER FIRE"),
                            participant("Pilot_3", "TITAN")]
check("the under-fire compact panel draws nothing beyond 420 px",
      not drawn_beyond_compact(lambda c: compact_panel(c, hot_compact)))
check("the grabbed compact panel's bright edge antialiases within 128 at x = 420",
      not drawn_beyond_compact(lambda c: compact_panel(c, hot_compact, grab=True), edge_alpha_max=128))
check("the grabbed compact status panel's bright edge antialiases within 128 at x = 420",
      not drawn_beyond_compact(lambda c: status_panel(c, UNAVAILABLE, width=CW, grab=True),
                               edge_alpha_max=128))

# Review item 48: the compact status frame covers its wrapped hint. The
# fixture UNAVAILABLE carries a short detail; the real client hint is the
# long one that wraps to two lines at CW.
long_unavailable = {"state": "error", "code": "UNAVAILABLE",
                    "hint": STATUS_HINTS["UNAVAILABLE"]}
frame_canvas = GdipCanvas(W, HMAX)
frame_canvas.begin()
status_panel(frame_canvas, long_unavailable, width=CW)
frame_data = bytes(frame_canvas.buffer)
second_line_y = status_height(long_unavailable, CW) - 4
check("the compact status frame covers its second hint line",
      frame_data[(second_line_y * W + 12) * 4 + 3] > 0,
      (second_line_y, frame_data[(second_line_y * W + 12) * 4 + 3]))


def button_area(draw, width):
    """The bytes inside the mode button's rectangle for a layout `width` wide."""
    canvas = GdipCanvas(W, HMAX)
    canvas.begin()
    draw(canvas)
    data = bytes(canvas.buffer)
    x, y, w, h = mode_button_rect(width)
    return b"".join(data[((y + row) * W + x) * 4:((y + row) * W + x + w) * 4] for row in range(h))


check("the mode button sits inside each layout",
      mode_button_rect(W)[0] + mode_button_rect(W)[2] <= W and mode_button_rect(CW)[0] + mode_button_rect(CW)[2] <= CW)
check("grabbing draws the mode button on the full panel",
      button_area(lambda c: panel(c, four, grab=True), W) != button_area(lambda c: panel(c, four), W))
check("grabbing draws the mode button on the compact panel",
      button_area(lambda c: compact_panel(c, four, grab=True), CW) != button_area(lambda c: compact_panel(c, four), CW))
check("grabbing draws the mode button on the status panel",
      button_area(lambda c: status_panel(c, UNAVAILABLE, grab=True), W)
      != button_area(lambda c: status_panel(c, UNAVAILABLE), W))
# Review item 44: the compact status panel wraps the hint instead of cutting it.
from helpers.overlay.panel import STATUS_HINT_H, hint_lines, status_height  # noqa: E402

hint_canvas = GdipCanvas(W, HMAX)
unavailable_hint = STATUS_HINTS["UNAVAILABLE"]
check("the UNAVAILABLE hint fits one line at the full layout",
      hint_lines(hint_canvas, unavailable_hint, W) == [unavailable_hint])
compact_hint_lines = hint_lines(hint_canvas, unavailable_hint, CW)
check("... and wraps to two readable lines at the compact one",
      len(compact_hint_lines) == 2 and all("…" not in line for line in compact_hint_lines)
      and " ".join(compact_hint_lines) == unavailable_hint)
# Zero setup (2026-12-25): the app switches telemetry on and knows the passphrase by
# itself, so no hint sends the player to a setting of the game.
check("the hint with the game closed, or open since before telemetry was switched on", unavailable_hint == (
    "Connects by itself once the game is loaded. If telemetry was just switched on, restart the game."),
    unavailable_hint)
check("no hint asks for a setting the app takes care of",
      not [code for code, hint in STATUS_HINTS.items() if "server.game" in hint or "Options" in hint or "Copy" in hint],
      STATUS_HINTS)
refused_hint = STATUS_HINTS["UNAUTHENTICATED"]
check("the UNAUTHENTICATED hint is whole in both layouts",
      hint_lines(hint_canvas, refused_hint, W) == [refused_hint]
      and " ".join(hint_lines(hint_canvas, refused_hint, CW)) == refused_hint,
      (hint_lines(hint_canvas, refused_hint, W), hint_lines(hint_canvas, refused_hint, CW)))
check("... and says what the app does, and what is left to the player", refused_hint == (
    "The game refused the passphrase. Trying the others known; if this stays, restart the game."),
    refused_hint)
_unavailable = {"state": "error", "code": "UNAVAILABLE", "hint": unavailable_hint}
check("the compact status panel is taller by exactly the hint line",
      status_height(_unavailable, CW) - status_height(_unavailable, W) == STATUS_HINT_H)

on_foot = Tracker().update(frame(vehicle=None), 41.0)
try:
    canvas = GdipCanvas(W, HMAX)
    canvas.begin()
    compact_panel(canvas, on_foot)
    check("the compact panel draws a pilot on foot", any(bytes(canvas.buffer)[i] for i in range(3, W * 40 * 4, 4 * 7)))
except Exception as exc:
    check("the compact panel draws a pilot on foot", False, repr(exc))

# 11. replays: the REPLAY tag, a replay is held while its capture plays, stop clears it
# 2026-12-19 (user): record and play captures inside the app; a replayed frame
# carries "_replay": true.
from helpers.overlay.panel import Changes  # noqa: E402

replayed = Tracker().update(dict(frame(), _replay=True), 1.0)
live_state = Tracker().update(frame(), 1.0)
check("a replayed frame is marked on the state, a live one is not",
      replayed.replay is True and live_state.replay is False)
check("the replay state starts at 1x and not paused",
      replayed.replay_speed == 1.0 and replayed.replay_paused is False)


def drawn_bytes(draw, S):
    canvas = GdipCanvas(W, HMAX)
    canvas.begin()
    draw(canvas, S)
    canvas.end()
    return bytes(canvas.buffer)


plain = drawn_bytes(panel, replayed)
check("the REPLAY tag shows on the panel", plain != drawn_bytes(panel, live_state))
check("the REPLAY tag shows on the compact panel",
      drawn_bytes(compact_panel, replayed) != drawn_bytes(compact_panel, live_state))
replayed.replay_speed = 2.0
check("the tag shows the speed when it is not 1x", drawn_bytes(panel, replayed) != plain)
replayed.replay_speed, replayed.replay_paused = 1.0, True
check("the tag shows the pause", drawn_bytes(panel, replayed) != plain)
changes = Changes()
replayed.replay_paused = False
changes.visible(replayed)
replayed.replay_paused = True
check("pausing redraws the tag", changes.visible(replayed))


def replay_overlay():
    overlay = Overlay(MessageBus(), inputs=NoKeys())
    overlay._window = FakeWindow()
    overlay._canvas = GdipCanvas(W, HMAX)
    return overlay


PAUSED = {"state": "paused", "file": "x.jsonl", "position_s": 3.0, "duration_s": 9.0, "speed": 2.0, "ended": False}
held = replay_overlay()
held._on_frame(dict(with_header("20"), _replay=True))
held._on_playback(PAUSED)
held._last_frame_at -= STALE_AFTER_S + 60  # paused for a minute
held._on_tick()
check_shown("a paused replay keeps its frame on screen, not the telemetry status",
            bool(held._drawn) and held._drawn[0] == "live", held._drawn)
check("the overlay hands the speed and the pause to the panel",
      held._state.replay_speed == 2.0 and held._state.replay_paused is True,
      (held._state.replay_speed, held._state.replay_paused))
held._on_playback(dict(PAUSED, state="playing", speed=1.0))
held._on_tick()
check_shown("a playing replay is held through a gap in its capture",
            held._drawn[0] == "live" and held._state.replay_paused is False, held._drawn)
held._on_playback(dict(PAUSED, state="stopped"))
held._on_tick()
check_shown("stopping the replay takes it off the screen at once",
            held._state is None and held._drawn[0] == "status", held._drawn)

stale_live = replay_overlay()
stale_live._on_frame(with_header("30"))
stale_live._on_playback(PAUSED)  # a capture paused while the frame on screen is live
stale_live._last_frame_at -= STALE_AFTER_S + 1
stale_live._on_tick()
check_shown("live data still goes stale", stale_live._drawn[0] == "status", stale_live._drawn)

seeking = replay_overlay()
for seq in ("5", "6", "7", "5"):  # the last one: a seek back to the start
    seeking._on_frame(dict(with_header(seq), _replay=True))
check("a seek back to an earlier frame is shown, not dropped as a duplicate", seeking._last_sequence == "5")


# Final review: a replay never leaves its state in the live caches. The tracked
# contract is revision-gated, so a live frame after Stop that carries the
# contract without details must show the live mission, not the replayed one.
def with_contract(seq, title=None, replay=False):
    built = with_header(seq)
    tracked = {"revision": "1"}
    if title:
        tracked["details"] = {"title": title, "objectives_total": 2, "objectives_completed": 0,
                              "current_objective": {"text": "Go"}}
    built["actor"]["state"]["tracked_contract"] = tracked
    if replay:
        built["_replay"] = True
    return built


def mission_title(overlay):
    return ((overlay._state.mission or {}).get("title")) if overlay._state is not None else None


carry = replay_overlay()
carry._on_frame(with_contract("50", "Live mission A"))
carry.set_participants([participant()])
carry._on_frame(with_contract("60", "Replayed mission B", replay=True))
check("a replay shows its own mission", mission_title(carry) == "Replayed mission B", mission_title(carry))
check("participants still show during a replay", len(carry._state.participants) == 1)
carry._on_playback(dict(PAUSED, state="stopped"))
carry._on_frame(with_contract("51"))  # live again: the tracked contract, no details
check("after a replay the live mission comes back, not the replayed one",
      mission_title(carry) == "Live mission A", mission_title(carry))


# Game mode (2026-12-21, user): game.game_mode from the API, kept like the shard.
try:
    from helpers.overlay.panel import participant_tags  # noqa: E402
    from helpers.overlay.state import mode_short, mode_tag  # noqa: E402
except ImportError as exc:
    check("the game mode helpers import", False, f"{type(exc).__name__}: {exc}")
else:
    gm = Tracker()
    first = gm.update(frame(), 1.0)
    check("the game mode comes from game.game_mode", getattr(first, "game_mode", None) == "SC_Default",
          getattr(first, "game_mode", None))
    loading = frame(game={"state": "GAME_STATE_LOADING"})
    check("a frame without a game mode keeps the last one", gm.update(loading, 1.1).game_mode == "SC_Default")
    menu = frame(game={"state": "GAME_STATE_FRONT_END", "game_mode": "SC_Frontend"})
    check("the main menu's mode replaces it", gm.update(menu, 1.2).game_mode == "SC_Frontend")
    check("no game mode heard yet: empty", Tracker().update(loading, 1.0).game_mode == "")
    tags_of = (mode_tag("EA_Duel"), mode_tag("SC_Frontend"), mode_tag("SC_Default"), mode_tag(""), mode_tag("SC_Other"))
    check("mode tags: AC for Electronic Access, MENU for the main menu, none in the PU or unknown",
          tags_of == ("AC", "MENU", "", "", ""), tags_of)
    shorts = (mode_short("SC_Default"), mode_short("EA_Duel"), mode_short("SC_Frontend"), mode_short(""))
    check("short names for the window's subtitle", shorts == ("PU", "AC", "MENU", ""), shorts)
    ac = [text for text, _colour in participant_tags({"armistice": False, "crime_stat": 0, "game_mode": "EA_Duel"})]
    check("a participant in Arena Commander carries the AC tag", ac == ["AC"], ac)
    pu = [text for text, _colour in participant_tags({"armistice": True, "crime_stat": 2, "game_mode": "SC_Default"})]
    check("in the PU the tags are ARM and CS as before", pu == ["ARM", "CS 2"], pu)
    old = [text for text, _colour in participant_tags({"armistice": False, "crime_stat": 0})]
    check("a row from an old client (no game mode) has no mode tag", old == [], old)


# On foot (2026-12-21, user): FOOD and DRINK apart, instead of O2 (blood oxygen,
# always 100 in the live capture) and one FOOD bar that showed min(hunger,
# thirst); NO AIR where the air cannot be breathed (the API does not say whether
# the helmet is on; ActorEnvironment.breathable_atmosphere says when it is needed).
try:
    from helpers.overlay.panel import own_bars, own_chips  # noqa: E402
except ImportError as exc:
    check("own_bars and own_chips import", False, f"{type(exc).__name__}: {exc}")
else:
    def on_foot(hunger=80.0, thirst=30.0, environment=None):
        actor = {"vitals": {"health": {"current": 90.0}, "oxygen": {"current": 1.0},
                            "hunger": {"current": hunger}, "thirst": {"current": thirst}},
                 "state": {"locomotion": "ACTOR_LOCOMOTION_STATE_ON_FOOT", "player_name": "Nachito"}}
        if environment is not None:
            actor["environment"] = environment
        built = frame(actor=actor)
        built.pop("vehicle", None)
        return built

    walker = Tracker()
    walking = walker.update(on_foot(environment={"breathable_atmosphere": True}), 1.0)
    bars = own_bars(walking)
    check("on foot the bars are HEALTH, FOOD and DRINK (no O2)", [b[0] for b in bars] == ["HEALTH", "FOOD", "DRINK"],
          [b[0] for b in bars])
    check("FOOD is the hunger and DRINK the thirst, each on its own",
          [round(b[1], 2) for b in bars] == [0.9, 0.8, 0.3], [round(b[1], 2) for b in bars])
    check("in a ship the bars stay HULL, BOOST and H2",
          [b[0] for b in own_bars(Tracker().update(frame(), 1.0))] == ["HULL", "BOOST", "H2"])
    check("breathable air: no chip", own_chips(walking) == [], own_chips(walking))
    no_air = walker.update(on_foot(environment={}), 1.1)  # proto3 leaves a false flag out
    check("air that cannot be breathed, on foot: NO AIR", [chip[0] for chip in own_chips(no_air)] == ["NO AIR"],
          own_chips(no_air))
    gap = frame()
    gap.pop("actor")
    gap.pop("vehicle", None)
    check("a frame without the actor keeps the last air reading", walker.update(gap, 1.2).breathable is False)
    check("an actor without its environment keeps the last air reading", walker.update(on_foot(), 1.3).breathable is False)
    check("nothing heard yet: breathable (no false alarm)", Tracker().update(frame(), 1.0).breathable is True)
    seated = Tracker().update(frame(actor=dict(frame()["actor"], environment={})), 1.0)
    check("in a ship no NO AIR chip (the ship's alarms speak there)", own_chips(seated) == [], own_chips(seated))
    # Sitting without a ship of one's own (a recording of 2026-12-25): sitting down and
    # standing up take 8 s, and in somebody else's ship it is all the time. One's own
    # block said ON FOOT, and the row that the group sees, SEATED.
    def sitting(health=90.0, **more):
        built = on_foot()
        built["actor"]["state"].update(locomotion="ACTOR_LOCOMOTION_STATE_SEATED", **more)
        built["actor"]["vitals"]["health"] = {"current": health}
        return built

    floating = on_foot()
    floating["actor"]["state"]["locomotion"] = "ACTOR_LOCOMOTION_STATE_EVA"
    said = {name: status_line(Tracker().update(built, 1.0))[0] for name, built in {
        "floating": floating, "sitting": sitting(), "a gunner": sitting(crew_role="ACTOR_CREW_ROLE_GUNNER"), "dead in the seat": sitting(health=0.0), "standing": on_foot(),
        "in my ship": frame()}.items()}
    check("who sits without a ship of their own is SEATED in their own block too", said == {
        "floating": "EVA", "sitting": "SEATED", "a gunner": "SEATED", "dead in the seat": "PILOT DOWN", "standing": "ON FOOT", "in my ship": "NOMINAL"}, said)
    watch = Changes()
    watch.visible(walker.update(on_foot(thirst=30.0, environment={"breathable_atmosphere": True}), 2.0))
    check("a new DRINK level redraws",
          watch.visible(walker.update(on_foot(thirst=20.0, environment={"breathable_atmosphere": True}), 2.05)))
    check("the air turning unbreathable redraws", watch.visible(walker.update(on_foot(thirst=20.0, environment={}), 2.1)))


# The main menu and the loading screen (2026-12-21, user): "no me gusta que cuando
# estamos en el menú ponga PILOT DOWN y parpadee en rojo el borde; es una situación
# habitual"; "preferiría que LIVE - MENU se viera en el overlay mejor que lo de
# local_shard". In the 5.0 capture the menu and the loading screen send no actor at
# all (game.state FRONT_END / LOADING, shard id local_shard); a real death sends the
# actor with vitals but no health (proto3 omits 0); 26 actor-less in-game frames
# follow a death until the respawn.
def game_frame(state, game_mode=None, shard="local_shard", actor=None, sequence="1"):
    built = {"header": {"sequence": sequence}, "game": {"state": state, "debug": {"shard_id": shard}}}
    if game_mode:
        built["game"]["game_mode"] = game_mode
    if actor is not None:
        built["actor"] = actor
    return built


WALKER = {"state": {"locomotion": "ACTOR_LOCOMOTION_STATE_ON_FOOT", "player_name": "Nachito"},
          "environment": {"breathable_atmosphere": True}}
ALIVE = dict(WALKER, vitals={"health": {"current": 100.0}, "hunger": {"current": 80.0},
                             "thirst": {"current": 70.0}})
DEAD = dict(WALKER, vitals={})  # the live death frames: vitals without health
MENU = game_frame("GAME_STATE_FRONT_END", "SC_Frontend")
LOADING = game_frame("GAME_STATE_LOADING")


def in_game(actor=None):
    return game_frame("GAME_STATE_IN_GAME", "SC_Default", shard="pub_euw1b_13459838_230", actor=actor)


class Recorder:
    """A canvas that records what the panel draws: every text with its colour,
    every polygon's stroke and every rectangle; widths come from a real GDI+ canvas."""

    def __init__(self):
        self.texts, self.strokes, self.rects = [], [], []
        self._measure = GdipCanvas(W, HMAX)

    def text(self, x, y, s, size, color, align="l", weight=400, glow=None):
        self.texts.append((s, tuple(color[:3])))

    def text_width(self, s, size, weight=400):
        return self._measure.text_width(s, size, weight)

    def poly(self, points, fill=None, stroke=None, sw=1, closed=True, glow=None):
        self.strokes.append(tuple(stroke[:3]) if stroke else None)

    def rect(self, x, y, w, h, fill=None, stroke=None, sw=1, r=0, glow=None):
        self.rects.append((x, y, w, h, tuple(fill[:3]) if fill else None))

    def line(self, *args, **kwargs):
        pass

    def arc(self, *args, **kwargs):
        pass

    def circle(self, *args, **kwargs):
        pass


def recorded(draw, S):
    canvas = Recorder()
    draw(canvas, S)
    return canvas


class InstallConfig:
    """The overlay's config with an install in use; nothing is written to disk."""

    def __init__(self, values):
        self.values = dict(values)

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value, save=True):
        self.values[key] = value


try:
    from helpers.overlay.panel import own_block_height, phase_tag  # noqa: E402
except ImportError as exc:
    check("own_block_height and phase_tag import", False, f"{type(exc).__name__}: {exc}")
else:
    menu_S = Tracker().update(MENU, 1.0)
    check("the main menu is the menu phase, not a death",
          getattr(menu_S, "phase", None) == "menu" and menu_S.dead is False, (getattr(menu_S, "phase", None), menu_S.dead))
    check("... and its status line is not red", status_line(menu_S)[1] != RED, status_line(menu_S))
    loading_S = Tracker().update(LOADING, 1.0)
    check("the loading screen is the loading phase, not a death",
          getattr(loading_S, "phase", None) == "loading" and loading_S.dead is False,
          (getattr(loading_S, "phase", None), loading_S.dead))

    dying = Tracker()
    died = dying.update(in_game(DEAD), 1.0)
    check("a real death in game is still PILOT DOWN in red",
          died.dead is True and status_line(died) == ("PILOT DOWN", RED), (died.dead, status_line(died)))
    check("the actor-less frames after a death keep it", dying.update(in_game(), 1.1).dead is True)
    walking = Tracker()
    walking.update(in_game(ALIVE), 1.0)
    gap = walking.update(in_game(), 1.1)
    check("an actor-less frame in game keeps the last vitals: alive, health 100",
          gap.dead is False and gap.health == 100.0, (gap.dead, gap.health))
    kept = Tracker()
    kept.update(MENU, 1.0)
    check("a frame without a state keeps the phase",
          getattr(kept.update({"header": {"sequence": "2"}, "game": {}}, 1.1), "phase", None) == "menu")
    check("the first phase is the game (today's behaviour)",
          getattr(Tracker().update({"header": {"sequence": "1"}}, 1.0), "phase", None) == "game")
    quitter = Tracker()
    quitter.update(in_game(DEAD), 1.0)
    quitter.update(MENU, 1.1)
    back = quitter.update(in_game(), 1.2)
    check("a game-state change clears the vitals cache: no death carried out of the menu",
          back.dead is False, (back.dead, back.health))
    leaving = Tracker().update(game_frame("GAME_STATE_FRONT_END", "SC_Frontend", actor=ALIVE), 1.0)
    check("the menu phase wins over an actor that is still there",
          getattr(leaving, "phase", None) == "menu" and own_block_height(leaving) == 0,
          (getattr(leaving, "phase", None), own_block_height(leaving)))

    game_S = Tracker().update(in_game(ALIVE), 1.0)
    heights = (own_block_height(menu_S), own_block_height(loading_S), own_block_height(game_S),
               own_block_height(menu_S, compact=True), own_block_height(game_S, compact=True))
    check("the own block: none at the menu or while loading, its height in game",
          heights == (0, 0, OWN_H, 0, COMPACT_OWN_H), heights)
    check("the panel is the own block shorter at the menu", height(menu_S) == height(game_S) - OWN_H,
          (height(menu_S), height(game_S)))
    check("... in the compact layout too", compact_height(menu_S) == compact_height(game_S) - COMPACT_OWN_H,
          (compact_height(menu_S), compact_height(game_S)))

    menu_S.install = loading_S.install = game_S.install = "LIVE"
    tags_seen = (phase_tag(menu_S), phase_tag(loading_S), phase_tag(game_S), phase_tag(Tracker().update(MENU, 1.0)))
    check("phase tags: LIVE \u00b7 MENU, LIVE \u00b7 LOADING, nothing in game, MENU without an install",
          tags_seen == ("LIVE \u00b7 MENU", "LIVE \u00b7 LOADING", "", "MENU"), tags_seen)

    for name, draw in (("panel", panel), ("compact panel", compact_panel)):
        canvas = recorded(draw, menu_S)
        words = [text for text, _colour in canvas.texts]
        check(f"the {name} at the menu shows LIVE \u00b7 MENU in cyan where the shard goes",
              ("LIVE \u00b7 MENU", CYAN) in canvas.texts, canvas.texts)
        check(f"the {name} at the menu has no own block, no PILOT DOWN and no local_shard",
              not ({"PILOT", "PILOT DOWN", "HEALTH", "local_shard"} & set(words)), words)
        check(f"the {name} at the menu strokes nothing in red", RED not in canvas.strokes, canvas.strokes)
    in_game_words = [text for text, _colour in recorded(panel, game_S).texts]
    check("in game the short shard shows and the phase tag does not",
          "euw1b-230" in in_game_words and "LIVE \u00b7 MENU" not in in_game_words, in_game_words)

    phases = Tracker()
    at_menu = phases.update(game_frame("GAME_STATE_FRONT_END", "SC_Frontend", sequence="1"), 1.0)
    watch_phase = Changes()
    watch_phase.visible(at_menu)
    loading_again = phases.update(game_frame("GAME_STATE_LOADING", "SC_Frontend", sequence="2"), 1.0)
    check("the phase changing redraws", watch_phase.visible(loading_again))
    watch_install = Changes()
    at_menu.install = "LIVE"
    watch_install.visible(at_menu)
    at_menu.install = "PTU"
    check("the install changing at the menu redraws", watch_install.visible(at_menu))

    where = Overlay(MessageBus(), InstallConfig({"game.installs": {"LIVE": "C:/x"}, "game.environment": "LIVE"}),
                    inputs=NoKeys())
    where._window = FakeWindow()
    where._canvas = GdipCanvas(W, HMAX)
    where._on_frame(game_frame("GAME_STATE_FRONT_END", "SC_Frontend", sequence="77"))
    where._on_tick()
    check("the overlay hands the install in use to the panel", getattr(where._state, "install", None) == "LIVE",
          getattr(where._state, "install", None))
    check_shown("... and presents the menu panel without the own block",
                where._window.presented[-1:] == [LOCATION_H + MISSION_H + 3 + 1], where._window.presented)


# The group at the menu (2026-12-21): a peer at the main menu or loading sends
# MENU / LOADING instead of DOWN; such rows are grey, without bars, and the MENU
# tag is not repeated next to them. A v0.1.2 peer still sends DOWN with its game
# mode, and keeps its MENU tag.
from helpers.overlay.panel import STATUS_COLORS, participant_tags  # noqa: E402

menu_peer = {"status": "MENU", "game_mode": "SC_Frontend", "armistice": False, "crime_stat": 0}
check("MENU and LOADING are grey", (STATUS_COLORS.get("MENU"), STATUS_COLORS.get("LOADING")) == (DIM, DIM),
      (STATUS_COLORS.get("MENU"), STATUS_COLORS.get("LOADING")))
tag_words = [text for text, _colour in participant_tags(menu_peer)]
check("a MENU status gets no MENU tag next to it", tag_words == [], tag_words)
tag_words = [text for text, _colour in participant_tags(dict(menu_peer, status="LOADING"))]
check("a LOADING status neither", tag_words == [], tag_words)
tag_words = [text for text, _colour in participant_tags(dict(menu_peer, status="DOWN"))]
check("a v0.1.2 peer at the menu (DOWN) keeps its MENU tag", tag_words == ["MENU"], tag_words)
tag_words = [text for text, _colour in participant_tags({"status": "FLYING", "game_mode": "EA_Duel"})]
check("the AC tag stays", tag_words == ["AC"], tag_words)
# Final review: the spec drops only the MENU tag ("the AC tag stays as it is"): a
# friend loading into Arena Commander still says where they are going.
tag_words = [text for text, _colour in participant_tags({"status": "LOADING", "game_mode": "EA_Duel"})]
check("the AC tag stays next to LOADING too", tag_words == ["AC"], tag_words)

menu_row = dict(participant(handle="Ana", ship="", status="MENU", location="", shard="pub_euw1b_13459838_230"),
                faces=[], hull=0.0, health=0.0, game_mode="SC_Frontend")
row_state = Tracker().update(in_game(ALIVE), 1.0)
row_state.participants = [menu_row]
row_y = OWN_H + LOCATION_H + MISSION_H
drawn_row = recorded(panel, row_state)
check("a MENU row shows MENU in grey", ("MENU", DIM) in drawn_row.texts, drawn_row.texts)
bar_rects = [r for r in drawn_row.rects if 200 <= r[0] < 270 and row_y <= r[1] < row_y + ROW_H]
check("a MENU row draws no shield, hull or health bar", bar_rects == [], bar_rects)

menu_mine = Tracker().update(MENU, 1.0)  # my shard is local_shard
menu_mine.participants = [dict(menu_row, status="FLYING", ship="TITAN")]
shard_colours = [colour for text, colour in recorded(panel, menu_mine).texts if text == "euw1b-230"]
check("at the menu my local_shard does not paint a peer's shard amber", shard_colours == [DIM], shard_colours)
playing = Tracker().update(in_game(ALIVE), 1.0)  # in game on pub_euw1b_13459838_230
playing.participants = [dict(menu_row, status="FLYING", ship="TITAN", shard="pub_euw1b_13459838_117")]
shard_colours = [colour for text, colour in recorded(panel, playing).texts if text == "euw1b-117"]
check("in game a peer on another shard is still amber", shard_colours == [AMBER], shard_colours)

# Final review: a friend at the menu, built from the real broadcast (this version)
# and as a v0.1.2 peer sends it (DOWN, local_shard), seen from my overlay in game.
from helpers.realtime.payload import player_state_payload  # noqa: E402

menu_broadcast = player_state_payload(Tracker().update(MENU, 1.0), "Ana")
for version, sent in (("this version", menu_broadcast),
                      ("v0.1.2", dict(menu_broadcast, status="DOWN", shard="local_shard"))):
    viewer = Tracker().update(in_game(ALIVE), 1.0)
    viewer.participants = [participant_from_envelope("Ana", sent)]
    for layout, draw in (("full", panel), ("compact", compact_panel)):
        drawn_texts = recorded(draw, viewer).texts
        check(f"a friend at the menu ({version}) shows no local_shard on my {layout} overlay",
              not any(text.startswith("local_sha") for text, _colour in drawn_texts), drawn_texts)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")