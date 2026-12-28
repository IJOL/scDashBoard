r"""The suit's helmet, and the ship's and the pilot's state in %, on the overlay (2026-12-28, user:
"las mejoras aprovechables mételas en el overlay también, sobre todo el % de armor y lo del casco").

Run from the project root:  .venv\Scripts\python.exe -B tests\test_overlay_helmet.py

The drawing is the app's own, with every stroke written down (tests/drawn.py). No window.
"""

import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from drawn import Drawn  # noqa: E402

from helpers.overlay.panel import AMBER, CW, DIM, GREEN, RED, Changes, compact_panel, own_chips, panel  # noqa: E402
from helpers.overlay.state import Tracker  # noqa: E402

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:600])
    if not cond:
        failures.append(name)


def section(name, body):
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


def walking(helmet=None, air=False, health=78.0):
    S = Tracker().update({"game": {"state": "GAME_STATE_IN_GAME"}, "actor": {
        "vitals": {"health": {"current": health, "max": 100.0}, "oxygen": {"current": 1.0}, "hunger": {"current": 64.0}, "thirst": {"current": 50.0}, "heart_rate": 128.0},
        "environment": {"breathable_atmosphere": air, "external_temperature": -12.0},
        "state": {"locomotion": "ACTOR_LOCOMOTION_STATE_ON_FOOT", "player_name": "Demo_Pilot"}}}, 1.0)
    S.helmet = helmet
    return S


def flying(hull=0.86):
    return Tracker().update({"game": {"state": "GAME_STATE_IN_GAME"}, "vehicle": {"state": {
        "name": "Cutlass Black", "class_name": "DRAK_Cutlass_Black", "health": hull, "shields": {"level": 1.0, "faces": [1.0, 1.0, 1.0, 1.0]},
        "power": {"powerplants": True, "shield_generators": True}, "master_mode": {"mode": "VEHICLE_MASTER_MODE_SCM", "spooled": True}}},
        "actor": {"vitals": {"health": {"current": 100.0, "max": 100.0}}, "state": {"locomotion": "ACTOR_LOCOMOTION_STATE_SEATED"}}}, 1.0)


ON, BELT, OFF = {"on": True, "where": ""}, {"on": False, "where": "belt"}, {"on": False, "where": ""}


def the_chips():
    for name, S, wanted in (
            ("not known, no air: as before", walking(None), [("NO AIR", AMBER)]), ("not known, with air: nothing", walking(None, air=True), []),
            ("on, no air", walking(ON), [("NO AIR", AMBER), ("HELMET ON", GREEN)]), ("on, with air", walking(ON, air=True), [("HELMET ON", GREEN)]),
            ("off, no air: it is what matters", walking(OFF), [("NO HELMET", RED), ("NO AIR", AMBER)]), ("on the belt, no air", walking(BELT), [("NO HELMET", RED), ("NO AIR", AMBER)]),
            ("off, with air: said, and quietly", walking(OFF, air=True), [("HELMET OFF", DIM)])):
        check(name, own_chips(S) == wanted, own_chips(S))
    S = flying()
    S.helmet = OFF
    check("in a ship, none of it", own_chips(S) == [], own_chips(S))
    for name, draw in (("full", panel), ("compact", compact_panel)):
        check(f"{name}: no helmet where there is no air is on the panel, in red", any(r[4] and tuple(r[4][:3]) == RED for r in Drawn(draw, walking(OFF)).rects) and "NO HELMET" in [t[3] for t in Drawn(draw, walking(OFF)).texts])
        inside = [t for t in Drawn(draw, walking(ON, health=100.0)).texts if t[3] == "HELMET ON"]
        check(f"{name}: on, whole and inside", (name == "compact" and not inside) or inside and inside[0][1] < (CW if name == "compact" else 388), inside)


def the_percent():
    for name, S, words in (("a ship", flying(), "86"), ("a ship with no scratch", flying(1.0), "100"), ("the pilot", walking(health=78.0), "78"), ("the pilot, whole", walking(health=100.0), "100")):
        texts = Drawn(panel, S).texts
        number = next((t for t in texts if t[3] == words and t[5] >= 19), None)
        sign = next((t for t in texts if t[3] == "%" and number and abs(t[0] - number[1]) < 3), None)
        check(f"{name}: {words} % in the ring, large", number is not None and sign is not None, [t for t in texts if t[3] in (words, "%")])
        if number and sign:
            check(f"{name}: ... in its middle, and inside the ring", abs((number[0] + sign[1]) / 2 - 41) < 1 and number[0] >= 41 - 24 and sign[1] <= 41 + 24, (number[:2], sign[:2]))
        texts = Drawn(compact_panel, S).texts
        number = next((t for t in texts if t[3] == words + "%"), None)
        check(f"{name}: compact, with its sign, and it does not touch the name", number is not None and number[1] <= 45, number)


def when_it_is_drawn():
    changes, S = Changes(), walking(ON)
    changes.visible(S)
    check("the same: not drawn again", not changes.visible(copy.copy(S)))
    off = copy.copy(S)
    off.helmet = BELT
    check("taken off: drawn at once", changes.visible(off))


for title, body in (("the chips", the_chips), ("the percent", the_percent), ("when it is drawn", when_it_is_drawn)):
    section(title, body)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
