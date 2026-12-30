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
from helpers.atlas.turn import KNOWN, Turn, Turns, on_body  # noqa: E402
from helpers.atlas.way import compass, heading  # noqa: E402
from helpers.core.channels import POINT_CHANNEL  # noqa: E402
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
    turns = Turns()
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
same("... and the line says that it is saved", case.line(), ("Saved: Spot 1", "", "", "note"))
case.clock.now += 6
same("... for some seconds", case.line(), None)
named = Case(turns=turns_of(122.70731))
same("with the turn known, the name says where it is", "\u00b0" in named.save(MARTUCCI).all[0].name, True)

case.spots.go(one.ident)
same("the reading that saved it holds", case.line()[2], "HERE")
case.line(jump=True)
same("no reading that holds: it asks for the key", case.line(), ("Spot 1, Nyx I", "", "type /showlocation", "wait"))
case.config["keys.locate"] = "ctrl+shift+home"
same("... which it names", case.line()[2], "press Ctrl+Shift+Home")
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
same("Locate me: with nothing saved it asks too, and says where one is", (case.asked, case.line()), ([True], ("You: on Nyx I", "", "", "note")))
case.clock.now += 6
same("... for some seconds", case.line(), None)
placed = Case(answer=HUB, turns=turns_of(122.70731))
placed.spots.ask()
same("... by the nearest place where the turn is known", "\u00b0" in placed.settle().line("Nyx1").name, True)
far_off = Case(answer={"at": 1.0, "point": (1.0e9, 1.0e9, 1.0e9)})
far_off.spots.ask()
same("... or that it is in space", far_off.settle().line("").name, "You: in space, where there is no map")
same("the key is for the game alone: pressed in another program it is that program's", case.how, {"fetch": False})
case.spots.ask(patient=True)
case.settle()
same("the overlay's button gives time to let go of Ctrl+Alt", case.how, {"released_s": 10.0})
case.save(MARTUCCI)
case.save(HUB)
case.spots.ask()
case.settle()
same("it chooses none and saves none", (case.spots.chosen, len(case.spots.all)), (None, 2))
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
same("from space, with a spot chosen, it says that it is in space", case.settle().line("").name, "You: in space, where there is no map")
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

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
