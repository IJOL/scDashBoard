r"""The map of the system, in space (helpers.overlay.system_view), 2026-12-30.

Run from the project root:  .venv\Scripts\python.exe -B tests\test_system_view.py
"""

import math
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.atlas.atlas import VERSION, Atlas, turned  # noqa: E402
from helpers.atlas.spots import Finder, Spot, far  # noqa: E402
from helpers.overlay.system_view import SystemHand, look, orbit, place_in  # noqa: E402

failures = []


def same(name, got, wanted):
    ok = got == wanted
    print((("OK   " if ok else "FAIL ") + name + ("" if ok else f"  [{got!r}, not {wanted!r}]")).encode("ascii", "backslashreplace").decode("ascii")[:900])
    if not ok:
        failures.append(name)


G = 1e9
BODIES = [["Nyx1", "Nyx I", "nyx", 1000.0, 2.48, None, "", [6 * G, 0.0, 0.0]], ["Stanton1", "Hurston", "stanton", 1000.0, 2.48, None, "", [12 * G, 0.0, 0.0]],
          ["Stanton1a", "Arial", "stanton", 344.0, 5.5, None, "", [12.03 * G, 0.0, 0.0]], ["Stanton4", "microTech", "stanton", 1000.0, 4.1, None, "", [0.0, 40 * G, 0.0]],
          ["Pyro1", "Pyro I", "pyro", 411.0, 2.4, None, "", [2 * G, 0.0, 0.0]], ["Stanton9", "Lost", "stanton", 1.0, 1.0, None, "", None]]
SPACE = [["StantonPyro", "Stanton-Pyro Jump Point", "jump", "stanton", 3 * G, -28 * G, 0.0, ""], ["Kareah", "Security Post Kareah", "station", "stanton", 13 * G, 1 * G, 0.0, ""],
         ["", "HUR L1", "point", "stanton", 11.5 * G, 0.0, 0.0, ""], ["", "Mining Base #1", "base", "stanton", 12.1 * G, 0.1 * G, 0.0, ""], ["RR_JP_NyxPyro", "Pyro Gateway", "jump", "nyx", 0.0, 9 * G, 0.0, "Pyro Gateway"],
         ["QV_1", "QV Station", "base", "nyx", 20 * G, 0.0, 0.0, ""], ["QV_2", "QV Station", "base", "nyx", -20 * G, 0.0, 0.0, ""], ["", "Estaci\u00f3n Uno", "station", "nyx", 0.0, -9 * G, 0.0, "Station One"]]
ATLAS = Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"}, "bodies": BODIES, "places": [], "space": SPACE, "ships": {}, "drawings": {}})
FINDER = Finder(ATLAS)


def state(system="stanton", here=None, point=None, jump=None, location="", pilots=(), saved=(), back=None, goal=None, places=FINDER, replay=False, ids=(), meets=()):
    return types.SimpleNamespace(places=places, system=system, here=here, point=point, jump=jump, location=location, participants=list(pilots), space_saved=tuple(saved), back=back, goal=goal,
                                 wall=1000.0, replay=replay, place_ids=tuple(ids), meets=tuple(meets))


def names(shown, kind=None):
    return [row.mark.name for row in shown.rows if kind is None or row.mark.kind == kind]


# 1. Which system, and what is in it
shown = look(state(), None)
same("the system that the telemetry says, and nothing of another", (shown.body, shown.title, sorted({one.name for one in shown.items})),
     ("stanton", "STANTON SYSTEM", sorted(["Hurston", "Arial", "microTech", "Stanton-Pyro Jump Point", "Security Post Kareah", "HUR L1", "Mining Base #1"])))
same("each system its own", (look(state("nyx"), None).title, look(state("pyro"), None).title), ("NYX SYSTEM", "PYRO SYSTEM"))
same("Pyro where the game has it", next(one.at for one in look(state("pyro"), None).items if one.name == "Pyro I")[:2], turned([2 * G, 0.0, 0.0], "pyro")[:2])
same("the orbits are the planets' and, of a planet, its moons'", [(round(x / G, 2), round(y / G, 2), round(r / G, 2)) for x, y, r in shown.orbits], [(0.0, 0.0, 12.0), (0.0, 0.0, 40.0), (12.0, 0.0, 0.03)])
same("all of it is in the frame", all(place_in(shown.frame, one.at) for one in shown.items), True)
same("with no system said it is told", (look(state(""), None).body, bool(look(state(""), None).note)), ("", True))
same("nor is there one without an atlas", (look(state(places=None), None).body, bool(look(state(places=None), None).note)), ("", True))
old = Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"}, "bodies": BODIES, "places": []})
same("an atlas of before the list has its planets", sorted(one.name for one in look(state(places=Finder(old)), None).items), ["Arial", "Hurston", "microTech"])

# 2. Oneself
near = (13 * G, 1 * G + 5e6, 0.0)
me = look(state(point=(970.0, near)), None)
same("after a showlocation in space, there, by the nearest thing, and how long ago", next((row.mark.name, row.mark.note) for row in me.rows if row.mark.kind == "me"), ("5,000 km from Security Post Kareah", "you, just now"))
same("... and how far everything is, the nearest first", (names(me)[1:3], far(me.rows[1].km)), (["Security Post Kareah", "Arial"], "5,000 km"))
same("a kilometre and a half from the middle of a station one is in it", next(row.mark.name for row in look(state(point=(970.0, (13 * G + 1.5e6 / 1000, 1 * G, 0.0))), None).rows if row.mark.kind == "me"), "Security Post Kareah")
same("far away it is just so", next(row.mark.name for row in look(state(point=(970.0, (-30 * G, -30 * G, 0.0))), None).rows if row.mark.kind == "me"), "in space")
on = look(state(here=Spot("Stanton1", "Hurston", None)), None)
same("on a planet, the planet", (next(row.mark.name for row in on.rows if row.mark.kind == "me"), round(next(row.km for row in on.rows if row.mark.name == "Arial"))), ("Hurston", 30000000 // 1000))
at = look(state(location="Stanton \u203a Security Post Kareah"), None)
same("... which is not told again with no distance to it", names(on, "planet"), ["microTech"])
same("at a station that the telemetry names, there", next(row.mark.name for row in at.rows if row.mark.kind == "me"), "Security Post Kareah")
gate = look(state("nyx", location="Nyx \u203a Pyro Gateway", ids=("NyxSolarSystem", "NyxStar", "RR_JP_NyxPyro")), None)
same("at a gate, as the game calls it", next(row.mark.name for row in gate.rows if row.mark.kind == "me"), "Pyro Gateway")
same("of two with one name, the one of its id", [one.at[0] for one in look(state("nyx", location="Nyx \u203a QV Station", ids=("NyxStar", "QV_2")), None).marks], [-20 * G])
same("... and with the name alone nobody knows which", look(state("nyx", location="Nyx \u203a QV Station"), None).marks, ())
same("nor of a pilot, who is elsewhere", look(state("nyx", pilots=[{"handle": "Ann", "status": "FLYING", "location": "Nyx \u203a QV Station", "spot": None}]), None).elsewhere, ("Ann (QV Station)",))
same("a pilot whose game is in English is found in one that is not", names(look(state("nyx", pilots=[{"handle": "Ann", "status": "FLYING", "location": "Nyx \u203a Station One", "spot": None}]), None), "pilot"), ["Ann"])
leaves = look(state("nyx", location="Nyx \u203a Pyro Gateway", jump=types.SimpleNamespace(origin="Pyro Gateway", to="Nyx I", gone=0.5, spot=Spot("Nyx1", "Nyx I", None))), None)
same("the jump from the gate to the planet, as recorded on 2026-12-25", leaves.jump is not None, True)
same("where nobody knows there is no mark of oneself", [row for row in shown.rows if row.mark.kind == "me"], [])
same("... and no distance", {row.km for row in shown.rows}, {None})

# 3. The jump
going = look(state(jump=types.SimpleNamespace(origin="Security Post Kareah", to="microTech", gone=0.25, spot=Spot("Stanton4", "microTech", None)), point=(1.0, near)), None)
same("the jump under way, from where to where and how much of it", tuple(round(v, 2) for v in going.jump), (13.0, 1.0, 0.0, 40.0, 0.25))
same("... with oneself on it", [round(v / G, 2) for v in next(one.at for one in going.marks if one.kind == "me")[:2]], [9.75, 10.75])
same("... framed", all(place_in(going.frame, at) for at in ((13 * G, 1 * G, 0.0), (0.0, 40 * G, 0.0))), True)
same("a jump from nowhere with a name has no line", look(state(jump=types.SimpleNamespace(origin="", to="microTech", gone=0.25, spot=Spot("Stanton4", "microTech", None))), None).jump, None)

# 4. The others, the contract and the saved
group = [{"handle": "Vexa", "status": "LANDED", "location": "Hurston \u203a Fetch", "spot": Spot("Stanton1", "Fetch", (1.0, 2.0, 3.0))}, {"handle": "Iron", "status": "FLYING", "location": "Stanton \u203a HUR L1", "spot": None},
         {"handle": "Nox", "status": "FLYING", "location": "Nyx \u203a Levski", "spot": Spot("Nyx1", "Levski", None)}, {"handle": "Orca", "status": "FLYING", "location": "Stanton", "spot": None}, {"handle": "Menu", "status": "MENU", "location": "", "spot": None}]
cave = types.SimpleNamespace(ident=3, name="Good asteroid", at=900.0)
full = look(state(point=(970.0, near), pilots=group, goal=Spot("Stanton4", "New Babbage", None), saved=[(cave, (20 * G, 20 * G, 0.0))], back=3), None)
same("the pilots at their planet or station, and who is elsewhere", (names(full, "pilot"), full.elsewhere), (["Vexa", "Iron"], ("Nox (Levski)", "Orca (Stanton)")))
same("the contract's planet, the saved spot", (names(full, "contract"), names(full, "saved")), (["New Babbage"], ["Good asteroid"]))
same("the list begins with what matters: the contract, the way back, the group and oneself", names(full)[:5], ["New Babbage", "Good asteroid", "Vexa", "Iron", "5,000 km from Security Post Kareah"])
from helpers.overlay.system_view import nearest  # noqa: E402
same("the three of the compact layout: those first, and no bases nor arrays before a planet", ([row.mark.name for row in nearest(full.rows, 3)], [row.mark.kind for row in nearest(look(state(point=(970.0, (12.1 * G, 0.1 * G - 1e6, 0.0))), None).rows, 3)]),
     (["New Babbage", "Good asteroid", "Vexa"], ["moon", "planet", "station"]))
same("bases, arrays, clusters and points only when they are near", "Mining Base #1" in names(full), False)

many = [(types.SimpleNamespace(ident=n, name="Spot", at=1.0), (n * G, 5 * G, 0.0)) for n in range(1, 9)]
crowd = look(state(point=(970.0, near), pilots=group[:1], saved=many, back=4), None)
same("many saved spots: the one to go back to, the group and oneself first", [(row.mark.kind) for row in crowd.rows[:3]], ["saved", "pilot", "me"])
same("... and the others the last", [row.mark.kind for row in crowd.rows[-7:]], ["saved"] * 7)
called = types.SimpleNamespace(handle="Vexa", own=False, meet=types.SimpleNamespace(spot=Spot("Stanton4", "New Babbage", None), at=5.0))
meets = look(state(meets=[called]), None)
same("a meeting on a planet of the system is there", [(row.mark.name, row.mark.note) for row in meets.rows if row.mark.kind == "meet"], [("New Babbage", "Meet, says Vexa")])
hand = SystemHand()
S = state(point=(970.0, near), saved=many, back=4)
hand.pick(S, hand.look(S), *place_in(hand.look(S).frame, (7 * G, 5 * G, 0.0)), (48000, 24000))
top = hand.look(S).rows[0]
same("of two with one name, the row is the one that was clicked", (hand.saved(S), round(top.km / 1e6, 2), top.mark.note), (7, round(math.dist(near, (7 * G, 5 * G, 0.0)) / 1e9, 2), "saved spot"))
hand.let_go()
S = state()
for step in range(-4, 5):
    hand.pick(S, hand.look(S), *(a + step / 480 for a in place_in(hand.look(S).frame, (12 * G, 0.0, 0.0))), (480, 240))
    same(f"a click beside a planet does not take a moon that is not drawn ({step})", hand.picked is not None and hand.picked.kind != "moon", True)
same("with no system there is no button without words", all(button.says for button in SystemHand().buttons(state(""), look(state(""), None))), True)

# 5. The hand
hand = SystemHand()
S = state(point=(970.0, near))
first = hand.look(S)
hand.nearer(S, first, True)
closer = hand.look(S)
same("nearer goes to oneself", (closer.frame.span < first.frame.span, [round(v / G, 2) for v in closer.frame[:2]]), (True, [13.0, 1.0]))
hand.hold(closer)
hand.drag(0.5, 0.0)
same("a drag takes it along", round(hand.look(S).frame.x - closer.frame.x), round(-0.5 * closer.frame.span * 2))
hand.drop()
for _ in range(40):
    hand.nearer(S, hand.look(S), True)
same("it has a nearest", hand.look(S).frame.span >= 1e7, True)
for _ in range(60):
    hand.nearer(S, hand.look(S), False)
same("... and a farthest, that is all of it", all(place_in(hand.look(S).frame, one.at) for one in first.items), True)
hand.let_go()
shown = hand.look(S)
hand.pick(S, shown, *place_in(shown.frame, (0.0, 40 * G, 0.0)), (480, 240))
picked = hand.look(S)
same("a click takes the nearest thing: it heads the list, with a ring", (hand.picked.name, picked.rows[0].mark.name, picked.ring is not None), ("microTech", "microTech", True))
same("... and its planet can be opened", (hand.body, {button.name for button in hand.buttons(S, picked)} >= {"map_space", "map_minus", "map_plus"}), ("Stanton4", True))
hand.pick(S, picked, 0.02, 0.02, (480, 240))
same("a click on nothing takes none", (hand.picked, hand.body), (None, ""))
full = state(point=(970.0, near), saved=[(cave, (20 * G, 20 * G, 0.0))])
shown = hand.look(full)
hand.pick(full, shown, *place_in(shown.frame, (20 * G, 20 * G, 0.0)), (480, 240))
same("a saved spot has its two buttons", {button.name: button.says for button in hand.buttons(full, hand.look(full)) if button.name in ("map_back", "map_forget")}, {"map_back": "GO BACK", "map_forget": "FORGET"})
same("... and says which it is", hand.saved(full), 3)
theirs = types.SimpleNamespace(ident=-2, name=cave.name, by="Ana", group=None)
full = state(point=(970.0, near), saved=[(theirs, (20 * G, 20 * G, 0.0))])
full.sharing = True
same("another's has no FORGET but HIDE, and says whose it is", ([button.says for button in hand.buttons(full, hand.look(full)) if button.name in ("map_back", "map_share", "map_forget")],
     [row.mark.note for row in hand.look(full).rows if row.mark.kind == "saved"]), (["GO BACK", "HIDE"], ["shared by Ana"]))
full = state(point=(970.0, near), saved=[(cave, (20 * G, 20 * G, 0.0))])
full.sharing = True
same("one's own can be shared in space too", [button.says for button in hand.buttons(full, hand.look(full)) if button.name == "map_share"], ["SHARE"])
hand.look(state("nyx"))
same("another system, and what was chosen is let go", hand.picked, None)

from helpers.overlay.system_panel import short  # noqa: E402
same("on the map a rest stop of Stanton is said by its code, and the rest whole", [short(name) for name in ("HUR-L4 Melodic Fields Station", "Checkmate", "Pyro Gateway", "MIC L3", "Stanton-Pyro Jump Point")],
     ["HUR-L4", "Checkmate", "Pyro Gateway", "MIC L3", "Stanton-Pyro"])

# 6. The orbits' lines stay in the map
frame = look(state(), None).frame._replace(x=12 * G, y=0.0, span=1 * G)
lines = orbit(0.0, 0.0, 12 * G, frame)
same("of a large circle only what is seen", (len(lines) > 0, all(-1e-6 <= v <= 1 + 1e-6 for line in lines for v in line)), (True, True))
same("... on the circle", max(abs(math.hypot(frame.x + (x - 0.5) * 2 * frame.span, frame.y - (y - 0.5) * frame.span) - 12 * G) for line in lines for x, y in (line[:2], line[2:])) < 0.004 * frame.span, True)

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
