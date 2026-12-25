r"""Edge cases of the combat part (item 298) that the reviewer's test_combat.py
leaves out — protocol "Before coding a task item", step 3:

- the state: seated needs the player alive, S.loco keeps its 1 and 2 (the
  panel reads them), and a new game state forgets the seat and the role with
  the vitals;
- what goes out: a side hit within the last second is the one being hit;
- what is accepted: countermeasures that are floats, a mode in the wrong case,
  and an alarm list whose first entry is unknown.

Nothing here shows a window or opens the registry. Run from the project root:

    .venv\Scripts\python.exe -B tests\agent_combat.py
"""

import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


def section(name, body):
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


from helpers.overlay.state import Tracker  # noqa: E402
from helpers.realtime.payload import combat_payload, participant_from_envelope  # noqa: E402

GAME = {"state": "GAME_STATE_IN_GAME", "debug": {"shard_id": "pub_euw1b_13459838_230"}}
MENU = {"state": "GAME_STATE_FRONT_END", "debug": {"shard_id": "local_shard"}}
MAJOR = "ANNUNCIATOR_STATE_MAJOR_ON"


def person(locomotion="ON_FOOT", crew=None, health=100.0):
    state = {"player_name": "Ana"}
    if locomotion:
        state["locomotion"] = f"ACTOR_LOCOMOTION_STATE_{locomotion}"
    if crew:
        state["crew_role"] = f"ACTOR_CREW_ROLE_{crew}"
    return {"game": copy.deepcopy(GAME),
            "actor": {"vitals": {"health": {"current": health}}, "state": state}}


def ship(ann=None, speed=214.4, mode="SCM", faces=(0.9, 0.8, 1.0, 0.7)):
    return {"game": copy.deepcopy(GAME),
            "actor": {"vitals": {"health": {"current": 100.0}},
                      "state": {"locomotion": "ACTOR_LOCOMOTION_STATE_SEATED",
                                "crew_role": "ACTOR_CREW_ROLE_PILOT", "player_name": "Ana"}},
            "vehicle": {"state": {"class_name": "AEGS_Gladius", "name": "Gladius",
                                  "shields": {"level": 0.8, "faces": list(faces)},
                                  "master_mode": {"mode": {"SCM": "VEHICLE_MASTER_MODE_SCM",
                                                           "NAV": "VEHICLE_MASTER_MODE_NAVIGATION"}.get(mode)},
                                  "flight": {"instruments": {"speed": speed, "boost": {"reserves": 0.3}}},
                                  "annunciators": dict(ann or {})}},
            "weapons": {"countermeasures": []}}


def seen(*frames, every=0.1):
    tracker, S = Tracker(), None
    for i, frame in enumerate(frames):
        S = tracker.update(frame, 1.0 + i * every)
    return S


# 1. The state -------------------------------------------------------------------
def state_gaps():
    S = seen(person("SEATED", "GUNNER", health=0.0))
    check("298: a dead player is not seated, whatever the seat and the role",
          (S.seated, S.crew) == (False, "Gunner"), (S.seated, S.crew))
    loco = (seen(person("ON_FOOT")).loco, seen(person("EVA")).loco,
            seen(person("SEATED")).loco, seen(person(None)).loco)
    check("298: S.loco keeps its values 1 and 2, and 0 for a seat or no word",
          loco == (1, 2, 0, 0), loco)
    S = seen(person("SEATED", "GUNNER"), {"game": copy.deepcopy(MENU)})
    check("298: a new game state forgets the seat and the role, with the vitals",
          (S.seated, S.crew) == (False, ""), (S.seated, S.crew))


# 2. What goes out ----------------------------------------------------------------
def sent_gaps():
    fire = {"hit": "ANNUNCIATOR_STATE_MAJOR_FLASHING", "wpn": MAJOR}
    low = (0.9, 0.4, 1.0, 0.7)  # face 1 drops between the first and the second frame
    # hit at t=1.1; the frames that follow keep it, so the age is t - 1.1
    S = seen(ship(ann=fire), ship(ann=fire, faces=low), *[ship(ann=fire, faces=low)] * 10)
    got = combat_payload(S)  # last frame t=2.1: the hit is exactly one second old
    check("298: a side hit exactly one second ago is still the one being hit",
          got is not None and got["hit"] == 1, got)
    S = seen(ship(ann=fire), ship(ann=fire, faces=low), *[ship(ann=fire, faces=low)] * 12)
    check("298: ... and a second and a half ago it is not",
          combat_payload(S)["hit"] is None, combat_payload(S))


# 3. What is accepted -------------------------------------------------------------
def received(combat, cls="AEGS_Gladius"):
    return participant_from_envelope("Peer", {"type": "player_state", "cls": cls,
                                              "status": "FLYING", "combat": combat})["combat"]


GOOD = {"mode": "SCM", "speed": 214, "boost": 0.31, "cm": [6, 2],
        "alarms": [["wpn", "major"]], "hit": 1}


def received_gaps():
    check("298: countermeasures that are floats become two whole numbers",
          received({**GOOD, "cm": [5.7, 2.3]})["cm"] == (5, 2), received({**GOOD, "cm": [5.7, 2.3]})["cm"])
    check("298: a mode in the wrong case is no mode",
          received({**GOOD, "mode": "scm"})["mode"] == "", received({**GOOD, "mode": "scm"})["mode"])
    check("298: an alarm list whose first entry is unknown keeps the known one",
          received({**GOOD, "alarms": [["warp", "major"], ["wpn", "minor"]]})["alarms"] == [("wpn", "minor")],
          received({**GOOD, "alarms": [["warp", "major"], ["wpn", "minor"]]})["alarms"])
    check("298: a crew role of exactly the limit keeps every character",
          len(received({"eva": False, "air": True, "crew": "c" * 40}, cls="")["crew"]) == 40)


section("the state", state_gaps)
section("what goes out", sent_gaps)
section("what is accepted", received_gaps)

print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")