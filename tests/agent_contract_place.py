r"""Edge cases of the place of a contract that the arbiter (test_contract_place.py) leaves out:
the title serving the objectives that name none, a body alone traveling without its km, the
ring's colour and place on a row, a distance that cannot be known, and the marks of two pilots
at once. The canvas is the real one with every stroke written down (tests/drawn.py); the
pilots are invented and nothing is shown on the screen.

Run from the project root:  .venv\Scripts\python.exe tests\agent_contract_place.py
"""

import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]".replace("\n", " ") if detail != "" else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:900])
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


from drawn import Drawn  # noqa: E402
from helpers.overlay.panel import AMBER, ROW_TITLE, W, Changes, own_block_height, panel  # noqa: E402
from helpers.overlay.state import Tracker  # noqa: E402
from small_atlas import the_atlas  # noqa: E402

from helpers.atlas.spots import Finder, Spot  # noqa: E402

FINDER = Finder(the_atlas())
PADRE = Spot("Nyx1", "Padre's Storage", (-600.0, 0.0, -800.0))
NOW = 1_800_000_000.0
ON_NYX = [{"id": "NyxSolarSystem", "display_name": "Nyx System"}, {"id": "NyxStar", "display_name": "Nyx"},
          {"id": "Nyx1", "display_name": "Nyx I"}]
SHIP = {"class_name": "DRAK_Cutlass", "name": "Drake Cutlass", "health": 0.86, "shields": {"level": 0.9, "faces": [0.9] * 4},
        "power": {"powerplants": True, "shield_generators": True}, "master_mode": {"mode": "VEHICLE_MASTER_MODE_SCM"},
        "flight": {"state": {}, "instruments": {"speed": 212.0}}}


def frame(objective="Go to Padre's Storage", title="Put a Stop to Tango Oram", at=ON_NYX, vehicle=SHIP):
    state = {"player_name": "Demo_Pilot", "locomotion": "ACTOR_LOCOMOTION_STATE_SEATED", "location": {"hierarchy": at}}
    if title:
        state["tracked_contract"] = {"revision": 1, "details": {"title": title, "current_objective": {"text": objective}, "objectives_total": 2}}
    return copy.deepcopy({"game": {"state": "GAME_STATE_IN_GAME", "debug": {"shard_id": "pub_euw1b_13486822_230"}},
                          "actor": {"vitals": {"health": {"current": 100.0, "max": 100.0}}, "state": state},
                          "vehicle": {"state": vehicle}})


def seen(*frames, places=lambda: FINDER, pilots=()):
    tracker = Tracker(places=places)
    tracker.set_participants(list(pilots))
    for n, one in enumerate(frames):
        S = tracker.update(one, 40.0 + n / 10)
    S.wall, S.view = NOW, "pve"
    return S


def pilot(goal, handle="Vexa_Nova"):
    row = {"handle": handle, "shard": "pub_euw1b_13486822_230", "ship": "TITAN", "faces": [1.0] * 4, "hull": 1.0,
           "health": 100.0, "status": "LANDED", "mission": ("Put a Stop to Tango Oram", "Neutralize Tango Oram"),
           "location": "Nyx › Nyx I", "crime_stat": 0, "armistice": False, "game_mode": "SC_Default",
           "combat": None, "follow": "", "did": ()}
    if goal is not None:
        row["goal"] = goal
    return row


# 1. What the tracker finds, beyond the arbiter -------------------------------------------------

def tracker_checks():
    S = seen(frame("Fetch something", title="Go to Padre's Storage"))
    check("the title serves the objectives that name none", S.goal == PADRE, S.goal)
    S = seen(frame(at=[{"id": "Nyx1", "display_name": "Nyx I"}]), frame())
    check("the finder rides on the state even without a contract", S.places is FINDER and seen(frame(title="")).places is FINDER, S.places)
    no_location = copy.deepcopy(frame())
    no_location["actor"]["state"].pop("location")
    S = seen(no_location)
    check("a pilot without a location is nowhere of the atlas", S.here is None, S.here)


# 2. The group, beyond the arbiter ---------------------------------------------------------------

def group_checks():
    import json
    from helpers.realtime.payload import participant_from_envelope, player_state_payload
    sent = json.loads(json.dumps(player_state_payload(seen(frame("Go to a debris field above Euterpe")), "Ana")))
    check("a body alone travels without its km", sent["goal"] == {"body": "Stanton4c", "name": "Euterpe"}, sent.get("goal"))
    check("... and comes back as a body alone", participant_from_envelope("Ana", sent)["goal"] == Spot("Stanton4c", "Euterpe", None))


# 3. My line, beyond the arbiter ------------------------------------------------------------------

def line_checks():
    there = [*ON_NYX]
    S = seen(frame("Deliver it to Lorville", at=there))
    S.here = Spot("Nyx1", "Nyx I", (-600.0, 0.0, -800.0))
    drawn = Drawn(panel, S)
    y = own_block_height(S) + 18 + 13.5
    line = sorted(t for t in drawn.texts if t[2] == y)
    mark = [t for t in line if "/2" not in t[3] and ":" not in t[3][-6:]][-1]
    check("from another planet there is no way to go", mark[3] == "Hurston", mark[3])
    near = [c for c in drawn.circles if mark[0] - 20 <= c[0] <= mark[0] - 4 and y - 8 <= c[1] <= y]
    check("... and the ring is 9 px left of the words and 4 above the baseline",
          len(near) == 2 and all(abs(c[0] - (mark[0] - 9)) < 0.01 and abs(c[1] - (y - 4)) < 0.01 for c in near), near)
    check("... and the ring is amber", all(tuple((c[3] or c[4])[:3]) == AMBER for c in near), near)
    S = seen(frame("Neutralize Tango Oram"), places=lambda: FINDER)
    plain = seen(frame("Neutralize Tango Oram"), places=None)
    check("with an atlas and no place named the line is the one of always", Drawn(panel, S).strokes == Drawn(panel, plain).strokes)


# 4. The rows, beyond the arbiter ------------------------------------------------------------------

def row_checks():
    S = seen(frame(title=""), pilots=[pilot(PADRE, "Vexa_Nova"), pilot(Spot("Stanton1", "Lorville", (600.0, -800.0, 0.0)), "IronKestrel")])
    drawn = Drawn(panel, S)
    words = drawn.words
    check("each pilot says its own place", "Padre's Storage, Nyx I" in words and "Lorville, Hurston" in words, words)
    place = next(t for t in drawn.texts if t[3] == "Lorville, Hurston")
    y = place[2]
    near = [c for c in drawn.circles if place[0] - 20 <= c[0] <= place[0] - 4 and y - 8 <= c[1] <= y]
    check("the ring on a row is the colour of the title", len(near) == 2 and all(tuple((c[3] or c[4])[:3]) == tuple(ROW_TITLE[:3]) for c in near), near)


# 5. The redraws, beyond the arbiter ---------------------------------------------------------------

def redraw_checks():
    def draws(before, after, compact=False):
        changes = Changes(compact)
        changes.visible(before)
        after.t = before.t + 1
        return changes.visible(after)

    nowhere = frame("Neutralize Tango Oram")
    check("two states that say nothing new do not draw", not draws(seen(nowhere), seen(nowhere)))
    check("an atlas that goes away takes the mark away", draws(seen(frame()), seen(frame(), places=lambda: None)))
    lorville = seen(frame("Deliver it to Lorville", at=[{"id": "Stanton1", "display_name": "Hurston"}, {"id": "Stanton1_Lorville", "display_name": "Lorville"}]))
    farther = seen(frame("Deliver it to Lorville", at=[{"id": "Stanton1", "display_name": "Hurston"}, {"id": "Stanton1_Lorville", "display_name": "Lorville"}]))
    farther.here = Spot("Stanton1", "Hurston", (0.0, 0.0, 999.0))
    check("a distance that grows is drawn", draws(lorville, farther))


for title, body in (("the tracker", tracker_checks), ("the group", group_checks), ("my line", line_checks),
                    ("the rows", row_checks), ("the redraws", redraw_checks)):
    section(title, body)
finish()