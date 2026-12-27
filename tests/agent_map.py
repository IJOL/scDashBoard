r"""My own checks of the map band (the lead's review item 336): the edges the arbiter of
tests/test_map_view.py and tests/test_map_panel.py leaves out — a jump whose destination the
atlas does not have, the meetings in the list, names placed whole when there is room beside
them, and what the panel redraws for.

Run from the project root:  .venv\Scripts\python.exe tests\agent_map.py
"""

import copy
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


from drawn import Drawn  # noqa: E402
from helpers.atlas.spots import Finder, Spot  # noqa: E402
from helpers.overlay.map_view import Mark, Row, angles, frame_of, look, nearest, place_in, rows_of  # noqa: E402
from helpers.overlay.panel import Changes, box_rect, panel  # noqa: E402
from helpers.overlay.state import Tracker  # noqa: E402
from helpers.realtime.payload import participant_from_envelope  # noqa: E402
from small_atlas import R, the_atlas  # noqa: E402

FINDER = Finder(the_atlas())
NYX = [{"id": "NyxSolarSystem", "display_name": "Nyx System"}, {"id": "NyxStar", "display_name": "Nyx"}, {"id": "Nyx1", "display_name": "Nyx I"}]
STANTON = [{"id": "StantonSolarSystem", "display_name": "Stanton"}, {"id": "Stanton1", "display_name": "Hurston"}]


def frame(at=NYX, to=None, left=None, actor=True):
    state = {"player_name": "Demo_Pilot", "location": {"hierarchy": at}}
    out = {"game": {"state": "GAME_STATE_IN_GAME", "debug": {"shard_id": "pub_euw1b_13486822_230"}},
           "actor": {"vitals": {"health": {"current": 100.0}}, "state": state}}
    if to:
        out["vehicle"] = {"state": {"class_name": "DRAK_Cutlass", "name": "Drake Cutlass", "health": 1.0,
                                    "quantum_travel": {"state": "QUANTUM_TRAVEL_STATE_TRAVELING",
                                    "destination": {"id": to[0], "display_name": to[1]}, "remaining_distance_m": left, "eta_seconds": 9.0}}}
    if not actor:
        del out["actor"]
    return copy.deepcopy(out)


def seen(*frames, pilots=()):
    tracker = Tracker(places=lambda: FINDER)
    tracker.set_participants(list(pilots))
    for n, one in enumerate(frames):
        S = tracker.update(one, 40.0 + n / 10)
    S.wall, S.view = 1_800_000_000.0, "pve"
    return S


def pilot(handle, spot=None, status="LANDED"):
    return {"handle": handle, "shard": "", "ship": "TITAN", "faces": [1.0] * 4, "hull": 1.0, "health": 100.0, "status": status,
            "mission": None, "location": "Nyx › Nyx I", "crime_stat": 0, "armistice": False, "game_mode": "SC_Default",
            "combat": None, "follow": "", "did": (), "goal": None, "spot": spot}


# 1. The view, at the edges the arbiter leaves -------------------------------------------------

def view_checks():
    check("a spot at the centre of nothing says nothing of where it is", angles((0.0, 0.0, 0.0)) == (0.0, 0.0))
    poles = tuple(Mark("pilot", n, "", Spot("Nyx1", n, km)) for n, km in enumerate(((0.0, 0.0, R), (0.0, 0.0, -R))))
    made = frame_of(poles)
    check("the two poles are both in it, from no farther than the whole",
          made.zoom == 1.0 and place_in(made, poles[0].spot.km) is not None and place_in(made, poles[1].spot.km) is not None, made)
    S = seen(frame(at=STANTON[:1], to=("RR_JP_x", "Gate"), left=1e10), frame(at=STANTON[:1], to=("RR_JP_x", "Gate"), left=10.0))
    check("a jump whose destination the atlas does not have leaves the last one shown",
          look(S, "Stanton2b").body == "Stanton2b" and S.jump.spot is None, S.jump)
    marks = (Mark("me", "x", "you", Spot("Nyx1", "y", None)),
             Mark("pilot", "Vexa", "n", Spot("Nyx1", "z", (0.0, 0.0, R))),
             Mark("meet", "Drury", "Meet", Spot("Nyx1", "d", (0.0, R, 0.0))),
             Mark("contract", "Padre", "your contract", Spot("Nyx1", "p", (0.0, 0.0, R))))
    check("the meetings go with the contract, before the pilots",
          [row.mark.kind for row in rows_of(seen(frame()), marks)] == ["contract", "meet", "pilot", "me"],
          [row.mark.kind for row in rows_of(seen(frame()), marks)])
    rows = (Row(marks[0], 3.0), Row(marks[1], 3.0), Row(marks[2], 1.0))
    check("asking for more than there is gives all of them but me",
          [row.mark.kind for row in nearest(rows, 9)] == ["meet", "pilot"], [row.mark.kind for row in nearest(rows, 9)])
    asked = look(seen(frame()), "", body="Stanton1")
    check("a planet asked for and held by the atlas is shown with what is on it",
          (asked.body, asked.title, asked.note, asked.rows) == ("Stanton1", "Hurston", "", ()), asked)


# 2. The tracker and the group, at the edges ----------------------------------------------------

def tracker_checks():
    to = ("Stanton1_Lorville", "Lorville")
    near = Spot("Stanton1", "near Lorville", (600.0, -800.0, 0.0))
    S = seen(frame(at=STANTON, to=to, left=1000.0), frame(at=STANTON, to=to, left=5.0))
    check("at ninety-nine per cent of the jump one has arrived", S.arrived == Spot("Stanton1", "Lorville", (600.0, -800.0, 0.0)), S.arrived)
    check("... and near it", S.here == near, S.here)
    S = seen(frame(at=STANTON, to=to, left=1000.0), frame(at=STANTON, to=to, left=10.0), frame(at=STANTON, actor=False))
    check("a frame without the pilot keeps where one is, near or not", S.arrived is not None and S.here == near, (S.arrived, S.here))
    broken = participant_from_envelope("A", {"spot": {"body": "Nyx1", "name": "Nyx I", "km": [float("nan"), 0.0, 0.0]}})["spot"]
    check("a km that is not a figure leaves the body alone", broken == Spot("Nyx1", "Nyx I", None), broken)


# 3. The drawing, at the edges --------------------------------------------------------------------

def state(shown=None):
    tracker = Tracker()
    tracker.set_participants([pilot("Pilot_0")])
    S = tracker.update({"game": {"state": "GAME_STATE_IN_GAME"}, "actor": {"vitals": {"health": {"current": 100.0}},
                       "state": {"player_name": "Demo_Pilot", "locomotion": "ACTOR_LOCOMOTION_STATE_ON_FOOT",
                                 "location": {"hierarchy": [{"id": "Nyx1", "display_name": "Nyx I"}]}}}}, 40.0)
    S.view, S.wall, S.map = "pve", None, shown
    return S


def map_names(drawn):
    """The names on the map: size 10.5 and left of the list."""
    return [t[3] for t in drawn.texts if t[5] == 10.5 and t[1] < 500]


def drawing_checks():
    from helpers.overlay.map_view import MapShown
    pad = Spot("Nyx1", "x", (0.0, 0.0, R))
    whole = MapShown(body="Nyx1", title="Nyx I", rows=(Row(Mark("contract", "Padre's Storage", "your contract", pad), 1.0),))
    drawn = Drawn(panel, state(whole))
    check("a name is placed whole when there is room beside it (review of 335)", "Padre's Storage" in map_names(drawn), map_names(drawn))
    long_name = "A Very Long Name Indeed That Will Not Fit In Any Side Of This Map At All And Then Some More On Top Of That Again And Again"
    crowded = whole._replace(rows=(Row(Mark("contract", long_name, "your contract", pad), 1.0),))
    drawn = Drawn(panel, state(crowded))
    check("... and one longer than the map is not there: the list has it, cut", not [t for t in map_names(drawn) if t.startswith("A Very")] and
          any(t.startswith("A Very Long") and t.endswith("...") for t in drawn.words), map_names(drawn))
    closed, opened = state(), state(whole)
    check("the written line goes under the band", box_rect(opened)[1] - box_rect(closed)[1] == 252, (box_rect(closed), box_rect(opened)))

    def draws(before, after):
        changes = Changes()
        changes.visible(before)
        after.t = before.t + 1
        return changes.visible(after)

    two = whole._replace(rows=(whole.rows[0], Row(Mark("pilot", "Vexa", "n", Spot("Nyx1", "z", (0.0, R, 0.0))), 2.0)))
    check("the order of the list is drawn again", draws(state(two), state(whole._replace(rows=tuple(reversed(two.rows))))))
    check("... and a distance that changes", draws(state(whole), state(whole._replace(rows=(whole.rows[0]._replace(km=2.0),)))))
    check("... and who is elsewhere", draws(state(whole), state(whole._replace(elsewhere=("A (Nyx I)",)))))


for title, body in (("the view", view_checks), ("the tracker", tracker_checks), ("the drawing", drawing_checks)):
    section(title, body)
finish()