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
turns = types.SimpleNamespace(of=lambda body: None, ours=lambda body: False, learn=lambda *turn: learnt.append(turn))
chart = PlanetMap(lambda: finder, turns=turns, clock=clock)
chart.point({"at": 1.0, "point": (1.0, 2.0, 3.0)})
chart.heard(LORVILLE)
same("a /showlocation teaches it nothing: that is the overlay's, and two would write one file", (learnt, chart.shown["title"]), ([], "Hurston"))

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
