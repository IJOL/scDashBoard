r"""Tests for what the map shows (helpers.overlay.map_view): which planet, what is marked on it,
how near it is seen from and what its list says; and for what the tracker and the group know of
where each one is.

Run from the project root:  .venv\Scripts\python.exe tests\test_map_view.py
"""

import copy
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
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


from helpers.atlas.spots import Finder, Spot, far  # noqa: E402
from helpers.overlay.state import Tracker  # noqa: E402
from small_atlas import R, the_atlas  # noqa: E402

FINDER = Finder(the_atlas())
PADRE = Spot("Nyx1", "Padre's Storage", (-600.0, 0.0, -800.0))
HUB = Spot("Nyx1", "Covalex Hub", (0.0, R, 0.0))
LORVILLE = Spot("Stanton1", "Lorville", (600.0, -800.0, 0.0))
SOMEWHERE = Spot("Nyx1", "Nyx I", None)
STANTON = [{"id": "StantonSolarSystem", "display_name": "Stanton System"}, {"id": "StantonStar", "display_name": "Stanton"}]
HURSTON = [*STANTON, {"id": "Stanton1", "display_name": "Hurston"}]
AT_LORVILLE = [*HURSTON, {"id": "Stanton1_Lorville", "display_name": "Lorville"}]
NYX = [{"id": "NyxSolarSystem", "display_name": "Nyx System"}, {"id": "NyxStar", "display_name": "Nyx"}, {"id": "Nyx1", "display_name": "Nyx I"}]


def frame(objective=None, at=NYX, to=None, left=None, vehicle=True):
    """A frame of the game: a contract with that objective, the place, and a jump `to` (id, name) with `left` metres."""
    state = {"player_name": "Demo_Pilot", "locomotion": "ACTOR_LOCOMOTION_STATE_SEATED", "location": {"hierarchy": at}}
    if objective:
        state["tracked_contract"] = {"revision": 1, "details": {"title": "A contract", "current_objective": {"text": objective}}}
    out = {"game": {"state": "GAME_STATE_IN_GAME", "debug": {"shard_id": "pub_euw1b_13486822_230"}}, "actor": {"vitals": {"health": {"current": 100.0}}, "state": state}}
    if vehicle:
        travel = {"state": "QUANTUM_TRAVEL_STATE_IDLE"}
        if to:
            travel = {"state": "QUANTUM_TRAVEL_STATE_TRAVELING", "destination": {"id": to[0], "display_name": to[1]}, "remaining_distance_m": left, "eta_seconds": 9.0}
        out["vehicle"] = {"state": {"class_name": "DRAK_Cutlass", "name": "Drake Cutlass", "health": 1.0, "quantum_travel": travel}}
    return copy.deepcopy(out)


def pilot(handle, spot=None, location="Nyx \u203a Nyx I", status="LANDED"):
    return {"handle": handle, "shard": "", "ship": "TITAN", "faces": [1.0] * 4, "hull": 1.0, "health": 100.0, "status": status, "mission": None,
            "location": location, "crime_stat": 0, "armistice": False, "game_mode": "SC_Default", "combat": None, "follow": "", "did": (), "goal": None, "spot": spot}


def seen(*frames, pilots=(), places=lambda: FINDER):
    tracker = Tracker(places=places)
    tracker.set_participants(list(pilots))
    for n, one in enumerate(frames):
        S = tracker.update(one, 40.0 + n / 10)
    S.wall, S.view = 1_800_000_000.0, "pve"
    return S


# 1. Where I am, and where I have come to ---------------------------------------------------------------

def tracker_checks():
    to = ("Stanton1_Lorville", "Lorville")
    going, ending = frame(at=STANTON, to=to, left=1e10), frame(at=STANTON, to=to, left=1e5)
    S = seen(going, ending, frame(at=HURSTON))
    check("after a jump to a place one is near it, when the game says only the planet", S.here == Spot("Stanton1", "near Lorville", LORVILLE.km), S.here)
    check("... and it is where the last jump went", S.arrived == LORVILLE, S.arrived)
    check("... also while the game says only the system", seen(going, ending, frame(at=STANTON)).here == Spot("Stanton1", "near Lorville", LORVILLE.km))
    check("a place that the game names goes before", seen(going, ending, frame(at=AT_LORVILLE)).here == LORVILLE)
    check("... and after it one is no longer near the other", seen(going, ending, frame(at=AT_LORVILLE), frame(at=HURSTON)).here == Spot("Stanton1", "Hurston", None),
          seen(going, ending, frame(at=AT_LORVILLE), frame(at=HURSTON)).here)
    check("another planet, no more near", seen(going, ending, frame(at=NYX)).here == SOMEWHERE)
    check("another jump, no more near", seen(going, ending, frame(at=HURSTON), frame(at=STANTON, to=("RR_JP_x", "Gate"), left=5e9)).here is None)
    broken = seen(going, frame(at=STANTON, to=to, left=5e9), frame(at=HURSTON))
    check("a jump that was broken off leaves one near nothing", broken.here == Spot("Stanton1", "Hurston", None) and broken.arrived is None, (broken.here, broken.arrived))
    moon = seen(frame(at=STANTON, to=("Stanton2b", "Daymar"), left=1e10), frame(at=STANTON, to=("Stanton2b", "Daymar"), left=1e5), frame(at=STANTON))
    check("after a jump to a moon one is near no place of it, and it is where the jump went", moon.arrived == Spot("Stanton2b", "Daymar", None) and moon.here is None, (moon.arrived, moon.here))
    check("without an atlas neither", (lambda S: (S.here, S.arrived))(seen(going, ending, frame(at=HURSTON), places=None)) == (None, None))


def group_checks():
    from helpers.realtime.payload import participant_from_envelope, player_state_payload
    sent = json.loads(json.dumps(player_state_payload(seen(frame(at=AT_LORVILLE)), "Ana")))
    check("where I am goes to the group, as the telemetry says it", sent.get("spot") == {"body": "Stanton1", "name": "Lorville", "km": [600.0, -800.0, 0.0]}, sent.get("spot"))
    check("... only the planet when that is all", player_state_payload(seen(frame()), "Ana").get("spot") == {"body": "Nyx1", "name": "Nyx I"})
    check("... and nothing in space", "spot" not in player_state_payload(seen(frame(at=STANTON)), "Ana"))
    check("the others read it back", participant_from_envelope("Ana", sent)["spot"] == LORVILLE and participant_from_envelope("Ana", {})["spot"] is None and
          participant_from_envelope("Ana", {"spot": [1, 2]})["spot"] is None)


# 2. Which planet --------------------------------------------------------------------------------------------

def planet_checks():
    from helpers.overlay.map_view import planet_of
    check("my contract's planet before mine", planet_of(seen(frame("Go to Padre's Storage", at=AT_LORVILLE)), "Stanton2b") == "Nyx1")
    check("without one, the planet where I am", planet_of(seen(frame(at=AT_LORVILLE)), "Stanton2b") == "Stanton1")
    going = frame(at=STANTON, to=("Stanton2b", "Daymar"), left=1e10)
    check("in space, where the jump goes", planet_of(seen(going), "") == "Stanton2b")
    check("... or where the last one went", planet_of(seen(going, frame(at=STANTON, to=("Stanton2b", "Daymar"), left=1e5), frame(at=STANTON)), "") == "Stanton2b")
    check("else the last one that was shown", planet_of(seen(frame(at=STANTON)), "Stanton2b") == "Stanton2b" and planet_of(seen(frame(at=[])), "Stanton2b") == "Stanton2b")
    check("... if it is of the system where I am: the one that it opened on at the menu is of no use in another", planet_of(seen(frame(at=STANTON)), "Nyx1") == "Stanton1", planet_of(seen(frame(at=STANTON)), "Nyx1"))
    check("... if this atlas has it; else the first of the system where I am", planet_of(seen(frame(at=STANTON)), "Pyro99") == planet_of(seen(frame(at=STANTON)), "") == "Stanton1")
    check("... which I keep on the way, and at the menu any will do", planet_of(seen(frame(at=STANTON), frame(at=[])), "") == "Stanton1" and planet_of(seen({"game": {"state": "GAME_STATE_FRONTEND"}}), "") == "Nyx1",
          (planet_of(seen(frame(at=STANTON), frame(at=[])), ""), planet_of(seen({"game": {"state": "GAME_STATE_FRONTEND"}}), "")))
    check("without an atlas none", planet_of(seen(frame(), places=None), "Nyx1") == "")


# 3. What is marked ---------------------------------------------------------------------------------------------

def mark_checks():
    from helpers.overlay.map_view import Mark, elsewhere_of, marks_of, nearest, rows_of
    group = [pilot("Vexa_Nova", HUB), pilot("IronKestrel", SOMEWHERE, status="FLYING"), pilot("Tamsin_Rook", None, "Nyx", "QUANTUM"), pilot("OldManOrca", LORVILLE, "Hurston \u203a Lorville"),
             pilot("Juno_Drift", None, "", "MENU"), pilot("Old_Moray", None, ""), pilot("Ghost", Spot("Pyro99", "Nowhere", None), "Pyro \u203a Nowhere")]
    S = seen(frame("Go to Padre's Storage"), pilots=group)
    S.here = Spot("Nyx1", "Covalex Hub G7DD04", (0.0, -800.0, 600.0))
    marks = marks_of(S, "Nyx1")
    check("my contract, the pilots who are there, and me", marks == (
        Mark("contract", "Padre's Storage", "your contract", PADRE), Mark("pilot", "Vexa_Nova", "Covalex Hub", HUB, "LANDED"),
        Mark("pilot", "IronKestrel", "somewhere on Nyx I", SOMEWHERE, "FLYING"), Mark("me", "Covalex Hub G7DD04", "you", S.here)), marks)
    check("on another planet, who is there", [m.name for m in marks_of(S, "Stanton1")] == ["OldManOrca"], marks_of(S, "Stanton1"))
    check("one who is only on the planet is somewhere on it, and so am I", marks_of(seen(frame()), "Nyx1") == (Mark("me", "somewhere on Nyx I", "you", SOMEWHERE),), marks_of(seen(frame()), "Nyx1"))
    only = seen(frame("Go to a debris field above Euterpe"))
    check("a contract of which only the moon is known too", marks_of(only, "Stanton4c") == (Mark("contract", "somewhere on Euterpe", "your contract", Spot("Stanton4c", "Euterpe", None)),), marks_of(only, "Stanton4c"))
    check("the others are elsewhere, with where they are when they say it", elsewhere_of(S, "Nyx1") == ("Tamsin_Rook (Nyx)", "OldManOrca (Lorville)", "Old_Moray", "Ghost (Nowhere)"), elsewhere_of(S, "Nyx1"))
    check("... and who is at the main menu is nowhere", not [one for one in elsewhere_of(S, "Nyx1") if "Juno" in one])
    older = pilot("Older")
    del older["spot"], older["goal"]
    check("a row that something older made does no harm", marks_of(seen(frame(), pilots=[older]), "Nyx1")[-1].kind == "me" and elsewhere_of(seen(frame(), pilots=[older]), "Nyx1") == ("Older (Nyx I)",))

    near = Spot("Nyx1", "The Yard", (0.0, 0.0, R))
    S.participants = [pilot("Far", PADRE), pilot("Unknown", SOMEWHERE), pilot("Near", Spot("Nyx1", "x", (0.0, -810.0, 590.0))), pilot("Middle", near)]
    rows = rows_of(S, marks_of(S, "Nyx1"))
    check("the list: my contract, the pilots by how far they are, and me", [row.mark.name for row in rows] == ["Padre's Storage", "Near", "Middle", "Far", "Unknown", "Covalex Hub G7DD04"], [row.mark.name for row in rows])
    check("... with how far, over the ground, of what is known", [row.km if row.km is None else far(row.km) for row in rows] == ["2,071 km", "14 km", "927 km", "2,071 km", None, None], [row.km for row in rows])
    S.here = SOMEWHERE
    check("without knowing where I am there is no distance", {row.km for row in rows_of(S, marks_of(S, "Nyx1"))} == {None})
    S.here = Spot("Nyx1", "Covalex Hub G7DD04", (0.0, -800.0, 600.0))
    check("the three nearest, whatever they are, and not me", [row.mark.name for row in nearest(rows_of(S, marks_of(S, "Nyx1")), 3)] == ["Near", "Middle", "Padre's Storage"],
          [row.mark.name for row in nearest(rows, 3)])
    check("... in their order when nothing is known", [row.mark.name for row in nearest(rows_of(seen(frame("Go to Padre's Storage"), pilots=group[:2]), marks_of(seen(frame("Go to Padre's Storage"), pilots=group[:2]), "Nyx1")), 3)]
          == ["Padre's Storage", "Vexa_Nova", "IronKestrel"])


# 4. From how near ------------------------------------------------------------------------------------------------

def at(longitude, latitude):
    import math
    a, b = math.radians(longitude), math.radians(latitude)
    return R * math.cos(b) * math.cos(a), R * math.cos(b) * math.sin(a), R * math.sin(b)


def frame_checks():
    from helpers.overlay.map_view import WHOLE, Frame, Mark, angles, frame_of, place_in
    def close(a, b):
        return all(abs(x - y) < 1e-6 for x, y in zip(a, b))
    check("a spot has a longitude to the east and a latitude to the north", close(angles((R, 0, 0)), (0, 0)) and close(angles((0, R, 0)), (90, 0)) and close(angles((0, -R, 0)), (270, 0)) and
          close(angles(at(200, -35)), (200, -35)) and close(angles((0, 0, 40)), (0, 90)), angles(at(200, -35)))
    check("the whole planet has longitude 0 at its left and north above", WHOLE == Frame(180.0, 0.0, 1.0) and close(place_in(WHOLE, at(90, 45)), (0.25, 0.25)) and close(place_in(WHOLE, at(270, -45)), (0.75, 0.75)))
    check("nearer, what is outside is nowhere", place_in(Frame(180.0, 0.0, 2.0), at(80, 0)) is None and close(place_in(Frame(180.0, 0.0, 2.0), at(100, 10)), (0.5 - 80 / 180, 0.5 - 10 / 90)) and
          place_in(Frame(180.0, 0.0, 2.0), at(180, 46)) is None)
    check("the back of the map is round the corner", close(place_in(Frame(0.0, 0.0, 4.0), at(350, 0)), (0.5 - 10 / 90, 0.5)) and close(place_in(Frame(350.0, 0.0, 4.0), at(10, 0)), (0.5 + 20 / 90, 0.5)))

    def marks(*spots):
        return tuple(Mark("pilot", f"P{n}", "", Spot("Nyx1", "x", spot)) for n, spot in enumerate(spots))
    check("nothing to frame: the whole of it", frame_of(()) == WHOLE and frame_of(marks(None)) == WHOLE)
    one = frame_of(marks(at(40, 20), None))
    check("one alone: in the middle, three times nearer", close(one, (40, 20, 3)), one)
    check("two at the same place are as one", frame_of(marks(at(40, 20), at(40.05, 20.01))).zoom == 3, frame_of(marks(at(40, 20), at(40.05, 20.01))))
    check("... and so are two on the very same spot, as my contract's and a meeting there", frame_of(marks(at(40, 20), at(40, 20))) == frame_of(marks(at(40, 20), at(40, 20), at(40, 20))) == one,
          frame_of(marks(at(40, 20), at(40, 20))))
    check("two on one meridian are framed as two on one parallel", abs(frame_of(marks(at(40, 10), at(40, 30))).zoom - 7.2) < 1e-6, frame_of(marks(at(40, 10), at(40, 30))))
    top = frame_of(marks(at(40, 88)))
    check("... but the frame never leaves the map", abs(top.latitude) + 90 / top.zoom <= 90 + 1e-9 and place_in(top, at(40, 88)) is not None, top)
    across = frame_of(marks(at(350, 0), at(15, 5)))
    check("two on both sides of the edge are framed over it", across.zoom > 4 and (abs(across.longitude - 2.5) < 1 or abs(across.longitude - 362.5) < 1), across)
    check("two that are close are not seen from nearer than eight times", frame_of(marks(at(40, 20), at(42, 21))).zoom == 8)

    rng = random.Random(7)
    wrong = []
    for _ in range(400):
        spread = rng.choice((5, 20, 60, 170))
        middle = rng.uniform(0, 360), rng.uniform(-50, 50)
        spots = [at(middle[0] + rng.uniform(-spread, spread), max(-60, min(60, middle[1] + rng.uniform(-spread, spread) / 2))) for _ in range(rng.randint(2, 6))]
        made = frame_of(marks(*spots))
        inside = [place_in(made, spot) for spot in spots]
        if not 1 <= made.zoom <= 8 or abs(made.latitude) + 90 / made.zoom > 90 + 1e-9 or not 0 <= made.longitude < 360 or None in inside:
            wrong.append(("out", made, inside))
        elif made.zoom > 1 and any(not 0.03 <= x <= 0.97 for x, _y in inside):
            wrong.append(("no air", made, inside))
        elif made.zoom < 8 and max(x for x, _y in inside) - min(x for x, _y in inside) < 0.55 and max(y for _x, y in inside) - min(y for _x, y in inside) < 0.55 and made.zoom > 1:
            wrong.append(("from too far", made, inside))
        elif frame_of(marks(*reversed(spots))) != made:
            wrong.append(("the order matters", made))
    check("all of them are inside with some air, from no farther than needed, in whatever order", wrong == [], (len(wrong), wrong[:2]))


# 5. All of it --------------------------------------------------------------------------------------------------------

def look_checks():
    from helpers.overlay.map_view import MapShown, look
    S = seen(frame("Go to Padre's Storage"), pilots=[pilot("Vexa_Nova", HUB), pilot("Tamsin_Rook", None, "Nyx")])
    shown = look(S, "")
    check("the map as it is drawn", (shown.body, shown.title, [row.mark.kind for row in shown.rows], shown.elsewhere, shown.picture, shown.note) ==
          ("Nyx1", "Nyx I", ["contract", "pilot", "me"], ("Tamsin_Rook (Nyx)",), None, ""), shown)
    check("... which is a value: the same twice is equal", look(S, "") == shown and isinstance(shown, MapShown))
    check("... framed on what is marked", shown.frame.zoom > 1, shown.frame)
    nowhere = look(seen(frame(at=STANTON), places=lambda: Finder(the_atlas(bodies=()))), "")
    check("with no planet to show it says so", nowhere.body == "" and nowhere.rows == () and "planet" in nowhere.note.lower(), nowhere)
    none = look(seen(frame(), places=None), "Nyx1")
    check("... and without an atlas, that it comes from the game's files", none.body == "" and "game" in none.note.lower() and none.note != nowhere.note, none)
    asked = look(S, "", body="Stanton1")
    check("another planet can be asked for", (asked.body, asked.title) == ("Stanton1", "Hurston") and asked.rows == (), asked)
    check("... and one that the atlas does not have is as none asked", look(S, "", body="Pyro99").body == "Nyx1")


def saved_checks():
    """The spots that the player saved (2026-12-30): none of them pushes the others off the list, nor the map away."""
    import math
    import types
    from helpers.overlay.map_view import frame_of, look, marks_of
    S = seen(frame(objective="Go to Padre's Storage"))
    S.here = HUB
    before = look(S, "")
    spots = [Spot("Nyx1", f"Spot {n}", (R * math.cos(n), -R * math.sin(n), 0.0)) for n in range(1, 4)]
    S.saved = tuple((types.SimpleNamespace(ident=n), spot) for n, spot in enumerate(spots, 1)) + ((types.SimpleNamespace(ident=9), Spot("Stanton1", "Other", (R, 0.0, 0.0))),)
    S.back = None
    shown = look(S, "")
    check("the saved spots of the planet are at the end of the list, with how far they are",
          [row.mark.name for row in shown.rows[:-3]] == [row.mark.name for row in before.rows] and sorted(row.mark.name for row in shown.rows[-3:]) == ["Spot 1", "Spot 2", "Spot 3"]
          and [row.km for row in shown.rows[-3:]] == sorted(row.km for row in shown.rows[-3:]), shown.rows)
    check("... and the map is seen from as near as without them", shown.frame == before.frame, (shown.frame, before.frame))
    from helpers.overlay.map_view import nearest
    S.saved = tuple((types.SimpleNamespace(ident=n), Spot("Nyx1", f"Spot {n}", (n, R, 0.0))) for n in range(1, 9))
    crowd = look(S, "")
    check("many of them beside me do not take the place of the contract among the nearest", nearest(crowd.rows, 3)[0].mark.kind == "contract", nearest(crowd.rows, 3))
    S.saved, S.back = tuple((types.SimpleNamespace(ident=n), spot) for n, spot in enumerate(spots, 1)), 2
    shown = look(S, "")
    kinds = [row.mark.name for row in shown.rows]
    check("the one to go back to is at the head, after the contract, and in the frame", kinds[:2] == ["Padre's Storage", "Spot 2"] and sorted(kinds[-2:]) == ["Spot 1", "Spot 3"]
          and shown.frame == frame_of([mark for mark in marks_of(S, "Nyx1") if mark.name not in ("Spot 1", "Spot 3")]) != before.frame, (kinds, shown.frame))


for title, body in (("the saved spots", saved_checks), ("the tracker", tracker_checks), ("the group", group_checks), ("the planet", planet_checks), ("the marks", mark_checks), ("the frame", frame_checks), ("all of it", look_checks)):
    section(title, body)
finish()
