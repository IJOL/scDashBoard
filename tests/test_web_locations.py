r"""LOCATIONS, the page of the saved spots (helpers.web.locations), and what it asks of them (helpers.services.saved_spots).

The user of the web panel, 2026-12-31: "necesito la interfaz para verlo en la edge y un sistema de guardado y
seguimiento". The readings are those of 2026-12-27, on Nyx I (test_saved_spots.py).

Run from the project root:  .venv\Scripts\python.exe -B tests\test_web_locations.py
"""

import sys
import tempfile
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.atlas.atlas import VERSION, Atlas  # noqa: E402
from helpers.atlas.spots import Finder, Spot  # noqa: E402
from helpers.atlas.calibration import POOR, Calibration, Measure  # noqa: E402
from known_turns import KNOWN, calibrated  # noqa: E402
from helpers.atlas.turn import day_of, on_body  # noqa: E402
from helpers.core.channels import POINT_CHANNEL  # noqa: E402
from helpers.overlay.whereabouts import Whereabouts  # noqa: E402
from helpers.services.saved_spots import ASKING, SavedSpots  # noqa: E402
from helpers.web.locations import NO_SUCH, MadeUp, do, told  # noqa: E402

failures = []


def same(name, got, wanted):
    ok = got == wanted
    print((("OK   " if ok else "FAIL ") + name + ("" if ok else f"  [{got!r}, not {wanted!r}]")).encode("ascii", "backslashreplace").decode("ascii"))
    if not ok:
        failures.append(name)


NYX = (6469339219.762925, -3794425469.167467, 0.0)
HUB = {"at": 1798385313.959, "point": (6469915591.204, -3794306578.906, 808551.425)}
MARTUCCI = {"at": 1798385897.585, "point": (6469820168.500, -3793949821.840, 736529.665)}


def atlas(places=()):
    return Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"},
                  "bodies": [["Nyx1", "Nyx I", "nyx", 1000.0, 2.48000002, None, "", list(NYX)]], "places": list(places)})


BODY = atlas().bodies["Nyx1"]
AT_HUB, AT_MARTUCCI = (on_body(BODY, KNOWN["Nyx1"], one["point"], one["at"]) for one in (HUB, MARTUCCI))
SOUTH = (AT_HUB[0], AT_HUB[1], -AT_HUB[2])
ATLAS = atlas([["a", "Nam's Hub", "Outpost", "", "Nyx1", *AT_HUB, ""], ["b", "Martucci's", "Outpost", "", "Nyx1", *AT_MARTUCCI, ""],
               ["c", "Far South", "Outpost", "", "Nyx1", *SOUTH, ""], *(["", "Campsite", "Outpost", "", "Nyx1", *AT_HUB, ""] for _ in range(3))])


class Bus:
    def __init__(self):
        self.listeners = []

    def subscribe(self, channel, callback):
        self.listeners.append((channel, callback))
        return channel, callback

    def unsubscribe(self, one):
        self.listeners.remove(one)

    def say(self, reading):
        for channel, callback in list(self.listeners):
            if channel == POINT_CHANNEL:
                callback(types.SimpleNamespace(content=reading))


class Clock:
    now = 1798386000.0

    def __call__(self):
        return self.now


RATE = 360 / (day_of(BODY) * 3600)


def Unknown():  # noqa: N802
    """Nobody has measured this planet, but for what is learnt here."""
    return Calibration()


def know(turns, off=0.0, rough=False):
    """From now on that is all that is known of it: so many degrees off, by hand or as a poor one."""
    turns._mine.clear()
    turns.learn(Measure("Nyx1", "elsewhere", KNOWN["Nyx1"].degrees + off - RATE * 100, KNOWN["Nyx1"].at - 100, POOR if rough else 0.1, not rough, "9"))
    return turns


def made(turns):
    bus, asked, clock, finder = Bus(), [], Clock(), Finder(ATLAS)
    spots = SavedSpots(bus, {"overlay.point": True}, lambda: finder, turns, lambda **how: asked.append(how) or "", clock=clock)
    spots.start()
    return spots, bus, asked, clock


def until(true):
    for _ in range(200):
        if true():
            return True
        time.sleep(.01)
    return False


playing = lambda: ""  # noqa: E731

# --- saving with a finger, and going back
spots, bus, asked, clock = made(calibrated())
same("with nothing saved there is nothing", told(spots), {"note": "", "busy": False, "way": None, "list": [], "ask": None, "on": ""})
same("in a menu the game is not asked", (do(spots, {"do": "save"}, lambda: "not playing"), asked), ("not playing", []))
same("a touch on Save is taken", do(spots, {"do": "save"}, playing), "")
until(lambda: asked)
same("... the game is asked, brought to the front, for no key is held", asked, [{}])
same("... and the page says so", (told(spots)["busy"], told(spots)["note"]), (True, ASKING))
bus.say(MARTUCCI)
until(lambda: not spots.busy)
shown = told(spots)
same("what it answers is saved, and is where one goes back to", ([(one["name"], one["planet"], one["far"], one["chosen"]) for one in shown["list"]], shown["way"]["tone"], shown["note"]),
     ([("Martucci's", "Nyx I", "0 m", True)], "here", "Saved, you go back to it: Martucci's"))
clock.now += 10
bus.say(HUB)
shown = told(spots)
same("from elsewhere: how far, by when it was read, and the heading for the compass", (shown["way"]["tone"], shown["way"]["far"], shown["way"]["since"], shown["way"]["heading"][-1:], shown["list"][0]["far"]), ("way", "154 km", "11 min ago", "\u00b0", "154 km"))
clock.now += 120
same("out of the ship for longer than a minute the figure is an old one, and says so", [(way["lost"], way["heading"], way["turn"]) for way in [told(spots)["way"]]], [(True, "", None)])
same("... its turn is known, so nothing is asked", shown["ask"], None)
same("on another planet", (lambda way: (way["tone"], way["elsewhere"]))(told(spots, Spot("Pyro1", "Pyro I", None))["way"]), ("wait", True))

# --- the list
same("one of the game's own places keeps its name", (do(spots, {"do": "rename", "id": 1, "name": "Mine"}, playing) != "", told(spots)["list"][0]["name"], told(spots)["list"][0]["game"]), (True, "Martucci's", True))
spots.rename(1, "Somewhere")  # as one of the player's own
same("a spot is given a name", told(spots)["list"][0]["game"] or (do(spots, {"do": "rename", "id": 1, "name": "  Good   cave "}, playing), told(spots)["list"][0]["name"]), ("", "Good cave"))
same("one can stop, and go again", [(do(spots, {"do": what, "id": 1}, playing), told(spots)["way"] is None) for what in ("stop", "go")], [("", True), ("", False)])
same("what is not one is refused", [do(spots, {"do": "go", "id": one}, playing) for one in (7, None, "1", True)], [NO_SUCH] * 4)
same("nor is another touch", do(spots, {"do": "sell", "id": 1}, playing) != "", True)
same("and it is forgotten", (do(spots, {"do": "forget", "id": 1}, playing), told(spots)["list"], told(spots)["way"]), ("", [], None))

# --- a planet that nobody has measured
turns = Unknown()
spots, bus, asked, clock = made(turns)
bus.say(MARTUCCI)
do(spots, {"do": "save"}, playing)
until(lambda: not spots.busy)
bus.say(HUB)
shown = told(spots, Spot("Nyx1", "Nam's Hub", None))
same("the distance is right all the same", (shown["way"]["far"], shown["way"]["turn"], shown["way"]["heading"]), ("154 km", None, ""))
same("... and it is asked where one is, among the places as far north, without the kinds of place", shown["ask"], {"planet": "Nyx I", "places": [[0, "Nam's Hub"]], "known": ""})
same("what is no place is refused", [bool(do(spots, {"do": "here", "id": one}, playing)) for one in (None, -1, 99, True)], [True] * 4)
same("nor one far to the south", do(spots, {"do": "here", "id": 2}, playing).startswith("Not there"), True)
where = Whereabouts(turns)
state = types.SimpleNamespace(here=Spot("Nyx1", "Nyx I", None), jump=None, places=Finder(ATLAS), named=False)
where.heard(HUB)
where.place(state)
same("before that the map does not know", state.exact.known, False)
same("the player says it", do(spots, {"do": "here", "id": 0}, playing), "")
same("... as the measured one", abs(turns.of("Nyx1").degrees - KNOWN["Nyx1"].degrees) < .001, True)
shown = told(spots)
know(turns, .2, True)
same("a turn that is roughly known: there is a heading, and the places at hand, to have it exact", (told(spots)["way"]["heading"] != "", told(spots)["ask"]), (True, {"planet": "Nyx I", "places": [[0, "Nam's Hub"]], "known": "rough"}))
know(turns, 40, True)
same("... and with none at hand nothing is asked", told(spots)["ask"], None)
know(turns, .2, True)
do(spots, {"do": "here", "id": 0}, playing)
same("... which it is once the player says it", (abs(turns.of("Nyx1").degrees - KNOWN["Nyx1"].degrees) < .001, turns.of("Nyx1").rough), (True, False))
shown = told(spots)
same("... and from then on there is a heading, and nothing to ask", (shown["way"]["heading"] != "", shown["ask"]), (True, None))
where.place(state)
same("... and the overlay's map knows it at once", state.exact.known, True)

# --- a reading at a place that the game names makes the turn exact by itself
PLACE = ATLAS.places[0]


def stood(turns, reading=HUB, name=PLACE.name, speed=0.0, ago=0.0, foot=False, saving=False):
    """The service once somebody who stands there, by the telemetry's word, has asked for the position."""
    spots, bus, _asked, clock = made(turns)
    vehicle = {} if foot else {"vehicle": {"state": {"flight": {"instruments": {"speed": speed, "heading": 10.0}}}}}
    frame = {"actor": {"state": {"location": {"hierarchy": [{"id": "Nyx1", "display_name": "Nyx I"}, {"id": "", "display_name": name}]}}}, **vehicle}
    for channel, callback in list(bus.listeners):
        if channel != POINT_CHANNEL:
            callback(types.SimpleNamespace(content=frame))
    clock.now += ago
    if saving:
        do(spots, {"do": "save"}, playing)
        until(lambda: not spots.busy)
    bus.say(reading)
    return spots


def off(turns):
    turn = turns.of("Nyx1")
    return None if turn is None else (abs((turn.degrees - KNOWN["Nyx1"].degrees - RATE * (turn.at - KNOWN["Nyx1"].at) + 180) % 360 - 180) < .01, turn.rough)


def roughly(degrees=.2):
    return know(Unknown(), degrees, True)


turns = roughly()
spots = stood(turns)
same("landed there it is better known, and more or less still: one may be at a side of it", (off(turns), told(spots)["note"], told(spots)["ask"]["known"]), ((True, True), "", "rough"))
spots = stood(turns, reading=MARTUCCI, name="Martucci's")
same("... and exact once another place agrees, and it is told", (off(turns), told(spots)["note"]), ((True, False), "Now it is known how Nyx I turns, from Martucci's"))
same("... and one may say that it was another place", told(spots)["ask"], {"planet": "Nyx I", "places": [[1, "Martucci's"]], "known": "taught"})
do(spots, {"do": "here", "id": 1}, playing)
same("... once", told(spots)["ask"], None)
turns = Unknown()
spots = stood(turns, saving=True)
same("saving too", (off(turns), told(spots)["note"], len(told(spots)["list"])), ((True, True), "Saved. Now it is known, more or less, how Nyx I turns, from Nam's Hub", 1))
turns = Unknown()
stood(turns, foot=True)
same("on foot, and where nothing was known", off(turns), (True, True))
for why, how in (("flying", {"speed": 40.0}), ("at a place with no name", {"name": "Nowhere"}), ("with what the telemetry said a while ago", {"ago": 5.0}), ("far north of that place", {"reading": MARTUCCI})):
    turns = roughly()
    stood(turns, **how)
    same(f"not {why}", (off(turns), len(turns._mine)), ((False, True), 1))
turns = know(Unknown(), -22.70731)
spots = stood(turns)
same("where it does not fit with one that was measured, it is said", told(spots)["note"], "How Nyx I turns does not fit any more: make another Locate me at a small place")

# --- the spots of others, and sharing one's own


class Shared:
    said = ""

    def __init__(self):
        self.done = []

    def __getattr__(self, name):
        return lambda what: self.done.append((name, getattr(what, "name", what)))


spots, bus, asked, clock = made(calibrated())
bus.say(HUB)
do(spots, {"do": "save"}, playing)
until(lambda: not spots.busy)
bus.say(HUB)
spots.rename(1, "Mine")
spots.others([{"key": "k", "name": "Water", "body": "Nyx1", "at": MARTUCCI["at"], "point": list(MARTUCCI["point"]), "handle": "Ana"}])
shared, theirs = Shared(), spots.all[-1].ident
same("those of others are in the list, with whose they are and how far", [(one["name"], one["by"], one["group"], one["far"]) for one in told(spots)["list"]], [("Mine", "", None, "0 m"), ("Water", "Ana", None, "154 km")])
same("one's own is shared, named and deleted for the others too", [do(spots, {"do": "share", "id": 1}, playing, shared), do(spots, {"do": "rename", "id": 1, "name": "Cave"}, playing, shared), do(spots, {"do": "forget", "id": 1}, playing, shared), shared.done],
     ["", "", "", [("toggle", 1), ("renamed", 1), ("forgotten", "Cave")]])
same("another's is neither named nor shared", [bool(do(spots, {"do": what, "id": theirs, "name": "x"}, playing, shared)) for what in ("rename", "share")] + [len(shared.done)], [True, True, 3])
same("with nobody to share with it is said", (spots.others([]), bool(do(spots, {"do": "share", "id": 1}, playing)))[1], True)
shared.said = "Shared with everybody"
same("what came of it is told", told(spots, shared=shared)["note"], "Shared with everybody")
spots.others([{"key": "k", "name": "Water", "body": "Nyx1", "at": MARTUCCI["at"], "point": list(MARTUCCI["point"]), "handle": "Ana"}])
do(spots, {"do": "go", "id": theirs}, playing)
same("one goes to it", told(spots)["way"]["name"], "Water")
spots.go_to(0, "Nam's Hub")
same("... from it to a place of the game", (told(spots)["way"]["name"], told(spots)["way"]["id"]), ("Nam's Hub", 0))
do(spots, {"do": "go", "id": theirs}, playing)
same("... and back", (told(spots)["way"]["name"], [one["chosen"] for one in told(spots)["list"]]), ("Water", [True]))
do(spots, {"do": "forget", "id": theirs}, playing, shared)
same("hidden, it goes", (told(spots)["list"], told(spots)["way"]), ([], None))

# --- the places of the game's files
from helpers.web import directory  # noqa: E402

MOONS = Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"},
               "bodies": [["Nyx1", "Nyx I", "nyx", 1000.0, 2.48, None, "", list(NYX)], ["Stanton3", "ArcCorp", "stanton", 800.0, 3.1, None, "", [1.0, 2.0, 3.0]],
                          ["Stanton3b", "Wala", "stanton", 283.0, 6.3, None, "", [4.0, 5.0, 6.0]], ["Pyro5b", "Vatra", "pyro", 365.0, 3.4, None, "", [7.0, 8.0, 9.0]]],
               "places": [["a", "Baijini Point", "Station", "", "Stanton3", 1.0, 900.0, 1.0, ""], ["b", "Area 056", "Outpost", "", "Stanton3b", 116.0, -50.0, 253.0, ""]]})
tree = directory.of(MOONS)
same("by system, and each planet with its moons", [(system["name"], [(planet["name"], [body["name"] for body in planet["bodies"]]) for planet in system["planets"]]) for system in tree["systems"]],
     [("Nyx", [("Nyx I", ["Nyx I"])]), ("Pyro", [("Vatra", ["Vatra"])]), ("Stanton", [("ArcCorp", ["ArcCorp", "Wala"])])])
same("the places by their number, without the stations", [body["places"] for body in tree["systems"][2]["planets"][0]["bodies"]], [[], [[1, "Area 056", "Outpost", "", ""]]])
spot = lambda ident, kind="Outpost": types.SimpleNamespace(id=ident, kind=kind)  # noqa: E731
same("what each one is, by its id", [directory.kind_of(spot(ident)) for ident in ("Stanton4a_DrugLab_RavensRoost", "Stanton1_UGF_HDSFAdlai", "Pyro2_Outpost_col_s_trdpst_otlw_001", "Pyro4_Outpost_col_m_drlct_otpst_occ_002", "Stanton1_Zephyr")],
     ["Drug lab", "Bunker", "Trading post", "Derelict", "Outpost"])
same("... unless the files say it", directory.kind_of(spot("x_DrugLab", "Cave")), "Cave")
same("with no atlas there is nothing", directory.Directory(lambda: None, None).asked({}), {"made": "", "systems": []})
turns = Unknown()
know(turns)
spots, bus, asked, clock = made(turns)
asks = directory.Directory(lambda: Finder(ATLAS), spots)
same("how far they are, of the planet where one is not", (asks.asked({"body": "Nyx1"}), asks.asked({"body": "Pyro1"})), ({"far": {}}, {"far": {}}))
bus.say(HUB)
same("... and of the one where one is", [asks.asked({"body": "Nyx1"})["far"][number] for number in (0, 1)], ["0 m", "154 km"])
same("to one of them", (do(spots, {"do": "to", "id": 1, "name": "Martucci's"}, playing), (lambda way: (way["id"], way["name"], way["planet"], way["far"]))(told(spots)["way"]), told(spots)["list"]), ("", (0, "Martucci's", "Nyx I", "154 km"), []))
bus.say(MARTUCCI)
same("... and there", told(spots)["way"]["tone"], "here")
same("with another name the number is of another list", (do(spots, {"do": "to", "id": 1, "name": "Else"}, playing) != "", do(spots, {"do": "to", "id": 99, "name": "x"}, playing) != "", told(spots)["way"]["name"]), (True, True, "Martucci's"))
do(spots, {"do": "stop"}, playing)
same("and to none", told(spots)["way"], None)
known = Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"}, "bodies": [["Nyx1", "Nyx I", "nyx", 1000.0, 2.48000002, None, "", list(NYX)]],
               "places": [["a", "Nam's Hub", "Outpost", "", "Nyx1", *AT_HUB, ""], ["b", "Martucci's", "Outpost", "", "Nyx1", *AT_MARTUCCI, ""], ["c", "Far South", "Outpost", "", "Nyx1", *SOUTH, ""], ["", "Cave", "Cave", "", "Nyx1", *AT_MARTUCCI, ""]],
               "marks": {"a": ["type", "quantumTravelData"], "b": ["type"], "c": ["quantumTravelData", "hideInStarmap"]}})
same("where one can jump to: the files say it, or nothing", [known.jump(place) for place in known.places], [True, False, False, None])
turns, bus, clock = Unknown(), Bus(), Clock()
know(turns)
spots = SavedSpots(bus, {}, lambda: Finder(known), turns, lambda **how: "", clock=clock)
spots.start()
spots.go_to(1, "Martucci's")
route = told(spots)["way"]["route"]
same("to one with no jump point: the nearest that has one, and how to fly from it", (route["name"], route["far"], route["direct"], len(route["heading"])), ("Nam's Hub", "154 km", False, 4))
bus.say(MARTUCCI)
same("... and not once one is nearer than that", told(spots)["way"]["route"], None)
spots.go_to(0, "Nam's Hub")
same("to one that has it", (lambda route: (route["name"], route["direct"], route["heading"]))(told(spots)["way"]["route"]), ("Nam's Hub", True, ""))
spots, bus, asked, clock = made(turns)
spots.go_to(1, "Martucci's")
same("where the files say nothing there is no route", told(spots)["way"]["route"], None)
spots, bus, asked, clock = made(Unknown())
bus.say(HUB)
do(spots, {"do": "to", "id": 1, "name": "Martucci's"}, playing)
same("where nobody knows how the planet turns there is no distance to it", (told(spots)["way"]["tone"], told(spots)["way"]["far"]), ("wait", ""))
with tempfile.TemporaryDirectory() as folder:
    where = Path(folder) / "spots.json"
    turns, bus = Unknown(), Bus()
    know(turns)
    one = SavedSpots(bus, {}, lambda: Finder(ATLAS), turns, lambda **how: "", file=where)
    one.go_to(1, "Martucci's")
    again = SavedSpots(bus, {}, lambda: Finder(ATLAS), turns, lambda **how: "", file=where)
    same("it is there the next time that the app starts", (again.chosen.name, again.chosen.km == one.chosen.km, again.all), ("Martucci's", True, []))
    again.halt()
    same("... unless one stopped", SavedSpots(bus, {}, lambda: Finder(ATLAS), turns, lambda **how: "", file=where).chosen, None)

# --- one's own name for a spot is not the game's, though some place has it (the review, 2026-12-31)
CAVES = Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"}, "bodies": [["Nyx1", "Nyx I", "nyx", 1000.0, 2.48000002, None, "", list(NYX)]],
               "places": [["a", "Nam's Hub", "Outpost", "", "Nyx1", *AT_HUB, ""], ["c", "Cave", "Cave", "", "Nyx1", *SOUTH, ""], *(["", "Campsite", "Camp", "", "Nyx1", AT_MARTUCCI[0] + n / 10, *AT_MARTUCCI[1:], ""] for n in range(3))]})
bus = Bus()
spots = SavedSpots(bus, {}, lambda: Finder(CAVES), calibrated(), lambda **how: "", clock=Clock())
spots.start()
for reading, name in ((HUB, None), (HUB, "Cave"), (MARTUCCI, "Campsite")):
    spots.save()
    until(lambda: spots.busy)
    bus.say(reading)
    until(lambda: not spots.busy)
    if name:
        spots.rename(spots.all[0].ident, name)
rows = {one["name"]: one["game"] for one in told(spots)["list"]}
same("at a place of the game it is the game's; one called as a place that is elsewhere, or as hundreds are, is one's own", rows, {"Nam's Hub": True, "Cave": False, "Campsite": False})
same("... and can be given another name", [do(spots, {"do": "rename", "id": one["id"], "name": "Mine"}, playing) for one in told(spots)["list"] if not one["game"]], ["", ""])

# --- the made-up ones
now = [100.0]
up = MadeUp(lambda: now[0])
same("three to begin with, and an arrow", (len(up.told()["list"]), up.told()["way"]["tone"]), (3, "way"))
now[0] += 200
same("one gets there", up.told()["way"]["tone"], "here")
same("one more, that is chosen", (up.do({"do": "save"}), [one["id"] for one in up.told()["list"] if one["chosen"]]), ("", [4]))
same("touches as the real ones", [up.do({"do": "rename", "id": 4, "name": "x"}), up.do({"do": "forget", "id": 4}), up.told()["way"], up.do({"do": "go", "id": 4})], ["", "", None, NO_SUCH])
same("the page gets the same of both", (set(up.told()), up.do({"do": "go", "id": 1}), set(up.told()["way"])), (set(told(spots)), "", set(told(spots)["way"])))

print("\nFAILURES: " + str(len(failures)) + ": " + ", ".join(failures) if failures else "\nFAILURES: none")
sys.exit(1 if failures else 0)
