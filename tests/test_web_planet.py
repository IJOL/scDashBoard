r"""The map of the web panel's big screen (helpers.web.planet): the overlay's own, told to a page.

Run from the project root:  .venv\Scripts\python.exe -B tests\test_web_planet.py

What the map shows is tried in test_map_view.py; here, that the page is told it, how often, and
that nothing is learnt nor written by it. The atlas is the small one of the tests.
"""

import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from small_atlas import the_atlas  # noqa: E402

from helpers.atlas.spots import Finder, Spot  # noqa: E402
from helpers.realtime.payload import Meet  # noqa: E402
from helpers.web.planet import PlanetMap  # noqa: E402

failures = []


def same(name, got, wanted):
    ok = got == wanted
    print((("OK   " if ok else "FAIL ") + name + ("" if ok else f"  [{got!r}, not {wanted!r}]")).encode("ascii", "backslashreplace").decode("ascii"))
    if not ok:
        failures.append(name)


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


def frame(*levels, state="GAME_STATE_IN_GAME"):
    return {"game": {"state": state}, "actor": {"state": {"player_name": "Demo_Pilot", "uec_balance": "123456", "location": {"hierarchy": [{"id": ident, "display_name": name} for ident, name in levels]}}}}


LORVILLE = frame(("Stanton1", "Hurston"), ("Stanton1_Lorville", "Lorville"))
finder, clock = Finder(the_atlas()), Clock()
chart = PlanetMap(lambda: finder, clock=clock)
same("before anything there is no map", chart.shown, None)
chart.heard(LORVILLE)
shown = chart.shown
same("the planet where one is", (shown["body"], shown["title"], shown["note"]), ("Stanton1", "Hurston", ""))
same("... and oneself in the middle of it", shown["rows"], [{"kind": "me", "name": "Lorville", "note": "you", "at": [0.5, 0.5], "far": ""}])
same("it is text for a page, with nothing private", [word for word in ("Demo_Pilot", "123456") if word in json.dumps(shown, allow_nan=False)], [])

chart.pilots([{"handle": "Kestrel", "status": "FLYING", "location": "Hurston \u203a Fetch", "spot": Spot("Stanton1", "Fetch", (1000.0, 0.0, 0.0))},
              {"handle": "Nox", "status": "FLYING", "location": "Nyx \u203a Levski", "spot": Spot("Nyx1", "Levski", (0.0, 1000.0, 0.0))},
              {"handle": "Vexa", "status": "ON FOOT", "location": "Hurston", "spot": Spot("Stanton1", "Hurston", None)}])
clock.now += 0.5
chart.heard(LORVILLE)
same("it is not looked at again so soon", chart.shown is shown, True)
clock.now += 0.6
chart.heard(LORVILLE)
rows = {row["name"]: row for row in chart.shown["rows"]}
same("the pilots of that planet, and how many are elsewhere", (sorted(rows), chart.shown["elsewhere"]), (["Kestrel", "Lorville", "Vexa"], 1))
same("how far one is over the ground", rows["Kestrel"]["far"], "927 km")  # 53 degrees of 1,000 km
same("who is only on the planet has no place in it", (rows["Vexa"]["at"], rows["Vexa"]["note"]), (None, "somewhere on Hurston"))
same("the two are framed, with air round them", all(0.05 < at < 0.95 for name in ("Kestrel", "Lorville") for at in rows[name]["at"]) and chart.shown["frame"][2] > 1, True)

chart = PlanetMap(lambda: finder, meeting=types.SimpleNamespace(meet=Meet(Spot("Nyx1", "The Yard", (0.0, 0.0, 1000.0)), 5.0)), clock=clock)
chart.heard(LORVILLE)
same("one's own meeting decides the planet, as in the overlay", (chart.shown["title"], chart.shown["rows"][0]["kind"], chart.shown["rows"][0]["name"]), ("Nyx I", "meet", "The Yard"))
chart = PlanetMap(clock=clock)
chart.heard(LORVILLE)
same("with no atlas: no planet, and why", (chart.shown["body"], bool(chart.shown["note"])), ("", True))
chart.pilots(None)  # what a broken group would say
chart.heard({})

learnt = []
turns = types.SimpleNamespace(of=lambda body: None, ours=lambda body: False, doubtful=lambda body: False, atlas=lambda atlas: None, learn=lambda *turn: learnt.append(turn))
chart = PlanetMap(lambda: finder, turns=turns, clock=clock)
chart.point({"at": 1.0, "point": (1.0, 2.0, 3.0)})
chart.heard(LORVILLE)
same("a /showlocation teaches it nothing: that is the overlay's, and two would write one file", (learnt, chart.shown["title"]), ([], "Hurston"))

# 2026-12-30: a reading of a capture that plays, and one's own back after it
from helpers.atlas.turn import Turn  # noqa: E402
placed = Finder(the_atlas())
nyx = placed.atlas.bodies["Nyx1"]
placed.atlas.bodies["Nyx1"] = nyx._replace(centre=(1.0e9, 2.0e9, 0.0), radius=1000.0, day=2.48)
turns = types.SimpleNamespace(of=lambda body: Turn(0.0, 0.0), ours=lambda body: False, doubtful=lambda body: False, atlas=lambda atlas: None, learn=lambda *turn: learnt.append(turn))
chart = PlanetMap(lambda: placed, turns=turns, clock=clock)
NYX = frame(("Nyx1", "Nyx I"))


def me(replay=False):
    clock.now += 2
    chart.heard({**NYX, "_replay": True} if replay else NYX)
    return next((row["at"] is not None for row in chart.shown["rows"] if row["kind"] == "me"), None)


same("at first one is only somewhere on it", me(), False)
chart.point({"at": 0.0, "point": (1.0e9 + 1.0e6, 2.0e9, 0.0), "_replay": True})
same("a reading of a capture is not one's own", me(), False)
same("... and is there while it plays", me(replay=True), True)
chart.point({"point": None, "_replay": True})
same("... until a jump along it", me(replay=True), False)
chart.point({"at": 0.0, "point": (1.0e9, 2.0e9 + 1.0e6, 0.0)})
same("one's own is not in the capture", me(replay=True), False)
same("... and is there after Stop", me(), True)
same("nothing was learnt of it", learnt, [])

# 2026-12-31: the saved spots, one's own and those that others share
from helpers.services.saved_spots import Saved  # noqa: E402


class Spots:
    def __init__(self, many=0):
        self.chosen = Saved(1, "Good cave", "Stanton1", "Hurston", 0.0, (0.0, 0.0, 0.0))
        water = self.chosen._replace(ident=-1, name="Water", by="Ana", key="k")
        self.kept = [(self.chosen, Spot("Stanton1", "Good cave", (0.0, -1000.0, 0.0))), (water, Spot("Stanton1", "Water", (0.0, -999.0, 40.0))), (water._replace(ident=-2, name="Elsewhere"), Spot("Nyx1", "Elsewhere", (0.0, 1000.0, 0.0)))]
        self.kept += [(water._replace(ident=-10 - n, name=f"W{n}"), Spot("Stanton1", f"W{n}", (0.0, -999.0, 40.0 + n))) for n in range(many)]

    def marks(self, _atlas):
        return tuple(self.kept)


spots = Spots()
chart = PlanetMap(lambda: finder, spots=spots, clock=clock)
chart.heard(LORVILLE)
rows = {row["name"]: row for row in chart.shown["rows"]}
same("the saved spots of that planet are on it, one's own and those of others", sorted(name for name, row in rows.items() if row["kind"] == "saved"), ["Good cave", "Water"])
same("... which one goes back to, and whose the other is", ([rows[name].get("back", False) for name in ("Good cave", "Water", "Lorville")], rows["Water"]["note"]), ([True, False, False], "shared by Ana"))
same("... where they are, and how far", (rows["Good cave"]["at"] is not None, rows["Good cave"]["far"] != ""), (True, True))
clock.now += 2
chart.heard({**LORVILLE, "_replay": True})
same("not in a capture that plays, which is of another moment", [row for row in chart.shown["rows"] if row["kind"] == "saved"], [])
chart = PlanetMap(lambda: finder, spots=Spots(many=200), clock=clock)
chart.heard(LORVILLE)
same("of very many, the nearest", (len([row for row in chart.shown["rows"] if row["kind"] == "saved"]), [row["kind"] for row in chart.shown["rows"]][:1], "me" in [row["kind"] for row in chart.shown["rows"]]), (61, ["saved"], True))

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
