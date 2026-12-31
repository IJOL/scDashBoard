r"""Tests for where the player is after a `/showlocation` (helpers.overlay.whereabouts), for how long,
and how the turn of a planet is learnt (helpers.atlas.calibration.Calibration).

Run from the project root:  .venv\Scripts\python.exe tests\test_whereabouts.py
"""

import copy
import json
import logging
import math
import sys
import tempfile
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


from helpers.atlas.atlas import VERSION, Atlas  # noqa: E402
from helpers.atlas.spots import Finder, Spot  # noqa: E402
from helpers.atlas.calibration import Calibration, Measure  # noqa: E402
from known_turns import KNOWN, calibrated  # noqa: E402
from helpers.atlas.turn import Turn  # noqa: E402
from helpers.overlay.state import Tracker  # noqa: E402
from helpers.overlay.whereabouts import Here, Whereabouts, name_of  # noqa: E402

FOLDER = tempfile.TemporaryDirectory(prefix="scdash-turns-")
CENTRE, DAYMAR = (1.0e9, 2.0e9, 0.0), (-3.0e9, 5.0e8, 0.0)
NOW = 1_800_000_000.0


def the_atlas():
    return Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"},
                  "bodies": [["Nyx1", "Nyx I", "nyx", 1000.0, 2.48, None, "", list(CENTRE)], ["Stanton2b", "Daymar", "stanton", 295.0, 2.48, None, "", list(DAYMAR)]],
                  "places": [["", "Padre's Storage", "Site", "", "Nyx1", 600.0, 0.0, 800.0, ""], ["Stanton2b_Shubin", "Shubin SCD-1", "Outpost", "", "Stanton2b", 295.0, 0.0, 0.0, ""],
                             ["Stanton2b_Town", "Daymar Town", "Landing zone", "", "Stanton2b", 0.0, -295.0, 0.0, ""], ["RR_DAY_LEO", "Daymar Station", "Station", "", "Stanton2b", 380.0, 0.0, 0.0, ""],
                             ["Kudre", "Kudre Ore", "Outpost", "", "Stanton2b", 0.0, 236.0, 177.0, ""]]})


FINDER = Finder(the_atlas())
NYX = [{"id": "NyxStar", "display_name": "Nyx"}, {"id": "Nyx1", "display_name": "Nyx I"}]
ON_DAYMAR = [{"id": "StantonStar", "display_name": "Stanton"}, {"id": "Stanton2b", "display_name": "Daymar"}]
SHUBIN = [*ON_DAYMAR, {"id": "Stanton2b_Shubin", "display_name": "Shubin"}]


def frame(at=NYX, to=None):
    out = {"game": {"state": "GAME_STATE_IN_GAME"}, "actor": {"vitals": {"health": {"current": 100.0}}, "state": {"player_name": "Demo_Pilot", "location": {"hierarchy": at}}}}
    if to:
        out["vehicle"] = {"state": {"class_name": "A_B", "health": 1.0, "quantum_travel": {"state": "QUANTUM_TRAVEL_STATE_TRAVELING", "destination": to, "remaining_distance_m": 1e9}}}
    return copy.deepcopy(out)


def reading(km, turn, at=NOW, centre=CENTRE, hours=2.48):
    """What `/showlocation` would say at those km of a body that turns so."""
    import struct
    day = struct.unpack("<f", struct.pack("<f", hours))[0]
    angle = math.radians(turn.degrees + 360 * (at - turn.at) / (day * 3600))
    x, y, z = km
    return {"at": at, "point": tuple(c + 1000 * v for c, v in zip(centre, (x * math.cos(angle) - y * math.sin(angle), x * math.sin(angle) + y * math.cos(angle), z)))}


class Player:
    """The tracker and the whereabouts, as the overlay has them."""

    def __init__(self, turns=None, places=lambda: FINDER):
        self.turns = turns if turns is not None else calibrated()
        self.tracker, self.where, self.t = Tracker(places=places), Whereabouts(self.turns), 0.0

    def frame(self, *args, **more):
        self.t += 0.1
        S = self.tracker.update(frame(*args, **more), self.t)
        self.where.place(S)
        return S


def spot_checks():
    turn = KNOWN["Nyx1"]
    one = Player()
    before = one.frame()
    check("before a reading, what the telemetry says", before.here == Spot("Nyx1", "Nyx I", None) and before.exact is None)
    one.where.heard(reading((600.0, 0.0, 800.0), turn))
    S = one.frame()
    check("a reading at a place is that place, to the metre", S.here.name == "Padre's Storage" and math.dist(S.here.km, (600.0, 0.0, 800.0)) < 0.001, S.here)
    check("... with when it was", S.exact == Here(S.here, NOW, True), S.exact)
    for _ in range(100):
        S = one.frame()
    check("it stays while nothing says that the player has gone", S.exact is not None and S.exact.at == NOW)
    one.where.heard(reading((0.0, 1000.0, 0.0), turn, NOW + 500))
    check("another reading takes its place, whatever the ground has turned", math.dist(one.frame().here.km, (0.0, 1000.0, 0.0)) < 0.001 and one.frame().exact.at == NOW + 500)
    check("a jump ends it", one.frame(to={"id": "Stanton2b", "display_name": "Daymar"}).exact is None and one.frame().exact is None)
    for what, at in (("another planet", ON_DAYMAR), ("a place that the game names", [*NYX, {"id": "x", "display_name": "Padre's Storage"}]), ("space", NYX[:1])):
        two = Player()
        two.where.heard(reading((600.0, 0.0, 800.0), turn))
        two.frame()
        check(f"{what} ends it", two.frame(at).exact is None and two.frame().exact is None)
    space = Player()
    space.where.heard({"at": NOW, "point": (5.0e10, 0.0, 0.0)})
    late = Player(turns=calibrated())
    late.where.heard({"at": NOW - 60.0, "point": (5.0e10, 0.0, 0.0), "heard": NOW, "game": True})
    late.where._places, late.where._told = None, None
    check("how long ago it was is by this PC's clock, that of the screen", late.frame().point[0] == NOW, late.where._reading)
    check("a reading in space is no spot on a planet", space.frame(NYX[:1]).exact is None and space.frame(NYX[:1]).here is None)
    late, atlas = Player(places=lambda: atlas[0]), [None]
    late.where.heard(reading((600.0, 0.0, 800.0), turn))
    late.frame()
    atlas[0] = FINDER
    check("an atlas that comes later places the reading there is", late.frame().here.name == "Padre's Storage")
    from helpers.realtime.payload import player_state_payload
    alone = Tracker(places=lambda: FINDER).update(frame(), 1.0)
    check("the group's state is another one, which knows nothing of it", player_state_payload(alone, "Ana")["location"] == "Nyx \u203a Nyx I" and not hasattr(alone, "exact"))


def name_checks():
    atlas = the_atlas()
    camps = Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"}, "bodies": [["Nyx1", "Nyx I", "nyx", 1000.0, 2.48, None, "", list(CENTRE)]],
                   "places": [["", "Padre's Storage", "Site", "", "Nyx1", 600.0, 0.0, 800.0, ""], *(["", "Campsite", "Camp", "", "Nyx1", 580.0 + n, 0.0, 814.6, ""] for n in range(4))]})
    check("one of two hundred campsites says nothing from afar", name_of(camps, "Nyx1", (579.0, 2.0, 815.3)) == "26 km from Padre's Storage", name_of(camps, "Nyx1", (579.0, 2.0, 815.3)))
    check("... but on it, it does", name_of(camps, "Nyx1", (580.0, 0.0, 814.6)) == "Campsite")
    check("on a place, its name; near it, how far; far from all, where on the map", [name_of(atlas, "Nyx1", km) for km in ((600.1, 0.1, 799.9), (580.0, 0.0, 814.6), (0.0, -1000.0, 0.0), (0.0, 700.0, -714.1))] ==
          ["Padre's Storage", "25 km from Padre's Storage", "0.0\u00b0 N, 270.0\u00b0 E", "45.6\u00b0 S, 90.0\u00b0 E"],
          [name_of(atlas, "Nyx1", km) for km in ((600.1, 0.1, 799.9), (580.0, 0.0, 814.6), (0.0, -1000.0, 0.0), (0.0, 700.0, -714.1))])


def orbit_checks():
    """A station in orbit is over the ground and not on it."""
    atlas = the_atlas()
    check("on the ground under a station one is not at it, nor near it", name_of(atlas, "Stanton2b", (294.0, 24.0, 0.0)) == "24 km from Shubin SCD-1" and name_of(atlas, "Stanton2b", (295.0, 0.1, 0.0)) == "Shubin SCD-1",
          (name_of(atlas, "Stanton2b", (294.0, 24.0, 0.0)), name_of(atlas, "Stanton2b", (295.0, 0.1, 0.0))))
    check("in the hangar of a station one is at it, and so far from an outpost one is not", (name_of(atlas, "Stanton2b", (380.0, 1.7, 0.0)), name_of(atlas, "Stanton2b", (295.0, 1.7, 0.0))) == ("Daymar Station", "1.7 km from Shubin SCD-1"),
          (name_of(atlas, "Stanton2b", (380.0, 1.7, 0.0)), name_of(atlas, "Stanton2b", (295.0, 1.7, 0.0))))
    check("... and on the station one is not at what is under it", name_of(atlas, "Stanton2b", (380.0, 0.1, 0.0)) == "Daymar Station", name_of(atlas, "Stanton2b", (380.0, 0.1, 0.0)))


def learn_checks():
    file = Path(FOLDER.name) / "deep" / "calibration.json"
    truth = Turn(77.0, NOW - 12345.0)
    far = reading((-200.0, 100.0, 190.0), truth, centre=DAYMAR)
    one = Player(Calibration(file))
    one.where.heard(far)
    S = one.frame(ON_DAYMAR)
    check("on a planet whose turn nobody knows there is no spot, and it is said", S.exact == Here(Spot("Stanton2b", "Daymar", None), NOW, False) and S.here == Spot("Stanton2b", "Daymar", None), (S.exact, S.here))
    wrong = one.where.i_am_at(FINDER, (-200.0, 100.0, -190.0))
    check("saying that it was where it cannot have been does nothing, and it is said why", wrong == "Not there: you typed /showlocation 416 km further north" and one.frame(ON_DAYMAR).exact.known is False and not file.exists(), wrong)
    check("the player can say where it was", one.where.i_am_at(FINDER, (-200.0, 100.0, 190.0)) == "" and math.dist(one.frame(ON_DAYMAR).here.km, (-200.0, 100.0, 190.0)) < 0.001, one.frame(ON_DAYMAR).here)
    check("... and say it again, for it was learnt here", one.frame(ON_DAYMAR).exact.ours is True)
    one.where.heard(reading((0.0, 295.0, 0.0), truth, NOW + 86400.0, DAYMAR))
    check("... and from then on it is known there, for good", math.dist(one.frame(ON_DAYMAR).here.km, (0.0, 295.0, 0.0)) < 0.01, one.frame(ON_DAYMAR).here)
    again = Player(Calibration(file))
    again.where.heard(reading((0.0, 0.0, 295.0), truth, NOW + 5.0, DAYMAR))
    again.where.heard(reading((100.0, 200.0, 190.0), truth, NOW + 900.0, DAYMAR))
    check("... also the next time that the app starts", again.frame(ON_DAYMAR).exact.known and math.dist(again.frame(ON_DAYMAR).here.km, (100.0, 200.0, 190.0)) < 0.01, again.frame(ON_DAYMAR).here)
    check("nobody can say it without a reading", "/showlocation" in Player().where.i_am_at(FINDER, (1.0, 2.0, 3.0)) and "/showlocation" in Player().where.i_am_at(None, (1.0, 2.0, 3.0)))

    # the game names the place, and one may be some kilometres from the middle of it
    file.unlink()
    named = Player(Calibration(file))
    named.where.heard(reading((294.9, 3.0, 0.0), truth, centre=DAYMAR))
    S = named.frame(SHUBIN)
    check("a reading at a place that the game names teaches it by itself, more or less", S.exact.known and S.exact.ours and S.here.name == "near Shubin SCD-1" and math.dist(S.here.km, (295.0, 0.0, 0.0)) < 0.2, S.here)
    kudre = (0.0, 236.0, 177.0)
    named.where.heard(reading(kudre, truth, NOW + 900.0, DAYMAR))
    check("... and so are the ones after it, elsewhere on that moon", named.frame(ON_DAYMAR).here.name == "near Kudre Ore" and 1 < math.dist(named.frame(ON_DAYMAR).here.km, kudre) < 3, named.frame(ON_DAYMAR).here)
    named.where.heard(reading((0.0, 200.0, 216.85), truth, NOW + 950.0, DAYMAR))
    check("... with how far, about", named.frame(ON_DAYMAR).here.name == "about 54 km from Kudre Ore", named.frame(ON_DAYMAR).here)
    check("... the next time that the app starts too", (lambda S: (S.exact.ours, S.here.name))((lambda two: (two.where.heard(reading(kudre, truth, NOW + 960.0, DAYMAR)), two.frame(ON_DAYMAR))[1])(Player(Calibration(file)))) == (True, "near Kudre Ore"))
    named.where.heard(reading(kudre, truth, NOW + 1000.0, DAYMAR))
    named.frame(ON_DAYMAR)
    check("said at a small place, it is exact from then on", named.where.i_am_at(FINDER, kudre) == "" and named.frame(ON_DAYMAR).here.name == "Kudre Ore" and math.dist(named.frame(ON_DAYMAR).here.km, kudre) < 0.001,
          named.frame(ON_DAYMAR).here)
    named.where.heard(reading((-100.0, 200.0, 190.0), truth, NOW + 2000.0, DAYMAR))
    check("... to the metre", math.dist(named.frame(ON_DAYMAR).here.km, (-100.0, 200.0, 190.0)) < 0.01 and not named.frame(ON_DAYMAR).here.name.startswith("about"), named.frame(ON_DAYMAR).here)
    town = Player(calibrated())
    town.where.heard(reading((3.0, -294.98, 0.0), truth, centre=DAYMAR))
    town.frame(ON_DAYMAR)
    check("said at a landing zone, which is kilometres wide, it is more or less too", town.where.i_am_at(FINDER, (0.0, -295.0, 0.0)) == "" and town.frame(ON_DAYMAR).here.name == "near Daymar Town", town.frame(ON_DAYMAR).here)
    station = Player(calibrated())
    station.where.heard(reading((380.0, 0.0, 0.0), truth, centre=DAYMAR))
    S = station.frame([*ON_DAYMAR, {"id": "RR_DAY_LEO", "display_name": "Daymar Station"}])
    check("a station in orbit teaches nothing by itself: who knows whether it goes with the ground", S.exact.known is False, S.exact)
    near = Player(calibrated())
    near.frame(at=ON_DAYMAR[:1], to={"id": "Stanton2b_Shubin", "display_name": "Shubin"})
    going = frame(at=ON_DAYMAR[:1], to={"id": "Stanton2b_Shubin", "display_name": "Shubin"})
    going["vehicle"]["state"]["quantum_travel"]["remaining_distance_m"] = 10.0
    near.tracker.update(going, 5.0)
    near.t = 6.0
    near.where.heard(reading((0.0, 295.0, 0.0), truth, centre=DAYMAR))
    S = near.frame(ON_DAYMAR)
    check("... and one near where a jump ended does not: near is not there", S.here.name == "near Shubin SCD-1" and S.exact.known is False, (S.here, S.exact))
    def of_daymar(place, turn, **more):
        return Measure("Stanton2b", place, turn.degrees, turn.at, 0.1, more.pop("hand", False), more.pop("build", "9"), **more)

    def at_kudre(player, off=0.0, at=NOW + 900.0):
        """The game names Kudre Ore too, in this atlas."""
        player.where.heard(reading((off, 236.0, 177.0), truth, at, DAYMAR))
        S = player.frame([*ON_DAYMAR, {"id": "Kudre", "display_name": "Kudre Ore"}])
        return S, player.where.said
    turns = calibrated()
    turns.learn(of_daymar("", truth, hand=True))
    sure = Player(turns)
    sure.where.heard(reading((294.985, 3.0, 0.0), truth, centre=DAYMAR))
    check("some km from the middle of a place, one that is known well stays as it is", sure.frame(SHUBIN).here.name == "3.0 km from Shubin SCD-1" and turns.of("Stanton2b") == truth and sure.where.said == "", (sure.frame(SHUBIN).here, turns.of("Stanton2b"), sure.where.said))

    # each reading at a place with a name is a measurement (the calibration's design, 2026-12-31)
    two = Player(calibrated())
    two.where.heard({**reading((295.0, 0.0, 0.0), truth, centre=DAYMAR), "game": True})
    S = two.frame(SHUBIN)
    check("the first one teaches it, more or less, and it is said", (S.here.name, two.where.said) == ("near Shubin SCD-1", "Now it is known, more or less, how Daymar turns, from Shubin SCD-1"), (S.here.name, two.where.said))
    for _ in range(50):
        two.frame(SHUBIN)
    check("... once, however many frames come", len(two.turns._mine) == 1 and [(one.place, one.game, one.build, one.hand) for one in two.turns._mine.values()] == [("Stanton2b_Shubin", True, "9", False)], two.turns._mine)
    S, said = at_kudre(two)
    check("another place that agrees makes it exact, and it is said", (S.here.name, said) == ("Kudre Ore", "Now it is known how Daymar turns, from Kudre Ore"), (S.here.name, said))
    S, said = at_kudre(two, at=NOW + 1000.0)
    check("... and from then on there is nothing to say", (S.here.name, said) == ("Kudre Ore", ""), (S.here.name, said))
    other = Turn(truth.degrees + 60.0, truth.at)
    moved = calibrated()
    moved.others([{**of_daymar(name, other)._asdict(), "key": f"Stanton2b:{name}"} for name in ("a", "b")], NOW)
    lost = Player(moved)
    lost.where.heard(reading((295.0, 0.0, 0.0), truth, centre=DAYMAR))
    S = lost.frame(SHUBIN)
    check("where the game says one is does not fit with what is known: it is said, and one is where the game says", (S.here.name, lost.where.said) == ("near Shubin SCD-1", "How Daymar turns does not fit any more: make another Locate me at a small place"), (S.here.name, lost.where.said))
    check("... until another place of here agrees", (lambda found: (found[0].here.name, lost.turns.doubtful("Stanton2b")))(at_kudre(lost)) == ("Kudre Ore", False), lost.frame(ON_DAYMAR).here)
    for height, off_km in ((100.0, 14.0), (1.5, 14.0)):
        high = Player(calibrated())
        high.turns.learn(of_daymar("", truth, hand=True))
        high.where.heard(reading((295.0 + height, off_km, 0.0), truth, centre=DAYMAR))
        high.frame(SHUBIN)
        check(f"flying {height} km over a place that the game names already, {off_km} km from it, teaches nothing and gives no alarm", high.where.said == "" and high.turns.of("Stanton2b") == truth and len(high.turns._mine) == 1, (high.where.said, high.turns._mine))
    out = Player(calibrated())
    out.where.heard({"at": NOW, "point": (9.0e9, 9.0e9, 0.0)})
    out.frame(SHUBIN)
    check("a reading that is nowhere near the planet that the game names: the map of the system does not fit", out.where.said == "The map of the Stanton system does not fit the game's" and out.turns._mine == {}, out.where.said)
    from helpers.overlay.whereabouts import Known
    played = Player(Known(calibrated()))
    played.where.heard(reading((295.0, 0.0, 0.0), truth, centre=DAYMAR))
    check("a capture that plays teaches nothing", played.frame(SHUBIN).exact.known is False and played.where.said == "", played.where.said)
    blocked = Path(FOLDER.name) / "a file"
    blocked.write_text("x", encoding="utf-8")
    logging.disable(logging.CRITICAL)
    turns = Calibration(blocked / "calibration.json")
    turns.learn(of_daymar("a", truth, hand=True))
    logging.disable(logging.NOTSET)
    check("one that cannot be saved holds while the app runs", turns.of("Stanton2b") == truth)


for title, body in (("the spot", spot_checks), ("its name", name_checks), ("in orbit", orbit_checks), ("the turns", learn_checks)):
    section(title, body)
finish()
