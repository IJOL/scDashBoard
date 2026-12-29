r"""Tests for the `combat` part of what each app tells its group: how a ship and its
pilot are holding up, for the overlay's PVP mode.

Run from the project root:  .venv\Scripts\python.exe tests\test_combat.py

Three things: what the tracker learns of a player who sits without flying, what goes
out once a second, and what is accepted from the others. Whatever a peer sends can
neither raise nor leave its column, and an app that sends nothing of this is a pilot
like any other.
"""

import copy
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


def finish():
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


from helpers.overlay.state import Tracker  # noqa: E402

try:
    from helpers.realtime.payload import (  # noqa: E402
        STATUS_SEATED, combat_payload, participant_from_envelope, participant_status, player_state_payload,
    )
except ImportError as exc:
    check("helpers.realtime.payload has the combat part", False, f"{type(exc).__name__}: {exc}")
    finish()

GAME = {"state": "GAME_STATE_IN_GAME", "debug": {"shard_id": "pub_euw1b_13459838_230"}}
MAJOR, MINOR = "ANNUNCIATOR_STATE_MAJOR_ON", "ANNUNCIATOR_STATE_MINOR_ON"


def ship(faces=(0.9, 0.8, 1.0, 0.7), speed=214.4, mode="SCM", boost=0.314, ann=None, cm=((6, "DECOY"), (2, "NOISE")),
         crew="PILOT", quantum=None, health=100.0):
    """A frame of somebody in a ship."""
    vehicle = {"class_name": "AEGS_Gladius", "name": "Gladius", "health": 0.58,
               "shields": {"level": 0.8, "faces": list(faces)}, "power": {"powerplants": True, "shield_generators": True},
               "annunciators": dict(ann or {}),
               "master_mode": {"mode": {"SCM": "VEHICLE_MASTER_MODE_SCM", "NAV": "VEHICLE_MASTER_MODE_NAVIGATION"}.get(mode)},
               "flight": {"state": {}, "instruments": {"speed": speed, "boost": {"reserves": boost}}}}
    if quantum:
        vehicle["quantum_travel"] = {"state": quantum}
    return {"game": copy.deepcopy(GAME),
            "actor": {"vitals": {"health": {"current": health}},
                      "state": {"locomotion": "ACTOR_LOCOMOTION_STATE_SEATED", "crew_role": f"ACTOR_CREW_ROLE_{crew}",
                                "player_name": "Ana"}},
            "vehicle": {"state": vehicle},
            "weapons": {"countermeasures": [{"amount": amount, "type": f"COUNTERMEASURE_TYPE_{kind}"} for amount, kind in cm]}}


def person(locomotion="ON_FOOT", crew=None, health=100.0, air=True, **vitals):
    """A frame of somebody without a ship of their own."""
    state = {"player_name": "Ana"}
    if locomotion:
        state["locomotion"] = f"ACTOR_LOCOMOTION_STATE_{locomotion}"
    if crew:
        state["crew_role"] = f"ACTOR_CREW_ROLE_{crew}"
    return {"game": copy.deepcopy(GAME),
            "actor": {"vitals": {"health": {"current": health}, **vitals}, "state": state,
                      "environment": {"breathable_atmosphere": True} if air else {}}}


def seen(*frames, every=0.1):
    """The state after the frames, one each `every` seconds."""
    tracker, S = Tracker(), None
    for i, frame in enumerate(frames):
        S = tracker.update(frame, 1.0 + i * every)
    return S


# 1. The state -----------------------------------------------------------------------------------

def state_checks():
    S = seen(person("SEATED", "GUNNER"))
    check("sitting without a ship of one's own is seated, with what they do there", (S.seated, S.crew) == (True, "Gunner"), (S.seated, S.crew))
    check("... Crew, Pilot, or nothing said", [seen(person("SEATED", role)).crew for role in ("CREW", "PILOT", None)] == ["Crew", "Pilot", ""])
    S = seen(ship())
    check("in one's own ship nobody is seated: they fly", (S.seated, S.crew) == (False, "Pilot"), (S.seated, S.crew))
    check("nor on foot, nor outside", [seen(person(where)).seated for where in ("ON_FOOT", "EVA", None)] == [False] * 3)
    S = seen(person("SEATED", "GUNNER"), {"game": copy.deepcopy(GAME)})
    check("a frame without a player keeps the last ones, as the vitals do", (S.seated, S.crew) == (True, "Gunner"), (S.seated, S.crew))
    S = seen(person("SEATED", "GUNNER"), person())
    check("... and standing up ends it", (S.seated, S.crew) == (False, ""), (S.seated, S.crew))
    S = seen(person("SEATED", "ADMIRAL"))
    check("a role this version does not know says nothing", (S.seated, S.crew) == (True, ""), (S.seated, S.crew))


section("the state", state_checks)


def status_checks():
    said = {name: participant_status(seen(frame)) for name, frame in {
        "seated": person("SEATED", "GUNNER"), "dead in a seat": person("SEATED", "GUNNER", health=0.0), "on foot": person(),
        "outside": person("EVA"), "flying": ship()}.items()}
    check("the status of who sits without flying is SEATED; the others are as they were", STATUS_SEATED == "SEATED" and said == {
        "seated": "SEATED", "dead in a seat": "DOWN", "on foot": "ON FOOT", "outside": "ON FOOT", "flying": "FLYING"}, said)


section("the status", status_checks)


# 2. What goes out -----------------------------------------------------------------------------------

def sent_checks():
    fire = {"hit": "ANNUNCIATOR_STATE_MAJOR_FLASHING", "wpn": MAJOR, "thr": MINOR, "cool": MAJOR, "misl": MAJOR, "prox": MINOR,
            "shld": MINOR}
    S = seen(ship(), ship(faces=(0.9, 0.4, 1.0, 0.7), ann=fire))
    got = combat_payload(S)
    check("a ship under fire: its mode, speed, boost, countermeasures, alarms and the side being hit", got == {
        "mode": "SCM", "speed": 214, "boost": 0.31, "cm": [6, 2], "alarms": [["wpn", "major"], ["cool", "major"], ["thr", "minor"]],
        "hit": 1, "lock": False}, got)
    check("it is in what each app broadcasts", player_state_payload(S, "Ana")["combat"] == got)
    check("... which is still a message of the JSON kind, and a short one", len(json.dumps(got)) < 200, len(json.dumps(got)))
    S = seen(ship(), ship(faces=(0.9, 0.4, 1.0, 0.7), ann=fire), *[ship(faces=(0.9, 0.4, 1.0, 0.7), ann=fire)] * 12)
    check("a side hit more than a second ago is not being hit", combat_payload(S)["hit"] is None, combat_payload(S))
    every = {name: MAJOR for name in ("pwr", "wpn", "thr", "shld", "cool", "qdrv", "radr")}
    check("four alarms at most", len(combat_payload(seen(ship(ann=every)))["alarms"]) == 4)
    # The lights of a real fight (a session of 2026-12-18): RADR went red on a whole ship
    # that nobody had hit, went out by itself seven seconds later, and was red all through
    # the fight; THR went amber as the shield fell and never went out. With room for two,
    # the first would have hidden the second, the one that was damage.
    got = combat_payload(seen(ship(ann={"shld": MAJOR, "thr": MINOR, "radr": MAJOR})))["alarms"]
    check("the radar's light is on in every fight: it is not among the alarms, and hides nothing", got == [["shld", "major"], ["thr", "minor"]], got)
    # What it means (2026-12-25, the user): it goes red when somebody has you targeted. In
    # that fight it was amber for half a second before; amber alone is nobody yet.
    got = {level: combat_payload(seen(ship(ann={"radr": level}) if level else ship())).get("lock") for level in (
        MAJOR, "ANNUNCIATOR_STATE_MAJOR_FLASHING", MINOR, "ANNUNCIATOR_STATE_MINOR_FLASHING", "ANNUNCIATOR_STATE_NOMINAL",
        "ANNUNCIATOR_STATE_OFF", None)}
    check("it is told apart: red, steady or flashing, is somebody who has the ship targeted; nothing else is",
          got == {level: "MAJOR" in (level or "") for level in got}, got)
    got = [combat_payload(seen(ship(ann={"radr": MAJOR}), ship())), combat_payload(seen(ship(), ship(ann={"radr": MAJOR})))]
    check("... from the moment it is on and only while it is", [part["lock"] for part in got] == [False, True], got)
    check("a person has none", "lock" not in combat_payload(seen(person(crew="PILOT"))))

    def told(*frames):
        """The side said to be hit after each frame, a tenth of a second apart."""
        tracker = Tracker()
        return [combat_payload(tracker.update(frame, 1.0 + i / 10))["hit"] for i, frame in enumerate(frames)]

    def under_fire(*faces):
        return ship(faces=faces, ann={"hit": MAJOR})

    gone = told(*[under_fire(0.0, 1.0, 1.0, 1.0)] * 60)
    check("a side that is gone is not said to be hit: it is only a guess, and its level tells it", set(gone) == {None}, gone)
    left = told(*[under_fire(0.0, 1.0, max(0.0, 1.0 - n / 20), 1.0) for n in range(60)])
    check("with the front gone, the left is the one hit while it goes down, and the front never is", left[10] == 2 and set(left) == {2, None}, left)
    other = told(*[under_fire(1.0, 1.0, 1.0 - n / 20, 1.0) for n in range(5)], *[under_fire(0.9)] * 3)
    check("a side of the ship one has left is not told of the new one", 2 in other and other[-1] is None, other)
    S = seen(ship(mode="NAV", speed=1012.0, boost=1.0, cm=()))
    check("in NAV, without countermeasures", combat_payload(S) == {"mode": "NAV", "speed": 1012, "boost": 1.0, "cm": [0, 0], "alarms": [],
                                                                    "hit": None, "lock": False}, combat_payload(S))
    S = seen(ship(mode="NAV", speed=0.0, quantum="QUANTUM_TRAVEL_STATE_TRAVELING", ann={"thr": MAJOR}))
    check("in quantum the mode is QT, and its thrusters are no damage", (combat_payload(S)["mode"], combat_payload(S)["alarms"]) == ("QT", []),
          combat_payload(S))
    check("on foot: the air and what they do", combat_payload(seen(person(air=False))) == {"eva": False, "air": False, "crew": ""},
          combat_payload(seen(person(air=False))))
    check("outside", combat_payload(seen(person("EVA", air=False))) == {"eva": True, "air": False, "crew": ""})
    check("in somebody else's turret", combat_payload(seen(person("SEATED", "GUNNER"))) == {"eva": False, "air": True, "crew": "Gunner"})
    hurt = seen(person(health=62.0) | {"actor": {**person()["actor"], "vitals": {"health": {"current": 62.0, "max": 80.0}, "oxygen": {"current": .72, "max": 1.0}}}})
    check("the blood's oxygen, and the most health that somebody hurt can have", combat_payload(hurt) == {"eva": False, "air": True, "crew": "", "oxygen": 72, "ceiling": 80}, combat_payload(hurt))
    check("... not one that is whole", "ceiling" not in combat_payload(seen(person(oxygen={"current": 1.0, "max": 1.0}))) and combat_payload(seen(person(oxygen={"current": 1.0, "max": 1.0})))["oxygen"] == 100)
    nobody = {"menu": {"game": {"state": "GAME_STATE_FRONT_END"}}, "loading": {"game": {"state": "GAME_STATE_LOADING"}},
              "dead": person(health=0.0), "dead in the ship": ship(health=0.0)}
    check("at the menu, while loading and when down there is nothing to tell",
          {name: combat_payload(seen(frame)) for name, frame in nobody.items()} == dict.fromkeys(nobody),
          {name: combat_payload(seen(frame)) for name, frame in nobody.items()})


section("what goes out", sent_checks)


# 3. What is accepted -----------------------------------------------------------------------------------

def received(combat, cls="AEGS_Gladius", **more):
    return participant_from_envelope("Peer", {"type": "player_state", "cls": cls, "status": "FLYING", "combat": combat, **more})["combat"]


GOOD = {"mode": "SCM", "speed": 214, "boost": 0.31, "cm": [6, 2], "alarms": [["wpn", "major"], ["thr", "minor"]], "hit": 1, "lock": True}


def received_checks():
    S = seen(ship(), ship(faces=(0.9, 0.4, 1.0, 0.7), ann={"hit": MAJOR, "wpn": MAJOR, "radr": MAJOR}))
    arrived = participant_from_envelope("Ana", json.loads(json.dumps(player_state_payload(S, "Ana"))))
    check("what one app sends the others have", arrived["combat"] == {"mode": "SCM", "speed": 214, "boost": 0.31, "cm": (6, 2),
          "alarms": [("wpn", "major")], "hit": 1, "lock": True}, arrived["combat"])
    arrived = participant_from_envelope("Ana", json.loads(json.dumps(player_state_payload(seen(person("SEATED", "GUNNER", air=False)), "Ana"))))
    check("... also of a person", arrived["combat"] == {"eva": False, "air": False, "crew": "Gunner"} and arrived["ship"] == "", arrived["combat"])
    for odd in (None, [], "SCM", 5, True):
        check(f"no combat part, or something else ({odd!r}): nothing is known", received(odd) is None, received(odd))
    got = received({**GOOD, "alarms": [["radr", "major"], ["thr", "minor"]]})["alarms"]
    check("the radar's light is not listened to among the alarms either", got == [("thr", "minor")], got)
    before = {key: value for key, value in GOOD.items() if key != "lock"}
    check("a version older than this says nothing of it: nobody has them targeted, that one knows", received(before) == {**received(GOOD), "lock": False},
          received(before))
    old = participant_from_envelope("Old", {"type": "player_state", "cls": "AEGS_Gladius"})
    check("an older version sends none", old["combat"] is None)


section("what is accepted", received_checks)


def bounded_checks():
    def with_(**changes):
        return received({**GOOD, **changes})

    got = {repr(value): with_(speed=value)["speed"] for value in ("fast", None, float("nan"), float("inf"), 10 ** 400, True, -5, 99999, 37.9)}
    check("a speed that is no speed is 0, and none has more than four figures", got == {
        "'fast'": 0, "None": 0, "nan": 0, "inf": 0, repr(10 ** 400): 0, "True": 0, "-5": 0, "99999": 9999, "37.9": 37},
        {key[:12]: value for key, value in got.items()})
    check("the boost goes from empty to full", [with_(boost=value)["boost"] for value in (7, -1, "x", 0.5)] == [1.0, 0.0, 0.0, 0.5])
    got = [with_(cm=value)["cm"] for value in ([5], "x", [5000, -3], [1, 2, 3], {"a": 1}, None, [True, "9"])]
    check("the countermeasures are two numbers", got == [(5, 0), (0, 0), (999, 0), (1, 2), (0, 0), (0, 0), (0, 0)], got)
    check("a mode nobody knows is no mode", [with_(mode=value)["mode"] for value in ("WARP", 5, None, ["SCM"], "NAV", "QT")] == ["", "", "", "", "NAV", "QT"])
    got = with_(alarms=[["wpn", "minor"], ["warp", "major"], ["thr", "loud"], ["cool"], "radr", None, ["pwr", "major", "x"], ["wpn", "major"],
                        [["qdrv"], "major"]])["alarms"]
    check("only known systems and levels, each once, the red ones first", got == [("pwr", "major"), ("wpn", "minor")], got)
    got = with_(alarms=[["pwr", "major"], ["wpn", "major"], ["thr", "major"], ["shld", "major"], ["cool", "major"]] * 1000)["alarms"]
    check("... and four at most, however many come", len(got) == 4, len(got))
    began = time.monotonic()
    with_(alarms=[["warp", "major"]] * 2_000_000)
    check("... nor does a huge list hold the group up", time.monotonic() - began < 0.05, round(time.monotonic() - began, 3))
    check("a list that is none", [with_(alarms=value)["alarms"] for value in ("wpn", 7, None, {"wpn": "major"})] == [[]] * 4)
    got = [with_(hit=value)["hit"] for value in (7, -1, True, "rear", 1.0, None, 0, 3)]
    check("the side being hit is one of the four", got == [None, None, None, None, None, None, 0, 3], got)
    got = [with_(lock=value)["lock"] for value in (True, False, 1, "true", None, [True], {"radr": "major"})]
    check("somebody has them targeted only when it says so", got == [True] + [False] * 6, got)
    crew = received({"eva": "yes", "air": 0, "crew": " two\nlines \x00" + "x" * 90}, cls="")
    check("a person: one short line, and no alarm out of a value that is none", crew["eva"] is False and crew["air"] is True
          and crew["crew"].startswith("two lines") and len(crew["crew"]) <= 40 and "\n" not in crew["crew"], crew)
    got = [received({"oxygen": value, "ceiling": value}, cls="") for value in (72, 72.9, -4, 900, 10 ** 400)]
    check("the oxygen and the most health are percentages", [(one["oxygen"], one["ceiling"]) for one in got] == [(72, 72), (72, 72), (0, 0), (100, 100), (0, 0)], got)
    got = [received({"oxygen": value, "ceiling": value}, cls="") for value in ("x", None, True, [5], float("nan"))]
    check("... and what is no number is not known, which is not an empty one", all("oxygen" not in one and "ceiling" not in one for one in got), got)
    check("a class name with no ship in it is a person's row, and has a person's part", participant_from_envelope(
        "Peer", {"type": "player_state", "cls": "Unknown", "combat": GOOD})["combat"] == {"eva": False, "air": True, "crew": ""})
    check("what a ship says is not asked of a person, nor the other way round",
          received(GOOD, cls="") == {"eva": False, "air": True, "crew": ""} and received({"eva": True}) == {
              "mode": "", "speed": 0, "boost": 0.0, "cm": (0, 0), "alarms": [], "hit": None, "lock": False}, (received(GOOD, cls=""), received({"eva": True})))


section("whatever comes", bounded_checks)
finish()
