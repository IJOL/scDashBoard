r"""The made-up group of the web panel (helpers.web.demo): it lives, it is like the real one, and it never
covers a real ship nor touches the real group.

Run from the repository root:  .venv\Scripts\python.exe -B tests\test_web_demo.py
"""

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "dev"))

from helpers.web.demo import PILOTS, Demo  # noqa: E402
from helpers.web.panel import WebPanel  # noqa: E402
from web_panel import STATES  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail!a}]" if detail != "" and not cond else ""))
    if not cond:
        failures.append(name)


now = [100.0]
demo = Demo("Me", lambda: now[0], random.Random(5))
first = demo.group()
check("everybody is there, and one leads", len(first["pilots"]) == len(PILOTS) and first["leads"] and first["me"] == "Me" and first["wing"] == 1)
check("from the start: a missile, no shields, twenty per cent, somebody down", {"missile", "disabled", "down", "quantum", "seated", "foot"} <= {p["state"] for p in first["pilots"]}
      and any(p["hull"] == 20 for p in first["pilots"]) and any(p["hull"] and p["shields"] == [0] * 4 for p in first["pilots"]))
check("its ship has what the page reads", set(STATES["ship"]["ship"]) == set(demo.state()["ship"]), set(STATES["ship"]["ship"]) ^ set(demo.state()["ship"]))
seen, changes, last, warned = set(), 0, None, set()
for _ in range(2400):
    now[0] += 0.5
    group, state = demo.group(), demo.state()
    json.dumps([group, state], allow_nan=False)
    warned.add(state["warning"]["name"])
    was, last = last, [(p["name"], p["state"]) for p in group["pilots"]]
    changes += was is not None and was != last
    seen |= {p["state"] for p in group["pilots"]}
check("in twenty minutes everything happens", {"flying", "missile", "disabled", "down", "landed", "quantum", "seated", "foot", "loading"} <= seen, seen)
check("and something each few seconds", changes > 200, changes)
check("the warnings too", warned == {"", "targeted", "locked", "missile"}, warned)
demo.press("v_power_set_shields_off")
demo.press("v_master_mode_set_nav")
demo.press("v_toggle_all_doors")
ship = demo.state()["ship"]
check("the buttons of the made-up ship", (ship["on"]["shields"], ship["mode"], ship["on"]["doors"]) == (False, "NAV", True), ship)


class Config(dict):
    def set(self, key, value, save=True):
        self[key] = value


class Wings:
    who, leads, names, calls = {}, True, ("Mine",), []

    def put(self, *what):
        self.calls.append(what)
        return ""

    name = put


pressed = []
panel = WebPanel(None, Config({"web.actions": True}), lambda name: (pressed.append(name), ("OK", ""))[1], folder=ROOT, clock=lambda: now[0], wings=Wings())
check("off at first", json.loads(panel.look())["group"]["demo"] is False)
panel._wing({"demo": True})
look = json.loads(panel.look())
check("it has what the page reads, and each pilot too", set(look) == set(STATES["ship"]) and set(look["group"]["pilots"][0]) == set(STATES["group"]["group"]["pilots"][0]),
      [set(look) ^ set(STATES["ship"]), set(look["group"]["pilots"][0]) ^ set(STATES["group"]["group"]["pilots"][0])])
check("on: a ship too, with nobody in the game", look["where"] == "ship" and look["group"]["demo"] is True)
panel._planet.heard({"game": {"state": "GAME_STATE_IN_GAME"}})
real, shown = panel._planet.shown, look["map"]
check("... and a map, as the real one is told", shown and set(shown) == set(real) and all(set(row) == {"kind", "name", "note", "at", "far"} for row in shown["rows"])
      and {row["name"] for row in shown["rows"] if row["kind"] == "pilot"} <= {p["name"] for p in look["group"]["pilots"]}, shown)
panel._wing({"who": ["Vexa"], "wing": 3})
panel._wing({"wing": 3, "name": "Alfa"})
moved = json.loads(panel.look())["group"]
check("one moves and names there, and the real group hears nothing", next(p["wing"] for p in moved["pilots"] if p["name"] == "Vexa") == 3 and moved["wings"][2] == "Alfa" and not Wings.calls)
panel._set_mode({"mode": "pvp"})
panel._say({"text": "hello", "group": look["group"]["name"]})
there = next(p["name"] for p in look["group"]["pilots"] if p["there"])
panel._meet({"who": there})
now[0] += .1
talked = json.loads(panel.look())
check("its mode, its talk and its meeting are its own: the overlay's and the real group's stay", (talked["mode"], talked["talk"][-1]["text"], talked["talk"][-1]["own"], bool(talked["meet"])) == ("pvp", "hello", True, True)
      and "overlay.mode" not in panel._config and [row["kind"] for row in talked["map"]["rows"]].count("meet") == 1, talked["talk"][-1:])
panel._press("v_lights_off")
check("nor does the game", not pressed and json.loads(panel.look())["ship"]["on"]["lights"] is False)
frame = {"game": {"state": "GAME_STATE_IN_GAME"}, "vehicle": {"state": {"name": "Arrow", "class_name": "ANVL_Arrow", "health": .5}}}
panel._state.heard(frame)
real = json.loads(panel.look())
check("with the player in the game the ship is the real one", (real["ship"]["name"], real["ship"]["hull"], real["warning"]["name"]) == ("Arrow", 50, "") and real["group"]["demo"], real["ship"])
panel._press("v_lights_off")
check("... and so are its buttons", pressed == ["v_lights_off"], pressed)
panel._wing({"demo": False})
panel._wing({"who": ["Ana"], "wing": 1})
check("off again: the real group", json.loads(panel.look())["group"]["demo"] is False and Wings.calls == [(["Ana"], 1)], Wings.calls)

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
