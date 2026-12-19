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
import wx
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.overlay.panel import (  # noqa: E402
    EVENT_H,
    MISSION_H,
    OWN_H,
    ROW_H,
    W,
    Changes,
    alarms,
    event_line,
    height,
    panel,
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


def participant(handle="Pilot_2", ship="TAURUS", status="FLYING", mission=None):
    return {
        "handle": handle, "ship": ship,
        "faces": [0.9, 0.8, 1.0, 0.7], "hull": 0.85, "health": 100.0,
        "status": status, "mission": mission,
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
check("approved panel is 372 wide", W == 372)
check("height with four participants, no event line", height(S10) == OWN_H + MISSION_H + 4 * ROW_H + 3 == 226)
S10.events = [(1.0, "kill", "Enemy Taurus")]
check("approved 372x241 panel is four participants plus an event line",
      height(S10) == OWN_H + MISSION_H + 4 * ROW_H + EVENT_H == 241)
S10.participants = []
S10.events = []
check("height without participants or events", height(S10) == OWN_H + MISSION_H + 3)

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

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")