r"""The group on the web panel (helpers.web.group): who is there, and whoever is in trouble first.

Run from the repository root:  .venv\Scripts\python.exe -B tests\test_web_group.py

Invented pilots, made with what the real app sends and reads (helpers.realtime.payload).
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

from helpers.realtime.payload import participant_from_envelope  # noqa: E402
from helpers.web.group import PILOTS_MAX, Group, pilots  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail!a}]" if detail != "" and not cond else ""))
    if not cond:
        failures.append(name)


def row(name, status="FLYING", cls="ANVL_Hornet_F7A_Mk2", **more):
    return participant_from_envelope(name, {"status": status, "cls": cls, "shard": "eu-1", "hull": 1.0, "health": 100.0, "location": "Stanton \u203a Port Tressler", **more})


def one(*args, **more):
    return pilots([row(*args, **more)], "eu-1")[0]


fine = one("a", combat={"mode": "NAV"})
check("a ship: its hull, its mode and the last name of the place", (fine["hull"], fine["mode"], fine["place"], fine["trouble"], fine["here"]) == (100, "NAV", "Port Tressler", "", True), fine)
full = one("a", faces=[1, .5, 0, .254], combat={"mode": "SCM", "speed": 212, "boost": .345, "cm": [24, 8], "alarms": [["pwr", "major"], ["thr", "minor"]]})
check("all that is known of a ship", (full["shields"], full["speed"], full["boost"], full["decoys"], full["noise"], full["lights"]) == ([100, 50, 0, 25], 212, 34, 24, 8, [["pwr", True], ["thr", False]]), full)
old = one("a")
check("an app that says less", (old["speed"], old["boost"], old["decoys"], old["lights"]) == (None, None, None, []), old)
board = one("a", cls="DRAK_Cutlass_Black", faces=[1, 1, 1, 1], combat={"mode": "SCM", "hit": 2, "lock": True}, mission=["Bounty Hunt", "Neutralize the target"], crime_stat=2, location="Stanton \u203a Hurston \u203a Lorville",
            spot={"body": "Stanton1", "name": "Lorville", "km": [1000.0, 0.0, 0.0]})
check("what a monitor adds: its class for the drawing, the side that is hit, whether it is targeted, the contract, the crimes and where around", [board[key] for key in ("cls", "hit", "aimed", "mission", "crimes", "around", "there")]
      == ["DRAK_Cutlass_Black", 2, True, ["Bounty Hunt", "Neutralize the target"], 2, "Hurston", True], board)
check("how far, as it is told", pilots([row("a", spot={"body": "Stanton1", "name": "Lorville", "km": [1000.0, 0.0, 0.0]})], "eu-1", far=lambda spot: f"{spot.name}, 70 km")[0]["far"] == "Lorville, 70 km")
gone = one("a", "MENU", mission=["Bounty Hunt", ""], crime_stat=2, spot={"body": "Stanton1", "name": "Lorville", "km": [1000.0, 0.0, 0.0]})
check("at the menu none of it", [gone[key] for key in ("cls", "hit", "aimed", "mission", "crimes", "around", "far", "there")] == ["", None, False, None, 0, "", "", False], gone)
check("being shot at is not said", one("a", "UNDER FIRE")["state"] == "flying" and one("a", "UNDER FIRE")["trouble"] == "")
check("a missile is", one("a", "MISSILE")["trouble"] == "missile")
check("the hull that is low, and critical", (one("a", hull=.49)["trouble"], one("a", hull=.24)["trouble"], one("a", hull=.5)["trouble"]) == ("low", "critical", ""))
walker = one("b", "ON FOOT", "", health=40, combat={"eva": True, "air": False})
check("on foot: the health, EVA and the air, and no hull", (walker["hull"], walker["health"], walker["eva"], walker["air"], walker["trouble"]) == (None, 40, True, False, "low"), walker)
known = [one("b", "ON FOOT", "", health=90, combat={"eva": True, "air": False, "oxygen": oxygen, "ceiling": 90}) for oxygen in (100, 72, 40, 10)]
check("... the oxygen and the most health they can have, and running out of air is trouble", [(p["oxygen"], p["ceiling"], p["trouble"]) for p in known] == [(100, 90, ""), (72, 90, ""), (40, 90, "low"), (10, 90, "critical")], known)
check("... which an older app does not say, nor a ship", [(p["oxygen"], p["ceiling"]) for p in (walker, one("a", combat={"mode": "SCM", "oxygen": 5, "ceiling": 5}))] == [(None, None)] * 2)
check("in somebody's ship: the role", one("b", "SEATED", "", combat={"crew": "Gunner"})["role"] == "Gunner")
check("down has no health", (one("b", "DOWN", "")["health"], one("b", "DOWN", "")["trouble"]) == (0, "critical"))
check("at the menu there are no figures", (one("b", "MENU")["hull"], one("b", "MENU")["health"]) == (None, None))
check("another server, and one that is not known", (one("a", shard="eu-2")["here"], one("a", shard="")["here"]) == (False, None))
order = [p["name"] for p in pilots([row("menu", "MENU"), row("far", "MISSILE", shard="eu-2"), row("zed"), row("Ann"), row("low", hull=.4), row("bad", hull=.1), row("hit", "MISSILE")], "eu-1")]
check("whoever is in trouble first, another server after, the menu last", order == ["hit", "bad", "low", "Ann", "zed", "far", "menu"], order)
check("no more than fit", len(pilots([row(str(n)) for n in range(90)])) == PILOTS_MAX)
broken = pilots([participant_from_envelope(None, {"status": 7, "combat": [], "hull": "x", "health": float("nan"), "location": {}})])
check("what is broken is shown, and travels", len(broken) == 1 and json.dumps(broken, allow_nan=False), broken)

group = Group()
check("off", group.shown(False)["state"] == "off")
check("on, and nothing heard: connecting", group.shown(True)["state"] == "connecting")
group.status({"state": "connected", "group": "Night Ops"})
group.rows([row("a")])
check("connected: its name and its pilots", (group.shown(True, "eu-1")["name"], len(group.shown(True)["pilots"])) == ("Night Ops", 1))
group.status({"state": "shared_config", "result": "ok"})
check("a word about something else changes nothing", len(group.shown(True)["pilots"]) == 1)
group.status({"state": "stale"})
check("the connection lost: nobody is shown with old figures", (group.shown(True)["state"], group.shown(True)["pilots"]) == ("error", []))
check("off: nobody", group.shown(False)["pilots"] == [])

class Wings:
    who, leads, names = {"Zed": 1, "Ann": 2, "Me": 1, "Hit": 2}, True, ("Caza", "")


winged = Group(Wings())
winged.status({"state": "connected", "group": "g", "handle": "Me"})
winged.rows([row("Ann", hull=.1), row("Bob"), row("Zed"), row("Hit", "MISSILE")])
near = Group()
near.rows([row("Ann", spot={"body": "Stanton1", "name": "Lorville", "km": [1000.0, 0.0, 0.0]}), row("Bob", spot={"body": "Stanton1", "name": "Hurston"}), row("Zed")])
check("where to meet: only who is at a place", (near.spot_of("Ann").name, near.spot_of("Bob"), near.spot_of("Zed"), near.spot_of("Nobody")) == ("Lorville", None, None, None))
seen = winged.shown(True, "eu-1")
check("a missile first, one's own wing, the others and who has none", [(p["name"], p["wing"]) for p in seen["pilots"]] == [("Hit", 2), ("Zed", 1), ("Ann", 2), ("Bob", 0)], seen)
check("one's own name and wing, and that one leads", (seen["me"], seen["wing"], seen["leads"], seen["wings"]) == ("Me", 1, True, ["Caza", ""]))


class Bus:
    def subscribe(self, channel, callback):
        return channel


late = Group()
late.listen(Bus(), {"realtime.status": {"state": "connected", "group": "Night Ops"}, "realtime.participants": [row("a")]})
check("a panel that is opened later knows it", (late.shown(True)["state"], len(late.shown(True)["pilots"])) == ("connected", 1))

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
