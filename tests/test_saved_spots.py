r"""The spots that the player saves and the way back to them (helpers.services.saved_spots, helpers.atlas.way).

The user, 2026-12-30: "hacer una utilidad para poder volver al punto marcado". The readings are the
user's own of 2026-12-27, on Nyx I.

Run from the project root:  .venv\Scripts\python.exe -B tests\test_saved_spots.py
"""

import json
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.atlas.atlas import VERSION, Atlas  # noqa: E402
from helpers.atlas.spots import Finder  # noqa: E402
from helpers.atlas.calibration import Calibration, KNOWN  # noqa: E402
from helpers.atlas.turn import Turn, on_body  # noqa: E402
from helpers.atlas.way import compass, heading, step  # noqa: E402
from helpers.core.channels import FRAME_CHANNEL, POINT_CHANNEL  # noqa: E402
from helpers.services import locate  # noqa: E402
from helpers.services.saved_spots import SavedSpots  # noqa: E402

failures = []


def same(name, got, wanted):
    ok = got == wanted
    print((("OK   " if ok else "FAIL ") + name + ("" if ok else f"  [{got!r}, not {wanted!r}]")).encode("ascii", "backslashreplace").decode("ascii"))
    if not ok:
        failures.append(name)


NYX = (6469339219.762925, -3794425469.167467, 0.0)
ATLAS = Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"},
               "bodies": [["Nyx1", "Nyx I", "nyx", 1000.0, 2.48000002, None, "", list(NYX)], ["Pyro5e", "Fuego", "pyro", 465.67, None, None, "", [42364517620.414696, -7328409974.584119, 0.0]],
                          ["Pyro1", "Pyro I", "pyro", 411.7, 2.42000008, None, "", [1.7e9, -8.0e9, 0.0]]],
               "places": []})
HUB = {"at": 1798385313.959, "point": (6469915591.204, -3794306578.906, 808551.425)}
MARTUCCI = {"at": 1798385897.585, "point": (6469820168.500, -3793949821.840, 736529.665)}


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


def turns_of(degrees=None):
    turns = Calibration()
    turns.of = lambda body: Turn(degrees, 1798385313.959) if degrees is not None else None
    return turns


class Case:
    def __init__(self, file=None, answer=None, why="", turns=None, places=ATLAS, config=None):
        self.bus, self.clock, self.asked, self.answer, self.why = Bus(), Clock(), [], answer, why
        self.config = config or {}
        self.spots = SavedSpots(self.bus, self.config, places=lambda: Finder(places) if places is not None else None,
                                turns=turns or turns_of(), locate=self.locate, file=file, clock=self.clock)
        self.spots.start()

    def locate(self, **how):
        self.asked.append(threading.current_thread() is not threading.main_thread())
        self.how = how
        if self.answer is not None:
            self.bus.say(self.answer)
        return self.why

    def fly(self, heading, speed, seconds, climb=0.0, each=0.05, **more):
        """Frames of a ship, as the game sends them."""
        for _ in range(round(seconds / each)):
            self.clock.now += each
            dials = {"heading": heading, "speed": speed, "vertical_speed_indicator": climb}
            for channel, callback in list(self.bus.listeners):
                if channel == FRAME_CHANNEL:
                    callback(types.SimpleNamespace(content={"vehicle": {"state": {"flight": {"instruments": dials}}}, **more}))
        return self

    def settle(self):
        end = time.monotonic() + 3
        while self.spots.busy and time.monotonic() < end:
            time.sleep(0.002)
        return self.spots

    def save(self, reading=None):
        self.answer = reading or self.answer
        self.spots.save()
        return self.settle()

    def at(self, reading):
        self.bus.say(reading)
        return self

    def line(self, body="Nyx1", jump=False):
        found = self.spots.line(body, jump)
        return None if found is None else (found.name, found.middle, found.right, found.tone)


# 1. The way: heading, from north
same("north, east, south and west", [round(heading((1000, 0, 0), there), 3) for there in ((900, 0, 100), (900, 100, 0), (900, 0, -100), (900, -100, 0))], [0.0, 90.0, 180.0, 270.0])
same("over longitude 0 it takes the short way", [round(heading((999, -10, 0), (999, 10, 0))), round(heading((999, 10, 0), (999, -10, 0)))], [90, 270])
same("at the spot itself there is a heading too, and no error", 0 <= heading((1000, 0, 0), (1000, 0, 0)) < 360, True)

# The game's compass does not count from the pole. The user flew 3.9 km straight over Fuego on 2026-12-30 with 299 on
# the HUD, and 299.1 in the telemetry, between these two readings: from the north it was 212.
LEG = [(1798656021.176, (-3780112576.474, -42826920260.277, -378066.214)), (1798656040.368, (-3780110529.12, -42826923053.045, -379855.278))]
fuego = ATLAS.bodies["Pyro5e"]
begin, end = (on_body(fuego, KNOWN["Pyro5e"], point, at) for at, point in LEG)
same("from the north the user flew to 212", round(heading(begin, end)), 212)
same("... and the game's compass said 299: so does ours, to two degrees", abs(compass(begin, end) - 299.1) < 2, True)
hub, site = (on_body(ATLAS.bodies["Nyx1"], KNOWN["Nyx1"], one["point"], one["at"]) for one in (HUB, MARTUCCI))
same("Nam's Hub to Martucci's, from the north", round(heading(hub, site), 1), 133.5)

# 2. Saving, and the way back
for degrees, says in ((None, ""), (122.70731, f"HEADING {round(compass(hub, site)):03d}\u00b0")):
    case = Case(turns=turns_of(degrees))
    case.save(MARTUCCI)
    case.spots.go(case.spots.all[0].ident)
    same(f"Nam's Hub to Martucci's, as flown on 2026-12-27, as the compass has it when the turn is known, and else only how far ({degrees})", case.at(HUB).line()[1:], (says, "154 km \u00b7 11 min ago", "way"))
case = Case()
same("nothing is saved at first, and there is no line", (case.spots.all, case.line()), ([], None))
case.save(MARTUCCI)
one = case.spots.all[0]
same("the key asks the game, off the window's thread, and keeps the reading", (case.asked, one.point, one.at, one.body, one.planet), ([True], MARTUCCI["point"], MARTUCCI["at"], "Nyx1", "Nyx I"))
same("with the turn unknown it has a number", one.name, "Spot 1")
same("... and the line says that it is saved", case.line(), ("Saved, you go back to it: Spot 1", "", "", "note"))
case.clock.now += 6
same("... for some seconds, and then the way to it", case.line()[2:], ("HERE", "here"))
named = Case(turns=turns_of(122.70731))
same("with the turn known, the name says where it is", "\u00b0" in named.save(MARTUCCI).all[0].name, True)

case.spots.go(one.ident)
same("the reading that saved it holds", case.line()[2], "HERE")
case.line(jump=True)
same("no reading that holds: it asks for the key", case.line(), ("Spot 1, Nyx I", "", "type /showlocation", "wait"))
case.config["keys.locate"] = "alt+shift+home"
same("... which it names", case.line()[2], "press Alt+Shift+Home")
case.at(HUB)
case.clock.now = HUB["at"] + 43
same("how far, and how old", case.line(), ("Spot 1", "", "154 km \u00b7 40 s ago", "way"))
case.clock.now = HUB["at"] + 150
same("... in minutes when it is older", case.line()[2], "154 km \u00b7 2 min ago")
same("the reading holds while one flies over that planet, and in orbit where the game names none", (case.line("Nyx1")[3], case.line("")[3]), ("way", "way"))
case.line(jump=True)
same("a jump takes that reading away", case.line()[3], "wait")
same("on another planet", case.line("Pyro1"), ("Spot 1", "", "is on Nyx I", "wait"))
near = {"at": MARTUCCI["at"], "point": (MARTUCCI["point"][0] + 50, *MARTUCCI["point"][1:])}
case.clock.now = near["at"]
same("less than 100 m away", case.at(near).line()[1:], ("", "HERE", "here"))
case.spots.halt()
same("stopped, there is no line", case.line(), None)

# 3. The key that asks again
case = Case(answer=HUB)
case.spots.ask()
case.settle()
same("Locate me: with nothing saved it asks too, and says where one is", (case.asked, case.line()), ([True], ("You are on Nyx I", "", "", "note")))
case.clock.now += 6
same("... for some seconds", case.line(), None)
placed = Case(answer=HUB, turns=turns_of(122.70731))
placed.spots.ask()
same("... by the nearest place where the turn is known", "\u00b0" in placed.settle().line("Nyx1").name, True)
far_off = Case(answer={"at": 1.0, "point": (1.0e9, 1.0e9, 1.0e9)})
far_off.spots.ask()
same("... or that it is in space", far_off.settle().line("").name, "You are in space, far from everything")
same("the key is for the game alone: pressed in another program it is that program's", case.how, {"fetch": False})
case.spots.ask(patient=True)
case.settle()
case.spots.ask(patient=True)
case.settle()
same("the overlay's button gives time to let go of Alt+Shift", case.how, {"released_s": 10.0})
case.clock.now += 6
case.save(MARTUCCI)
case.save(HUB)
case.spots.ask()
case.settle()
same("it saves none, and the one to go back to is the last that was saved", (case.spots.chosen.ident, len(case.spots.all)), (2, 2))
case.spots.go(1)
case.spots.ask()
case.settle()
same("with one chosen, what it says is the way", case.line()[3], "way")

# 4. When the game does not say it
case = Case(why="the game is not open")
case.save()
same("why it was not written", (case.spots.all, case.line()), ([], ("the game is not open", "", "", "note")))
case.bus.say(MARTUCCI)
same("typed by hand, it is saved all the same", len(case.spots.all), 1)
case.bus.say(HUB)
same("... once", len(case.spots.all), 1)
case = Case(why="the game is not open")
case.save()
case.clock.now += 31
case.bus.say(MARTUCCI)
same("... and not half a minute later", case.spots.all, [])
case = Case(config={"overlay.point": False}, answer=MARTUCCI)
button = Case(answer=HUB)
button.spots.save(patient=True)
same("the overlay's SAVE gives that time too, and saves", (len(button.settle().all), button.how), (1, {"released_s": 10.0}))
both = Case(answer=HUB)
both.spots.ask()
both.settle()
both.clock.now += 3
both.spots.save()
both.settle()
same("where one is, and saved at once: that same answer, for the game is not asked twice in three seconds", (len(both.spots.all), len(both.asked), both.line()[0]), (1, 1, "Saved, you go back to it: Spot 1"))
both.clock.now += 3
both.spots.save()
both.settle()
same("... saved again, it is asked again", (len(both.spots.all), len(both.asked)), (2, 2))
late = Case(answer=HUB)
late.spots.ask()
late.settle()
late.clock.now += 20
late.spots.save()
late.settle()
same("... as it is when that answer is old", len(late.asked), 2)
same("switched off in SETTINGS it asks nothing", (case.save().all, case.asked, case.line()[0]), ([], [], "Off in SETTINGS: Find me with /showlocation"))
case = Case()
case.spots.answer_s = 0.05
same("no answer from the chat", (case.save().all, case.line()[0]), ([], "No answer: type /showlocation"))

case = Case(why=locate.NOT_IN_FRONT)
case.save()
same("pressed in another program it says nothing", case.line(), None)
case.bus.say(MARTUCCI)
same("... and saves nothing later", case.spots.all, [])
case = Case(answer={"at": 5.0, "point": (1.0e9, 1.0e9, 1.0e9)})
case.spots._spots = Case().save(MARTUCCI).all
case.spots.go(1)
case.spots.ask()
same("from space, with a spot chosen, it says that it is in space", case.settle().line("").name, "You are in space, far from everything")
case = Case()
gate = threading.Event()
case.spots._locate = lambda **how: (gate.wait(2), case.bus.say(MARTUCCI), "")[2]
case.spots.ask()
case.spots.save()
gate.set()
same("the key that saves, pressed while the game is being asked, saves that answer", len(case.settle().all), 1)

# 5. Where it cannot be
space = {"at": 1.0, "point": (1.0e9, 1.0e9, 1.0e9)}
same("in space", (Case().save(space).all, Case(answer=space).save().line("").name), ([], "Not saved: only on a planet or a moon"))
case = Case(answer={"at": 1798654409.486, "point": (-3780114613.035898, -42826919628.018745, -376545.407766)})
same("on Fuego, which does not turn", [spot.planet for spot in case.save().all], ["Fuego"])
case.spots.go(1)
case.at({"at": 1798654409.486 + 5000, "point": (-3780114613.035898, -42826919628.018745, -376545.407766)})
same("... an hour later it is where it was", case.line("Pyro5e")[2], "HERE")
case = Case(answer=MARTUCCI, places=None)
same("with no atlas", (case.save().all, case.line("")[0]), ([], "Not saved: the game's places are not read yet"))
case = Case()
case.save(MARTUCCI)
case.spots.go(1)
case.at(HUB)
case.bus.say({**MARTUCCI, "_replay": True})
case.bus.say({"point": None, "_replay": True})
case.clock.now += 6
same("a reading of a capture does not move the way back", case.line()[2].split(" \u00b7")[0], "154 km")
case.answer, case.spots.answer_s = {**HUB, "_replay": True}, 0.05
case.save()
same("... nor is it saved", len(case.spots.all), 1)

# 6. Kept, renamed and forgotten
with tempfile.TemporaryDirectory() as folder:
    file = Path(folder) / "atlas" / "spots.json"
    case = Case(file=file)
    case.save(MARTUCCI)
    case.save(HUB)
    case.spots.rename(1, "  Good\n cave  ")
    case.spots.go(1)
    again = Case(file=file).spots
    same("they are there the next time, the newest first", [(spot.ident, spot.name, spot.point) for spot in again.all], [(2, "Spot 2", HUB["point"]), (1, "Good cave", MARTUCCI["point"])])
    same("... and the one that was chosen", again.chosen and again.chosen.name, "Good cave")
    case.spots.rename(1, "   ")
    same("an empty name leaves the one it had", case.spots.all[1].name, "Good cave")
    case.spots.rename(1, "x" * 200)
    same("a name has an end", len(case.spots.all[1].name), 60)
    case.spots.forget(1)
    same("forgotten, nobody goes back to it", ([spot.ident for spot in case.spots.all], case.spots.chosen), ([2], None))
    case.spots.go(77)
    case.spots.forget(77)
    case.spots.rename(77, "x")
    same("one that is not there does no harm", (len(case.spots.all), case.spots.chosen), (1, None))
    case.save(MARTUCCI)
    same("a new one takes no number of another", sorted(spot.ident for spot in case.spots.all), [2, 3])
    file.write_text('{"spots": [{"name": "half', encoding="utf-8")
    broken = Case(file=file)
    same("a broken file: none, and the app goes on", broken.spots.all, [])
    broken.save(HUB)
    same("... and it is put aside, not written over", [one.read_text(encoding="utf-8")[:9] for one in file.parent.glob("spots.json.broken")], ['{"spots":'])
    data = json.loads(file.read_text(encoding="utf-8"))
    data["spots"] += [{"name": 3}, "x", {**data["spots"][0], "ident": 9, "point": [1, 2]}]
    file.write_text(json.dumps(data), encoding="utf-8")
    same("one that is wrong in it does not take the rest with it", len(Case(file=file).spots.all), 1)
    same("... and the file as it was is kept aside", "Spot" in file.with_name("spots.json.broken").read_text(encoding="utf-8"), True)
    for odd in ([1], {}, "x", True, 77):
        file.write_text(json.dumps({"chosen": odd, "spots": data["spots"][:1]}), encoding="utf-8")
        same(f"a choice that is none ({odd!r}) stops nothing", (len(Case(file=file).spots.all), Case(file=file).spots.chosen), (1, None))
    file.unlink()
    file.mkdir()
    lost = Case(file=file, answer=MARTUCCI)
    same("when it cannot be written, it says so", lost.save().line().name, "Saved until the app closes: Spot 1")

# 7. For the map
case = Case()
case.save(MARTUCCI)
same("with the turn unknown it has no place on the map", case.spots.marks(ATLAS), ())
case = Case(turns=turns_of(122.70731))
case.save(MARTUCCI)
(saved, spot), = case.spots.marks(ATLAS)
same("with it known, it has", (saved.ident, spot.body, spot.name == saved.name, round(spot.km[2], 3)), (1, "Nyx1", True, 736.530))
case.spots.stop()
same("stopped, it listens to nothing", case.bus.listeners, [])

# 8. The arrow, and the distance that goes by itself (the user, 2026-12-30: "vaya coñazo de usabilidad")
same("a step by the compass goes where the compass says", [round(compass(begin, step(begin, degrees, 5.0)), 1) for degrees in (0.0, 90.0, 299.1)], [0.0, 90.0, 299.1])


def over_fuego():
    case = Case(turns=Calibration())
    case.clock.now = LEG[0][0]
    case.save({"at": LEG[0][0], "point": LEG[0][1]})
    case.spots._note = ""  # it is told for five seconds, over the way
    return case


case = over_fuego()
same("saving a spot makes it the one to go back to", case.spots.chosen.ident, 1)
case.fly(299.1, 3.89 / 19.2 * 1000, 19.2)
line = case.line("Pyro5e")
ident, there = case.spots._body, case.spots._km
from helpers.atlas.spots import Spot, surface_km  # noqa: E402
off = surface_km(ATLAS, Spot("Pyro5e", "", there), Spot("Pyro5e", "", end))
same("the leg that the user flew, by the heading and the speed alone, ends less than 100 m from where the game had them", off < 0.1, True)
same("... with the spot behind, and how far", (abs(case.spots.line("Pyro5e").turn) > 176, line[1:]), (True, ("180\u00b0", "~3.9 km", "way")))
case.fly(119.0, 0.0, 0.1)
same("turned to it, straight on", (abs(case.spots.line("Pyro5e").turn) <= 2, case.line("Pyro5e")[1]), (True, ""))
case.fly(80.0, 0.0, 0.1)
same("it is at the right", (36 <= case.spots.line("Pyro5e").turn <= 42, case.line("Pyro5e")[1]), (True, f"{case.spots.line('Pyro5e').turn}\u00b0"))
case.fly(160.0, 0.0, 0.1)
same("... or at the left", -44 <= case.spots.line("Pyro5e").turn <= -38, True)
case.fly(119.0, 200.0, 18.0)
same("near it there is no arrow, that would only spin", (case.spots.line("Pyro5e").turn, case.line("Pyro5e")[1]), (None, ""))
case.fly(119.0, 200.0, 1.4)
same("and at it, it says so", case.line("Pyro5e")[2], "HERE")

case = over_fuego().fly(0.0, 200.0, 10.0, climb=200.0)
same("straight up one goes nowhere over the ground", case.line("Pyro5e")[2], "HERE")
case = over_fuego().fly(0.0, 500.0, 10.0, _replay=True)
same("the flight of a capture is not one's own", case.line("Pyro5e")[2], "HERE")
case = over_fuego().fly(0.0, 1000.0, 41.0)
same("after a long way by itself it asks for a reading", case.line("Pyro5e")[2].startswith("~41 km \u00b7 "), True)
for callback in [callback for channel, callback in case.bus.listeners if channel == FRAME_CHANNEL]:
    callback(types.SimpleNamespace(content={"actor": {}}))
same("out of the ship there is no nose: the heading, for the compass", case.line("Pyro5e")[1].startswith("HEADING "), True)
case = over_fuego()
case.clock.now += 600
case.fly(0.0, 100.0, 0.1)
same("after ten minutes without a frame nobody knows where one is: how old it is, no arrow and no HERE", case.line("Pyro5e")[1:], ("", "0 m \u00b7 10 min ago", "way"))
case.bus.say({"at": case.clock.now, "point": LEG[1][1]})
case.fly(119.0, 0.0, 0.1)
same("... until it is asked again", (case.line("Pyro5e")[2], case.spots.line("Pyro5e").turn), ("3.9 km", 0))
case = over_fuego().fly(0.0, 0.0, 1.0)
for _ in range(1300):
    case.clock.now += 0.05
    for channel, callback in list(case.bus.listeners):
        if channel == FRAME_CHANNEL:
            callback(types.SimpleNamespace(content={"actor": {}}))
case.fly(0.0, 0.0, 0.1)
same("nor after a minute out of one's ship: it may have been in another", case.line("Pyro5e")[1:], ("", "0 m \u00b7 1 min ago", "way"))
unknown = Case()
unknown.clock.now = HUB["at"]
unknown.save(HUB)
unknown.spots.go(1)
same("just saved where the turn is not known, one is there", unknown.line()[2], "HERE")
unknown.fly(68.0, 1000.0, 51.0)
same("... and not once one has flown away", unknown.line()[1:], ("", "0 m \u00b7 50 s ago", "way"))

# the turn is learnt, or put right, on the way
for first in (None, 82.70731):
    turns = turns_of(first)
    case = Case(turns=turns)
    case.clock.now = HUB["at"]
    case.save(MARTUCCI)
    case.at(HUB).fly(60.0, 0.0, 0.1)
    turns.of = lambda body: KNOWN["Nyx1"]
    right = Case(turns=turns_of(122.70731))
    right.clock.now = HUB["at"]
    right.save(MARTUCCI)
    right.at(HUB).fly(60.0, 0.0, 0.1)
    for one in (case, right):
        one.spots.go(1)
    same(f"a turn that is put right after the reading ({first}): the same arrow and the same distance", case.spots.line("Nyx1")[1:], right.spots.line("Nyx1")[1:])
turns = turns_of(82.70731)
case, right = Case(turns=turns), Case(turns=turns_of(122.70731))
for one in (case, right):
    one.clock.now = HUB["at"]
    one.save(MARTUCCI)
    one.at(HUB).fly(60.0, 0.0, 0.1)
turns.of = lambda body: KNOWN["Nyx1"]
for one in (case, right):
    one.spots.go(1)
    one.fly(100.0, 500.0, 20.0)
same("... and with what is flown after it", case.spots.line("Nyx1")[1:], right.spots.line("Nyx1")[1:])

for odd in ("NaN", "Infinity", 3.4028235e38, float("nan"), True, [1]):
    case = over_fuego().fly(119.0, 0.0, 0.1)
    for dials in ({"heading": odd, "speed": 100.0}, {"heading": 119.0, "speed": odd}, {"heading": 119.0, "speed": 100.0, "vertical_speed_indicator": odd}):
        case.fly(dials["heading"], dials["speed"], 0.1, climb=dials.get("vertical_speed_indicator", 0.0))
    same(f"a figure that is none ({odd!r}) neither breaks it nor takes one away", case.line("Pyro5e")[2], "HERE")
case = over_fuego()
for _ in range(100):
    case.clock.now += 0.05
    for channel, callback in list(case.bus.listeners):
        if channel == FRAME_CHANNEL:
            callback(types.SimpleNamespace(content={"vehicle": {"state": {"flight": {"instruments": {"speed": 1000.0}}}}}))
same("a heading of 0 is not sent by the game, and is one", (round(surface_km(ATLAS, Spot("Pyro5e", "", case.spots._km), Spot("Pyro5e", "", step(begin, 0.0, 4.95))), 1), case.spots.line("Pyro5e").turn is not None), (0.0, True))
case.fly(0.0, 100.0, 0.1)
for channel, callback in list(case.bus.listeners):
    if channel == FRAME_CHANNEL:
        callback(types.SimpleNamespace(content={"vehicle": {"state": {"quantum_travel": {"state": "QUANTUM_TRAVEL_STATE_TRAVELING"}, "flight": {"instruments": {"speed": 1.0}}}}}))
same("a jump is seen with the overlay closed too", case.line("Pyro5e")[3], "wait")
case = over_fuego()
case.line("Pyro5e", jump=True)
case.fly(0.0, 100.0, 1.0)
same("nor is there a way after a jump, until one is located", case.line("Pyro5e")[3], "wait")

# 9. In space (the user, 2026-12-30: the map of the system, with spots saved there)
STATION = {"at": 1000.0, "point": (3.0e10, 1.0e10, 0.0)}
SPACE = Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"}, "places": [], "ships": {}, "drawings": {},
               "bodies": [["Nyx1", "Nyx I", "nyx", 1000.0, 2.48000002, None, "", list(NYX)]], "space": [["", "The Hub", "station", "nyx", 3.0e10, 1.0e10, 4.0e6, ""]]})


def in_system(case, name="NyxSolarSystem"):
    case.clock.now += 0.05
    for channel, callback in list(case.bus.listeners):
        if channel == FRAME_CHANNEL:
            callback(types.SimpleNamespace(content={"actor": {"state": {"location": {"hierarchy": [{"id": name, "display_name": "x"}]}}}}))
    return case


hangar = in_system(Case(places=SPACE, answer={"at": 1000.0, "point": (3.0e10 - 740.0, 1.0e10 - 1070.0, 4.0e6 - 1090.0)}))
hangar.spots.ask()
same("in the hangar of a station one is at it, though its middle is 1.7 km away", hangar.settle().line("").name, "You are at The Hub")
case = in_system(Case(places=SPACE))
case.clock.now = 1000.0
same("in space a spot is saved with its system, by the nearest thing with a name", [(spot.name, spot.body, spot.planet) for spot in case.save(STATION).all], [("4,000 km from The Hub", "nyx", "Nyx system")])
case.spots.go(1)
same("... and one is there", case.line("")[2], "HERE")
case.at({"at": 1010.0, "point": (3.0e10, 1.0e10 - 2.5e9, 0.0)})
same("from another place of the system, how far, and no arrow", (case.line("")[1:], case.spots.line("").turn), (("", "2.5 M km \u00b7 now", "way"), None))
same("from a planet of it too", case.line("Nyx1")[2], "2.5 M km \u00b7 now")
same("it is for the map of its system alone", (len(case.spots.in_space("nyx")), case.spots.in_space("pyro"), case.spots.marks(SPACE)), (1, (), ()))
in_system(case, "PyroSolarSystem")
same("in another system the same figures are another place", case.line("")[1:], ("", "is in the Nyx system", "wait"))
far_off = in_system(Case(places=SPACE))
same("far from everything it has a number", [spot.name for spot in far_off.save({"at": 1.0, "point": (-3.0e10, 1.0e10, 0.0)}).all], ["Spot 1"])
far_off.spots.halt()
far_off.clock.now += 6
far_off.spots._locate = lambda **how: (far_off.bus.say(STATION), "")[1]
far_off.spots.ask()
same("Locate me in space says what is near", far_off.settle().line("").name, "You are 4,000 km from The Hub")
with tempfile.TemporaryDirectory() as folder:
    kept = in_system(Case(places=SPACE, file=Path(folder) / "spots.json"))
    kept.save(STATION)
    same("... and they are there the next time", [spot.body for spot in Case(places=SPACE, file=Path(folder) / "spots.json").spots.all], ["nyx"])

# 10. The spots of others, beside one's own (the shared spots' design, 2026-12-31)
WATER = {"key": "k1", "name": "Water", "body": "Nyx1", "planet": "Nyx I", "at": MARTUCCI["at"], "point": list(MARTUCCI["point"]), "handle": "Ana"}
with tempfile.TemporaryDirectory() as folder:
    file = Path(folder) / "spots.json"
    case = Case(file=file, turns=turns_of(122.70731))
    case.save(HUB)
    case.spots.others([WATER])
    own, other = case.spots.all
    same("the spot of another comes after one's own", (own.ident, own.by, other.name, other.by, other.key, other.ident < 0), (1, "", "Water", "Ana", "k1", True))
    same("... and is on the map", [saved.ident for saved, _where in case.spots.marks(ATLAS)], [1, other.ident])
    same("it is found by its number", (case.spots.find(other.ident), case.spots.find(1), case.spots.find(99)), (other, own, None))
    case.at(HUB).spots.go(other.ident)
    case.clock.now += 6
    same("one goes back to it as to one's own", (case.spots.chosen, case.line()[0], case.line()[2].startswith("154 km")), (other, "Water", True))
    old = json.loads(file.read_text(encoding="utf-8"))
    same("v0.2.10 finds one's own in the file, and no chosen that it has not", ([spot["ident"] for spot in old["spots"]], old["chosen"]), ([1], None))
    case.spots.others([{**WATER, "name": "Water 2"}])
    same("a new name is seen, with the same number", (case.spots.all[-1].name, case.spots.all[-1].ident, case.spots.chosen.name), ("Water 2", other.ident, "Water 2"))
    case.spots.others([])
    same("taken away meanwhile, it goes from the list and not from the line", (len(case.spots.all), case.spots.chosen.name), (1, "Water 2"))
    again = Case(file=file, turns=turns_of(122.70731))
    same("... nor after starting again", (again.spots.chosen.name, again.spots.chosen.by, len(again.spots.all)), ("Water 2", "Ana", 1))
    again.spots.others([WATER])
    same("... and it is the same one when it is there", again.spots.chosen, again.spots.all[-1])
    again.spots.go(1)
    same("another one takes its place", (again.spots.chosen.ident, json.loads(file.read_text(encoding="utf-8"))["followed"]), (1, None))
    again.spots.go(again.spots.all[-1].ident)
    again.spots.halt()
    same("STOP ends it", (again.spots.chosen, Case(file=file).spots.chosen), (None, None))
    number = again.spots.all[-1].ident
    again.spots.rename(number, "Mine")
    same("another's is not renamed", again.spots.all[-1].name, "Water")
    again.spots.go(number)
    again.spots.forget(number)
    same("FORGET hides it, and ends the way to it", (len(again.spots.all), again.spots.chosen), (1, None))
    again.spots.others([WATER, {**WATER, "key": "k2"}])
    same("... for good", [spot.key for spot in again.spots.all[1:]], ["k2"])
    again = Case(file=file)
    again.spots.others([WATER])
    same("... and after starting again", len(again.spots.all), 1)

    again.spots.shared(1, "mine", "g1")
    same("one's own that is shared knows where", (again.spots.find(1).key, again.spots.find(1).group), ("mine", "g1"))
    same("... and after starting again", (Case(file=file).spots.find(1).key, Case(file=file).spots.find(1).group), ("mine", "g1"))
    again.spots.unshared(1)
    same("... and no more, with its key for another time", (again.spots.find(1).key, again.spots.find(1).group), ("mine", None))
    file.write_text(json.dumps({"chosen": 1, "spots": [{"ident": 1, "name": "Old", "body": "Nyx1", "planet": "Nyx I", "at": 5.0, "point": [1.0, 2.0, 3.0]}]}), encoding="utf-8")
    same("a file of v0.2.10 is read whole", [(spot.name, spot.group, spot.by, spot.game) for spot in Case(file=file).spots.all] + [Case(file=file).spots.chosen.ident], [("Old", None, "", False), 1])
    for odd in ({"followed": 7}, {"followed": {"name": "x"}}, {"hidden": 7}, {"hidden": [7, None, "k"]}):
        file.write_text(json.dumps({"chosen": 1, "spots": [], **odd}), encoding="utf-8")
        same(f"an odd {list(odd)[0]} in the file breaks nothing", (Case(file=file).spots.all, Case(file=file).spots.chosen), ([], None))

case = Case(turns=turns_of(122.70731))
good = {**WATER, "key": "good"}
for wrong in ({"at": "x"}, {"at": None}, {"at": float("nan")}, {"at": True}, {"point": [1, 2]}, {"point": "abc"}, {"point": [1, 2, float("inf")]}, {"point": [1e30, 0, 0]}, {"point": None}, {"body": "Mars"}, {"body": 7},
              {"key": ""}, {"key": 7}, {"key": "x" * 100}, {"name": 7}, {"name": " "}, {"at": 10 ** 400}, {"at": 9e10}):
    case.spots.others([{**WATER, **wrong}, good])
    same(f"a row with {str(wrong)[:30]} is left out, and the next is not", [spot.key for spot in case.spots.all], ["good"])
for rows in (None, 7, {"a": 1}, [None, 7, "x", good]):
    case.spots.others(rows)
    same(f"of {str(rows)[:20]} it takes what there is", len(case.spots.all), 1 if isinstance(rows, list) else 0)
case.spots.others([{**WATER, "name": "a\nb\t c\u202e" + "x" * 10000, "handle": "A\nna" + "y" * 500, "planet": "Fake" * 900}])
spot = case.spots.all[0]
same("long and odd words are cut to one line", (len(spot.name) <= 60, spot.name.startswith("a b c"), "\n" in spot.by, len(spot.by) <= 60, spot.planet), (True, True, False, True, "Nyx I"))
case.spots.others([{**WATER, "handle": None}])
same("with no name of who it says so", case.spots.all[0].by, "Unknown")
case.spots.others([{**WATER, "key": f"k{n}"} for n in range(300)] + [WATER])
same("200 at most", len(case.spots.all), 200)
case.spots.others([WATER, WATER])
same("one that comes twice is one", len(case.spots.all), 1)
for n in range(600):
    case.spots.others([{**WATER, "key": f"h{n}"}])
    case.spots.forget(case.spots.all[0].ident)
same("what is hidden is not kept for ever", len(case.spots.hidden) <= 500, True)
case.spots.others([{**WATER, "key": "h599"}])
same("... the last of them are", case.spots.all, [])
with tempfile.TemporaryDirectory() as folder:
    file = Path(folder) / "spots.json"
    lost = Case(file=file)
    lost.save(HUB)
    lost.spots.shared(1, "k", None)
    lost.spots.forget(1)
    same("one's own that the server may have is remembered until it is taken away", (lost.spots.gone, Case(file=file).spots.gone), ({"k"}, {"k"}))
    lost.spots.done("k")
    same("... and then no more", (lost.spots.gone, Case(file=file).spots.gone), (set(), set()))
for ahead in (60.0, -3600.0):
    # this PC's clock is wrong: a spot of v0.2.10 has its time, and the readings have the game's now
    slow = Case(turns=turns_of(122.70731))
    slow.clock.now = HUB["at"] + ahead
    slow.save({"at": HUB["at"] + ahead, "point": HUB["point"]})
    slow.at({"at": HUB["at"], "point": HUB["point"], "heard": HUB["at"] + ahead, "game": True})
    slow.clock.now += 6
    same(f"with a clock that is {ahead:.0f} s off, a spot of before is where it was", slow.line()[2].split(" ")[0], "HERE")
    (_saved, where), = slow.spots.marks(ATLAS)
    right = on_body(ATLAS.bodies["Nyx1"], Turn(122.70731, 1798385313.959), HUB["point"], HUB["at"])
    same("... on the map too", all(abs(a - b) < 0.001 for a, b in zip(where.km, right)), True)
case.clock.now = HUB["at"]
case.save({**HUB, "game": True})
same("a spot knows that its time is the game's", (case.spots.all[0].game, Case().save(HUB).all[0].game), (True, False))
case = in_system(Case(places=SPACE))
case.spots.others([{**WATER, "body": "nyx", "planet": "Nyx system", "point": [3.0e10, 1.0e10, 0.0]}, {**WATER, "key": "k2", "body": "sol", "planet": "Sol system"}])
same("another's in space is for the map of its system", [spot.by for spot, _at in case.spots.in_space("nyx")] + [len(case.spots.all)], ["Ana", 1])
case = Case(places=None)
case.spots.others([WATER])
same("before the game's places are read, they wait", len(case.spots.all), 0)
case.spots._places = lambda: Finder(ATLAS)
same("... and are there when they are", len(case.spots.all), 1)

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
