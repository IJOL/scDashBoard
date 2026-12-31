r"""What the web panel shows, out of a telemetry frame (helpers.web.state).

Run from the project root:  .venv\Scripts\python.exe -B tests\test_web_state.py

Plan 2026-12-28-web-panel-1, Task 1. Frames are dicts as FRAME_CHANNEL carries them: the
names of types.proto, with zeros, falses and empty texts left out. The clock is moved by
hand. No game, no window, no config.
"""

import copy
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

from helpers.services.capture import REPLAY_KEY  # noqa: E402
from helpers.web.state import PageState, Warnings  # noqa: E402

failures = []
NO_DATA = 3.4028234663852886e38
ANN = "ANNUNCIATOR_STATE_"
GEAR = "VEHICLE_COMPONENT_DEPLOYMENT_STATE_"


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


def same(name, got, wanted):
    check(name, got == wanted and type(got) is type(wanted), f"{got!r}, not {wanted!r}")


def section(name, body):
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def vehicle():
    return {
        "name": "Cutlass Black", "class_name": "DRAK_Cutlass_Black", "manufacturer": "Drake", "lights_enabled": True, "health": 0.86,
        "master_mode": {"mode": "VEHICLE_MASTER_MODE_SCM", "spooled": True},
        "power": {"powerplants": True, "engines": True, "weapons": True, "shield_generators": True},
        "doors": {"open_state": "DOOR_OPEN_STATE_CLOSED", "lock_state": "DOOR_LOCK_STATE_LOCKED"},
        "annunciators": {"radr": ANN + "NOMINAL", "misl": ANN + "OFF"},
        "quantum_travel": {"state": "QUANTUM_TRAVEL_STATE_IDLE"},
        "flight": {
            "state": {"gear": GEAR + "RETRACTED", "vtol": GEAR + "RETRACTED"},
            "settings": {"ifcs_coupled": {"enabled": True, "active": True}, "ifcs_g_safe": {"enabled": True, "active": True},
                         "ifcs_speed_limiter": {"enabled": True}},
            "instruments": {"radar_altitude": 240.0, "vertical_speed_indicator": -6.0, "hydrogen_fuel": 0.71, "quantum_fuel": 0.64},
        },
    }


def actor():
    return {
        "vitals": {"health": {"current": 100.0, "max": 100.0}, "oxygen": {"current": 0.98, "max": 1.0},
                   "hunger": {"current": 64.0, "max": 100.0}, "thirst": {"current": 51.0, "max": 100.0}, "heart_rate": 72.0},
        "environment": {"external_temperature": -38.0},
        "state": {
            "player_name": "Demo_Pilot", "uec_balance": "123456", "locomotion": "ACTOR_LOCOMOTION_STATE_ON_FOOT",
            "location": {"hierarchy": [{"id": "Stanton1", "display_name": "Hurston"}, {"id": "X", "display_name": "Everus Harbor"}]},
        },
    }


def ship_frame(change=None):
    frame = {"game": {"state": "GAME_STATE_IN_GAME"}, "vehicle": {"state": vehicle()}, "actor": actor(),
             "weapons": {"countermeasures": [{"type": "COUNTERMEASURE_TYPE_DECOY", "amount": 20}, {"type": "COUNTERMEASURE_TYPE_DECOY", "amount": 4},
                                             {"type": "COUNTERMEASURE_TYPE_NOISE", "amount": 8}]}}
    frame["actor"]["state"]["locomotion"] = "ACTOR_LOCOMOTION_STATE_SEATED"
    if change:
        change(frame)
    return frame


def foot_frame(change=None):
    frame = {"game": {"state": "GAME_STATE_IN_GAME"}, "actor": actor()}
    if change:
        change(frame)
    return frame


def page():
    clock = Clock()
    return PageState(clock=clock), clock


def shown(frame, buttons=True):
    state, _clock = page()
    state.heard(copy.deepcopy(frame))
    out = state.shown(buttons)
    json.dumps(out, allow_nan=False)
    return out


SHIP = {"name": "Cutlass Black", "class": "DRAK_Cutlass_Black", "hull": 86, "altitude": 240.0, "sea": False, "climb": -6.0, "landed": False,
        "mode": "SCM", "spooling": False, "h2": 71, "quantum": 64, "decoys": 24, "noise": 8,
        "on": {"power": True, "engines": True, "shields": True, "weapons": True, "lights": True, "gear": False, "vtol": False,
               "quantum": False, "decoupled": False, "gsafe": True, "limiter": False, "doors": False, "locks": True},
        "moving": [], "jump": None}
FOOT = {"eva": False, "seated": False, "health": 100, "ceiling": 100, "oxygen": 98, "breathable": False, "armistice": False, "crimes": 0,
        "food": 64, "drink": 51, "heart": 72, "outside": -38, "helmet": None}


def the_ship():
    out = shown(ship_frame())
    same("a ship: the whole of it", out["ship"], SHIP)
    same("a ship: nobody on foot", out["foot"], None)
    same("a ship: the rest", {k: out[k] for k in out if k not in ("ship", "foot")},
         {"link": "live", "replay": False, "buttons": True, "where": "ship", "place": "Everus Harbor",
          "warning": {"name": "", "full": False}, "mission": None, "others": [], "ended": None, "art": None})


def on_foot():
    out = shown(foot_frame())
    same("on foot: the whole of it", out["foot"], FOOT)
    same("on foot: no ship", (out["ship"], out["where"]), (None, "foot"))

    def eva(frame):
        frame["actor"]["state"]["locomotion"] = "ACTOR_LOCOMOTION_STATE_EVA"
        frame["actor"]["state"]["crime_stat"] = 2
        frame["actor"]["state"]["location"]["armistice_zone"] = True
        frame["actor"]["environment"]["breathable_atmosphere"] = True
        frame["actor"]["vitals"]["health"]["max"] = 95.161285
    got = shown(foot_frame(eva))["foot"]
    same("on foot: EVA, wanted, in armistice, with air, wounded",
         (got["eva"], got["crimes"], got["armistice"], got["breathable"], got["ceiling"]), (True, 2, True, True, 95))


def left_out():
    def empty(frame):
        frame["vehicle"]["state"].update(power={}, doors={"open_state": "DOOR_OPEN_STATE_OPENED", "lock_state": "DOOR_LOCK_STATE_UNLOCKED"})
        del frame["vehicle"]["state"]["lights_enabled"]
        frame["vehicle"]["state"]["flight"]["settings"] = {"ifcs_coupled": {}, "ifcs_g_safe": {}, "ifcs_speed_limiter": {}}
        frame["vehicle"]["state"]["flight"]["instruments"] = {}
    got = shown(ship_frame(empty))["ship"]
    same("left out: an empty power message is all off", [got["on"][k] for k in ("power", "engines", "shields", "weapons")], [False] * 4)
    same("left out: lights off, doors open and unlocked", (got["on"]["lights"], got["on"]["doors"], got["on"]["locks"]), (False, True, False))
    same("left out: not coupled is decoupled", (got["on"]["decoupled"], got["on"]["gsafe"], got["on"]["limiter"]), (True, False, False))
    same("left out: no hydrogen left is 0, and no quantum drive is not known", (got["h2"], got["quantum"]), (0, None))

    def gone(frame):
        for name in ("power", "doors", "flight", "master_mode", "quantum_travel", "annunciators", "health"):
            del frame["vehicle"]["state"][name]
        del frame["weapons"]
    got = shown(ship_frame(gone))["ship"]
    known = {k: v for k, v in got["on"].items() if v is not None}
    same("left out: what has no message is not known", known, {"lights": True})
    same("left out: the figures are not known either",
         [got[k] for k in ("hull", "altitude", "climb", "mode", "h2", "quantum", "decoys", "noise", "jump")], [None] * 9)

    def no_counter(frame):
        frame["weapons"] = {}
    got = shown(ship_frame(no_counter))["ship"]
    same("left out: a ship that carries no countermeasures has none", (got["decoys"], got["noise"]), (0, 0))


def no_data():
    def height(metres):
        return shown(ship_frame(lambda frame: frame["vehicle"]["state"]["flight"]["instruments"].update(radar_altitude=metres)))["ship"]["altitude"]
    def both(radar, sea):
        got = shown(ship_frame(lambda frame: frame["vehicle"]["state"]["flight"]["instruments"].update(radar_altitude=radar, altitude=sea)))["ship"]
        return got["altitude"], got["sea"]
    none = 3.4028234663852886e38
    same("near the ground, how far it is; higher, what the game gives is over the sea; and that alone when the radar says nothing",
         [both(155.0, 4804.0), both(2892.0, 2893.0), both(none, 3100.0), both(none, none), both(1500.0, none)], [(155.0, False), (2892.0, True), (3100.0, True), (None, False), (1500.0, False)])
    same("in space there is no altitude, whatever the radar says", [height(metres) for metres in (0.0, 240.0, 420000.0, 96915825000.0)], [0.0, 240.0, 420000.0, None])

    for bad in (NO_DATA, "NaN", "Infinity", "-Infinity", float("nan"), float("inf"), "some text"):
        def spoil(frame, bad=bad):
            state = frame["vehicle"]["state"]
            state["health"] = bad
            state["flight"]["instruments"] = dict.fromkeys(("radar_altitude", "vertical_speed_indicator", "hydrogen_fuel", "quantum_fuel"), bad)
            state["quantum_travel"] = {"state": "QUANTUM_TRAVEL_STATE_TRAVELING", "eta_seconds": bad, "remaining_distance_m": bad}
        got = shown(ship_frame(spoil))["ship"]
        same(f"no data {bad!r}: the ship", [got[k] for k in ("hull", "altitude", "climb", "h2", "quantum")], [None] * 5)
        same(f"no data {bad!r}: the jump", (got["jump"]["eta"], got["jump"]["left"]), (None, None))

        def spoil_foot(frame, bad=bad):
            for name in ("health", "oxygen", "hunger", "thirst"):
                frame["actor"]["vitals"][name] = {"current": bad, "max": bad}
            frame["actor"]["vitals"]["heart_rate"] = bad
            frame["actor"]["environment"]["external_temperature"] = bad
        got = shown(foot_frame(spoil_foot))["foot"]
        same(f"no data {bad!r}: on foot", [got[k] for k in ("health", "oxygen", "food", "drink", "heart", "outside")], [None] * 6)

    def no_actor_parts(frame):
        del frame["actor"]["vitals"], frame["actor"]["environment"], frame["actor"]["state"]["location"]
    out = shown(foot_frame(no_actor_parts))
    same("no data: no vitals, no surroundings, no place",
         ([out["foot"][k] for k in ("health", "ceiling", "oxygen", "food", "drink", "heart", "outside", "breathable", "armistice")], out["place"]),
         ([None] * 9, ""))


def whole_numbers():
    for value, wanted in ((1.0, 100), (0.999, 99), (0.5, 50), (0.004, 1), (0.0, 0), (1.2, 100), (-0.1, 0), (0.57, 57), (0.29, 29), (0.5699999928474426, 57)):
        def hull(frame, value=value):
            frame["vehicle"]["state"]["health"] = value
        same(f"whole numbers: a hull of {value}", shown(ship_frame(hull))["ship"]["hull"], wanted)


def every_figure():
    for value in range(101):
        def body(frame, value=float(value)):
            frame["actor"]["vitals"].update(health={"current": value, "max": 100.0}, hunger={"current": value, "max": 100.0},
                                            thirst={"current": value, "max": 100.0}, oxygen={"current": value / 100, "max": 1.0})
        got = shown(foot_frame(body))["foot"]
        if [got[key] for key in ("health", "food", "drink", "oxygen")] != [value] * 4:
            check(f"every figure is itself: {value}", False, got)
    check("every figure from 0 to 100 is itself", True)

    def barely(frame):
        frame["actor"]["vitals"]["health"]["current"] = 0.3
    same("somebody alive never says 0", shown(foot_frame(barely))["foot"]["health"], 1)


def moving_parts():
    for word, on, moving in (("DEPLOYED", True, False), ("RETRACTED", False, False), ("DEPLOYING", None, True), ("RETRACTING", None, True),
                             ("UNSPECIFIED", None, False)):
        for part in ("gear", "vtol"):
            def turn(frame, part=part, word=word):
                frame["vehicle"]["state"]["flight"]["state"][part] = GEAR + word
            got = shown(ship_frame(turn))["ship"]
            same(f"{part} {word}", (got["on"][part], part in got["moving"]), (on, moving))

    def nav(frame):
        frame["vehicle"]["state"]["master_mode"] = {"mode": "VEHICLE_MASTER_MODE_NAVIGATION"}
        frame["vehicle"]["state"]["flight"]["state"]["is_landed"] = True
    got = shown(ship_frame(nav))["ship"]
    same("NAV that is not ready, landed", (got["mode"], got["spooling"], got["landed"]), ("NAV", True, True))


def the_jump():
    def going(frame, **more):
        frame["vehicle"]["state"]["quantum_travel"] = {"destination": {"id": "X", "display_name": "Port Tressler"}, **more}
    out = shown(ship_frame(lambda f: going(f, state="QUANTUM_TRAVEL_STATE_ALIGNING", calibration_ratio=0.4)))["ship"]
    same("the jump: aligning", (out["jump"], out["on"]["quantum"]),
         ({"state": "aligning", "to": "Port Tressler", "eta": None, "left": None, "ready": 40}, True))
    out = shown(ship_frame(lambda f: going(f, state="QUANTUM_TRAVEL_STATE_TRAVELING", eta_seconds=95.0, remaining_distance_m=1.2e9)))["ship"]
    same("the jump: travelling", ({k: out["jump"][k] for k in ("state", "to", "eta", "left")}, out["on"]["quantum"]),
         ({"state": "travelling", "to": "Port Tressler", "eta": 95.0, "left": 1.2e9}, True))
    for word in ("IDLE", "COOLDOWN", "OFF"):
        same(f"the jump: none while {word}", shown(ship_frame(lambda f, w=word: going(f, state="QUANTUM_TRAVEL_STATE_" + w)))["ship"]["jump"], None)


def from_one_to_another():
    state, clock = page()

    def hurt(frame):
        frame["vehicle"]["state"]["annunciators"]["misl"] = ANN + "MAJOR_FLASHING"
        frame["vehicle"]["state"]["quantum_travel"] = {"state": "QUANTUM_TRAVEL_STATE_TRAVELING", "eta_seconds": 95.0}
    state.heard(ship_frame(hurt))
    same("out of the ship: the warning was there", state.shown(True)["warning"], {"name": "missile", "full": True})
    clock.now += 0.1
    state.heard(foot_frame())
    out = state.shown(True)
    same("out of the ship: nothing of it stays", (out["ship"], out["where"], out["warning"]), (None, "foot", {"name": "", "full": False}))
    state.heard({"game": {"state": "GAME_STATE_IN_GAME"}, "actor": actor(), "vehicle": {"state": {"class_name": "RSI_Aurora_MR", "name": "Aurora MR"}}})
    got = state.shown(True)["ship"]
    same("another ship: nothing of the first", (got["name"], got["hull"], got["jump"], got["on"]["power"], got["mode"]),
         ("Aurora MR", None, None, None, None))


def old_figures():
    state, clock = page()
    same("before the first frame", state.shown(True),
         {"link": "no_game", "replay": False, "buttons": False, "where": "", "place": "", "ship": None, "foot": None,
          "warning": {"name": "", "full": False}, "mission": None, "others": [], "ended": None, "art": None})
    state.heard(ship_frame())
    clock.now += 2.9
    same("2.9 s old: still there", state.shown(True)["where"], "ship")
    clock.now += 0.2
    out = state.shown(True)
    same("3.1 s old: nothing", (out["link"], out["where"], out["place"], out["ship"], out["foot"], out["mission"], out["buttons"]),
         ("waiting", "", "", None, None, None, False))
    state, clock = page()
    state.heard(ship_frame())
    for _ in range(32):  # 3.2 s of frames that no longer bring the weapons
        clock.now += 0.1
        frame = ship_frame()
        del frame["weapons"]
        state.heard(frame)
    got = state.shown(True)["ship"]
    same("a part that stops coming goes, and the rest stays", (got["decoys"], got["noise"], got["hull"]), (None, None, 86))
    state, clock = page()
    state.heard(ship_frame())
    clock.now += 0.1
    state.heard({"game": {"state": "GAME_STATE_FRONT_END"}})
    out = state.shown(True)
    same("the main menu", (out["link"], out["where"], out["ship"], out["foot"]), ("live", "", None, None))


def the_link():
    for content, wanted in (({"state": "error", "code": "UNAUTHENTICATED"}, "passphrase"), ({"state": "error", "code": "UNAVAILABLE"}, "no_game"),
                            ({"state": "connecting"}, "no_game"), ({"state": "stopped"}, "no_game"), ({"state": "connected"}, "waiting")):
        state, _clock = page()
        state.status(content)
        same(f"the link: {content}", state.shown(True)["link"], wanted)
    state, _clock = page()
    state.status({"state": "error", "code": "UNAUTHENTICATED"})
    state.status({"state": "connecting"})
    same("the link: trying again does not forget the passphrase", state.shown(True)["link"], "passphrase")
    state.status({"state": "connected"})
    state.heard(ship_frame())
    same("the link: a frame is live", state.shown(True)["link"], "live")
    state.status({"state": "error", "code": "UNAVAILABLE"})
    out = state.shown(True)
    same("the link: the game that ends takes its figures at once", (out["link"], out["where"]), ("no_game", ""))


def a_replay():
    frame = ship_frame()
    frame[REPLAY_KEY] = {"speed": 1.0}
    out = shown(frame)
    same("a replay", (out["replay"], out["buttons"], out["where"]), (True, False, "ship"))
    same("buttons off in SETTINGS", shown(ship_frame(), buttons=False)["buttons"], False)


def nothing_private():
    for frame in (ship_frame(), foot_frame()):
        text = json.dumps(shown(frame))
        check("nothing private: no name, no balance", "Demo_Pilot" not in text and "123456" not in text, text)


def the_mission():
    details = {"contract_id": "c", "title": "Bounty Hunt", "giver_name": "Bounty Guild", "current_objective": {"text": "Neutralize the target"},
               "objectives_completed": 1, "objectives_total": 3, "ends_at_unix_ms": "1798470965000"}

    def with_contract(revision, body=None):
        def change(frame):
            frame["actor"]["state"]["tracked_contract"] = {"revision": revision, **({"details": body} if body else {})}
        return ship_frame(change)
    state, clock = page()
    state.heard(with_contract(4, details))
    wanted = {"title": "Bounty Hunt", "giver": "Bounty Guild", "objective": "Neutralize the target", "done": 1, "total": 3, "ends": 1798470965.0, "objectives": []}
    same("the mission", state.shown(True)["mission"], wanted)
    clock.now += 0.1
    state.heard(with_contract(4))
    same("the mission: the same revision without details", state.shown(True)["mission"], wanted)
    state.heard(with_contract(5))
    same("the mission: another revision without details is not the old one", state.shown(True)["mission"], None)
    state.heard(with_contract(5, {**details, "title": "Courier"}))
    same("the mission: another one", state.shown(True)["mission"]["title"], "Courier")
    state.heard(ship_frame())
    same("the mission: none tracked", state.shown(True)["mission"], None)
    plain = {"title": "Courier"}
    state.heard(with_contract(6, plain))
    same("the mission: what it leaves out", state.shown(True)["mission"],
         {"title": "Courier", "giver": "", "objective": "", "done": 0, "total": 0, "ends": None, "objectives": []})


def from_the_log():
    def one(ident, title, *objectives, contract=""):
        return {"id": ident, "contract": contract, "title": title, "objectives": [{"text": t, "state": s, "optional": o} for t, s, o in objectives]}
    log = {"helmet": {"on": True, "where": ""}, "ended": {"title": "Old one", "how": "failed"}, "active": [
        one("m1", "Bounty Hunt [175 Rep]", ("Go there", "done", False), ("Neutralize the target", "pending", False), ("Look around", "pending", True), contract="c"),
        one("m2", "Courier", ("Pick it up 0/3", "done", False), ("Leave it", "pending", False)), one("m3", "Empty one")]}
    details = {"contract_id": "c", "title": "Bounty Hunt", "current_objective": {"text": "Neutralize the target"}, "objectives_completed": 1, "objectives_total": 2}

    def tracking(details=details):
        def change(frame):
            frame["actor"]["state"]["tracked_contract"] = {"revision": 1, "details": details}
        return change
    given = [log]
    state = PageState(clock=Clock(), log=lambda: given[0])
    state.heard(ship_frame(tracking()))
    out = state.shown(True)
    same("the tracked contract, by its id, with all its objectives", out["mission"]["objectives"], log["active"][0]["objectives"])
    same("the others, the newest first, each with what comes next", out["others"],
         [{"title": "Empty one", "objective": "", "done": 0, "total": 0}, {"title": "Courier", "objective": "Leave it", "done": 1, "total": 2}])
    same("the one that has ended", out["ended"], {"title": "Old one", "how": "failed"})
    state.heard(ship_frame(tracking({**details, "contract_id": "", "title": "Courier"})))
    same("with no id, by its title", (len(state.shown(True)["mission"]["objectives"]), [o["title"] for o in state.shown(True)["others"]]), (2, ["Empty one", "Bounty Hunt [175 Rep]"]))
    state.heard(ship_frame(tracking({**details, "contract_id": "z", "title": "Of nobody"})))
    same("one that the log does not have", (state.shown(True)["mission"]["objectives"], len(state.shown(True)["others"])), ([], 3))
    state.heard(ship_frame())
    same("none tracked: all of them are others", (state.shown(True)["mission"], len(state.shown(True)["others"])), (None, 3))
    state.heard(foot_frame())
    same("the helmet", state.shown(True)["foot"]["helmet"], {"on": True, "where": ""})
    replay = foot_frame()
    replay[REPLAY_KEY] = {"speed": 1.0}
    state.heard(replay)
    out = state.shown(True)
    same("a capture that is played shows what the log said then, which is what it is given (AppServices)",
         (out["foot"]["helmet"], len(out["others"]), out["ended"]), ({"on": True, "where": ""}, 3, {"title": "Old one", "how": "failed"}))
    given[0] = None
    same("... and one of before 2026-12-30 has none", (state.shown(True)["foot"]["helmet"], state.shown(True)["others"]), (None, []))
    given[0] = None
    state.heard(foot_frame())
    same("the log switched off", (state.shown(True)["foot"]["helmet"], state.shown(True)["others"]), (None, []))


def the_drawings():
    atlas = types.SimpleNamespace(build="9.9.9.123", ships={"drak_cutlass": (0, 0, 0, 0)})
    given = [atlas]
    state = PageState(clock=Clock(), atlas=lambda: given[0])
    state.heard(ship_frame())
    same("the drawings: of which game, and of which ship", state.shown(True)["art"], {"build": "9.9.9.123", "ship": "drak_cutlass"})
    state.heard({"game": {"state": "GAME_STATE_IN_GAME"}, "actor": actor(), "vehicle": {"state": {"class_name": "XIAN_Scout"}}})
    same("... a ship with none", state.shown(True)["art"], {"build": "9.9.9.123", "ship": ""})
    given[0] = None
    same("... no atlas", state.shown(True)["art"], None)


def the_warnings():
    def look(clock, warnings, at, radr="OFF", misl="OFF"):
        clock.now = 1000.0 + at
        got = warnings.look({"radr": ANN + radr, "misl": ANN + misl})
        return got["name"], got["full"]
    clock = Clock()
    w = Warnings(clock)
    steps = ((0.0, "MAJOR_ON", ("", False), "targeted: not at once"), (0.2, "MAJOR_ON", ("", False), "targeted: not at 0.2 s"),
             (0.3, "MAJOR_FLASHING", ("targeted", True), "targeted: after a quarter of a second, blinking or not"),
             (2.2, "MAJOR_ON", ("targeted", True), "targeted: the whole window for 2 s"), (2.4, "MAJOR_ON", ("targeted", False), "targeted: then a frame"),
             (3.0, "OFF", ("", False), "targeted: over"), (5.0, "MAJOR_ON", ("", False), "targeted again: not at once"),
             (5.3, "MAJOR_ON", ("targeted", False), "targeted again within 10 s: only the frame"), (6.0, "OFF", ("", False), "over again"),
             (16.5, "MAJOR_ON", ("", False), "after 10 s without it"), (16.8, "MAJOR_ON", ("targeted", True), "after 10 s without it: the whole window"))
    for at, radr, wanted, name in steps:
        same(name, look(clock, w, at, radr=radr), wanted)
    # As the panel asks, ten times a second: a recorded flight never had the whole window (2026-12-28).
    w, story = Warnings(clock), []
    for tenth in range(400):  # targeted from 5 to 9 s, from 12 to 15 and from 30 to 34
        now = tenth / 10
        got = look(clock, w, now, radr="MAJOR_ON" if 5 <= now < 9 or 12 <= now < 15 or 30 <= now < 34 else "NOMINAL")
        if not story or story[-1][1] != got:
            story.append((now, got))
    same("asked all the time: whole, frame, nothing; only the frame when it is soon again; and whole after 10 s",
         [got for _now, got in story], [("", False), ("targeted", True), ("targeted", False), ("", False), ("targeted", False), ("", False),
                                        ("targeted", True), ("targeted", False), ("", False)])
    w = Warnings(clock)
    look(clock, w, 0.0, radr="MINOR_ON")
    same("targeted: a minor one says nothing", look(clock, w, 1.0, radr="MINOR_FLASHING"), ("", False))
    for misl, wanted in (("MAJOR_FLASHING", ("missile", True)), ("MAJOR_ON", ("locked", True)), ("MINOR_ON", ("locked", True)),
                         ("MINOR_FLASHING", ("locked", True)), ("NOMINAL", ("", False)), ("OFF", ("", False)), ("UNSPECIFIED", ("", False))):
        same(f"MISL {misl}", look(clock, Warnings(clock), 0.0, misl=misl), wanted)
    w = Warnings(clock)
    look(clock, w, 0.0, radr="MAJOR_ON")
    same("a missile goes before being targeted", look(clock, w, 1.0, radr="MAJOR_ON", misl="MAJOR_FLASHING"), ("missile", True))
    same("a missile lasts as long as it does", look(clock, w, 60.0, radr="MAJOR_ON", misl="MAJOR_FLASHING"), ("missile", True))
    for nothing in (None, {}):
        got = Warnings(clock).look(nothing)
        same(f"no lights {nothing}", (got["name"], got["full"]), ("", False))


for title, body in (("a ship", the_ship), ("on foot", on_foot), ("left out", left_out), ("no data", no_data), ("whole numbers", whole_numbers), ("every figure", every_figure),
                    ("moving parts", moving_parts), ("the jump", the_jump), ("from one to another", from_one_to_another), ("old figures", old_figures),
                    ("the link", the_link), ("a replay", a_replay), ("nothing private", nothing_private), ("the mission", the_mission), ("from the log", from_the_log), ("the drawings", the_drawings),
                    ("the warnings", the_warnings)):
    section(title, body)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures).encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
