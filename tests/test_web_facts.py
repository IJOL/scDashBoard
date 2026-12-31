r"""What the web panel says of each thing, and when it is amber or red (src/web/facts), worked out in one place.

Run from the project root:  .venv\Scripts\python.exe -B tests\test_web_facts.py

Plan 2026-12-31-web-templates, Task 4. In the Edge that Windows brings. The values are written by hand, from what the pages of v0.2.12 said.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "dev"))

from web_panel import state  # noqa: E402
from web_shots import NOW, Panel, panels  # noqa: E402

failures = []
NONE = "\u2014"


def same(name, got, wanted):
    print(("OK   " if got == wanted else "FAIL ") + name + ("" if got == wanted else f"  [{got!r}, not {wanted!r}]"))
    if got != wanted:
        failures.append(name)


with panels() as desk:
    page = Panel(desk, "phone", "en", "main")
    page.open("ship")
    page.run("(async () => { for (const name of ['figures', 'ship', 'pilot', 'contract', 'words', 'group']) window['f_' + name] = await import(`./files/facts/${name}.js`); })()")

    def of(what, *args):
        """What a function of facts gives: of("ship.hull", {...})."""
        return page.run(f"f_{what}({', '.join(json.dumps(one) for one in args)})")

    def says(what, *args):
        """(all of it, how alarming)"""
        said = of(what, *args)
        return said["text"], said["look"]

    # --- figures
    same("thousands", [of("figures.thousands", one) for one in (0, 999, 1000, 1234567.6)], ["0", "999", "1,000", "1,234,568"])
    same("a clock", [of("figures.clock", one) for one in (0, 59.9, 60, 3599, 3600, 7325)], ["0:00", "0:59", "1:00", "59:59", "1:00:00", "2:02:05"])
    same("a distance", [of("figures.distance", one) for one in (4.6e7, 1.2e9)], ["46,000 km", "1.2 Gm"])
    same("a percentage", [of("figures.percent", one) for one in (None, 0, 86)], [NONE, "0 %", "86 %"])
    same("under two limits, each its own side", [of("figures.under", one, 50, 25) for one in (None, 50, 49, 25, 24, 0)], ["", "", "low", "low", "critical", "critical"])
    same("over them", [of("figures.over", one, 6, 9) for one in (None, 6, 6.1, 9, 9.1)], ["", "", "low", "low", "critical"])

    # --- the ship
    ship = state("ship")["ship"]
    same("the hull, large and whole", of("ship.hull", ship), {"title": "Hull", "value": "86", "unit": "%", "text": "86 %", "look": ""})
    same("... that is not known", of("ship.hull", {**ship, "hull": None}), {"title": "Hull", "value": NONE, "unit": "", "text": NONE, "look": ""})
    high = [({"altitude": 240}, ("240 m", "low")), ({"altitude": 300, "climb": 0}, ("300 m", "")), ({"altitude": 299, "climb": 0}, ("299 m", "low")), ({"altitude": 99, "climb": 0}, ("99 m", "critical")), ({"altitude": 99, "climb": 0, "on": {**ship["on"], "gear": True}}, ("99 m", "low")),
            ({"altitude": 1000, "climb": -101}, ("1,000 m", "low")), ({"altitude": 1000, "climb": -251}, ("1,000 m", "critical")), ({"altitude": 1000, "climb": -100}, ("1,000 m", "")), ({"altitude": 2, "landed": True}, ("2 m", "")), ({"altitude": -3, "landed": True}, ("0 m", "")),
            ({"altitude": 9999.4}, ("9,999 m", "")), ({"altitude": 12340}, ("12.3 km", "")), ({"altitude": None}, (NONE, ""))]
    same("the altitude, and how near the ground is", [says("ship.altitude", {**ship, **one}) for one, _wanted in high], [wanted for _one, wanted in high])
    same("... over the sea", of("ship.altitude", {**ship, "sea": True})["title"], "Over the sea")
    same("up and down", [of("ship.climb", {**ship, **one}) for one in ({}, {"climb": 1284}, {"climb": .9}, {"climb": None}, {"landed": True})], ["Down 6 m/s", "Up 1,284 m/s", "", "", "Landed"])
    jump = {"state": "travelling", "to": "Port Tressler", "eta": 95.0, "left": 1.2e9, "ready": None}
    second = [({}, ("Altitude", "240 m", "Down 6 m/s"), ("Altitude", "240 m", "Down 6 m/s")), ({"jump": jump}, ("Arriving at Port Tressler in", "1:35", "1.2 Gm left"), ("Arrives in", "1:35", "")),
              ({"jump": {**jump, "to": "", "eta": None, "left": None}}, ("Arriving at the destination in", NONE, ""), ("Arrives in", NONE, "")),
              ({"jump": {**jump, "state": "aligning", "eta": None, "ready": 42}}, ("Aligning with Port Tressler", "42 %", ""), ("Arrives in", NONE, "")), ({"altitude": None}, ("Altitude", NONE, "Down 6 m/s"), ("Altitude", NONE, ""))]
    same("what goes under the hull: the first page", [tuple(of("ship.heading", {**ship, **one})[part] for part in ("title", "text", "under")) for one, _a, _b in second], [a for _one, a, _b in second])
    same("... and the others", [tuple(of("ship.height", {**ship, **one})[part] for part in ("title", "text", "under")) for one, _a, _b in second], [b for _one, _a, b in second])
    for name, key, unit, limits in (("hydrogen", "h2", " %", ((20, ""), (19, "low"), (5, "low"), (4, "critical"))), ("quantum", "quantum", " %", ((20, ""), (19, "low"), (4, "critical"))),
                                    ("decoys", "decoys", "", ((9, ""), (8, "low"), (1, "low"), (0, "critical"))), ("noise", "noise", "", ((2, ""), (1, "low"), (0, "low")))):
        same(f"{name}: when it is low", [says(f"ship.{name}", {**ship, key: value}) for value, _look in limits], [(f"{value}{unit}", look) for value, look in limits])
    plates = [("scm", {}, ("Combat", "on")), ("scm", {"mode": "NAV"}, ("Combat", "")), ("nav", {}, ("Travel", "")), ("nav", {"mode": "NAV"}, ("Travel", "on")), ("nav", {"mode": "NAV", "spooling": True}, ("Spooling", "moving")),
              ("lights", {}, ("On", "on")), ("lights", {"on": {**ship["on"], "lights": False}}, ("Off", "")), ("lights", {"on": {**ship["on"], "lights": None}}, (NONE, "")),
              ("gear", {}, ("Up", "")), ("gear", {"on": {**ship["on"], "gear": True}}, ("Down", "on")), ("gear", {"moving": ["gear"], "on": {**ship["on"], "gear": None}}, ("Moving", "moving")), ("gear", {"on": {**ship["on"], "gear": None}}, (NONE, ""))]
    same("what is on, off or on its way", [says(f"ship.{name}", {**ship, **one}) for name, one, _wanted in plates], [wanted for _name, _one, wanted in plates])
    same("the shields: four faces, and none when they are off", [of("ship.faces", state(name)) for name in ("ship", "nav", "foot")], [[100, 86, 41, 0], [], []])

    # --- the pilot
    foot = state("foot")["foot"]
    for name, limits in (("health", ((50, ""), (49, "low"), (25, "low"), (24, "critical"))), ("oxygen", ((50, ""), (49, "low"), (24, "critical"))), ("food", ((16, ""), (15, "low"), (6, "low"), (5, "critical"))), ("drink", ((16, ""), (15, "low"), (5, "critical")))):
        same(f"{name}: when it is low", [says(f"pilot.{name}", {**foot, name: value}) for value, _look in limits], [(f"{value} %", look) for value, look in limits])
    same("heart and cold", (says("pilot.heart", foot), says("pilot.outside", foot)), (("122", ""), ("-38 \u00b0C", "")))
    same("the most health that one can have", [of("pilot.ceiling", {"ceiling": one}) for one in (None, 100, 62)], ["", "", "Max health 62 %"])
    same("zone and crimes, amber and red as on the overlay", [says(f"pilot.{name}", {**foot, **one}) for name, one in (("zone", {}), ("zone", {"armistice": True}), ("zone", {"armistice": None}), ("crimes", {}), ("crimes", {"crimes": 2}), ("crimes", {"crimes": 3}), ("crimes", {"crimes": None}))],
         [("Not safe", ""), ("Armistice", ""), (NONE, ""), ("None", ""), ("Wanted, 2", "low"), ("Wanted, 3", "critical"), (NONE, "")])
    bare, wears = {"on": False, "where": "belt"}, {"on": True, "where": ""}
    same("the air: amber with none, and red with the helmet off", [says("pilot.air", {"breathable": air}, helmet) for air, helmet in ((True, bare), (False, wears), (False, None), (False, bare), (None, bare))],
         [("Breathable", ""), ("No air", "low"), ("No air", "low"), ("No helmet", "critical"), (NONE, "")])
    same("how one is, and one's helmet", ([of("pilot.stance", {**foot, **one}) for one in ({}, {"eva": True}, {"seated": True})], [of("pilot.helmet", one) for one in (None, {"on": True}, {"on": False, "where": "belt"}, {"on": False, "where": ""})]),
         (["On foot", "EVA", "Seated"], ["On or off", "On", "On the belt", "Off"]))

    # --- a contract, and why there is nobody
    mission = state("mission", NOW)["mission"]
    same("a contract: how much is done, and the time that is left", (of("contract.amount", mission), of("contract.amount", {"done": 0, "total": 0}), of("contract.secondsLeft", mission), of("contract.secondsLeft", {**mission, "ends": NOW - 5}), of("contract.secondsLeft", {**mission, "ends": None}), of("contract.secondsLeft", None)), ("1 of 3", "", 2530, 0, None, None))
    same("which objective one is at, whatever its count says", [of("contract.isNow", {"objective": "Neutralize 0/3"}, {"text": text, "state": how}) for text, how in (("Neutralize 1/3", "pending"), ("Neutralize 1/3", "done"), ("Return", "pending"))], [True, False, False])
    same("why there is nobody", [of("words.nobody", state(name)) for name in ("ship", "waiting", "menu")],
         [None, ["Waiting for the game", "Its telemetry is not there yet"], ["Nobody in the game", "A menu, or it is loading"]])

    # --- the group
    group = state("fleet")["group"]
    who = {one["name"]: one for one in group["pilots"]}
    same("what each one is doing", [of("group.doing", who[name]) for name in ("Mirlo", "Yunque", "Nutria", "Garza", "Tejon", "Tortuga")], ["Missile incoming", "Disabled", "EVA", "Gunner", "Seated", "In a jump gate"])
    same("whether they can breathe", [(of("group.breath", who[name]), of("group.breathing", who[name])) for name in ("Mirlo", "Marmota", "Nutria", "Tejon")], [("", ""), ("Oxygen 61 %", "careful"), ("Oxygen 44 %", "bad"), ("", "")])
    same("... an older app does not say how much", (of("group.breath", {**who["Marmota"], "oxygen": None}), of("group.breathing", {**who["Marmota"], "oxygen": None})), ("No air", "careful"))
    same("in a line, that somebody is hurt before that they walk", of("group.brief", who["Marmota"]), "Max health 88 %")
    same("the figures of who is on foot", [(one["title"], one["text"], one["look"]) for one in of("group.body", who["Marmota"])], [("Oxygen", "61 %", "low"), ("Max health", "88 %", "low"), ("Outside", "No air", "")])
    same("... and of who flies, or is down, none", [of("group.body", who[name]) for name in ("Mirlo", "Down")], [[], []])
    same("no shields in NAV nor in a jump: nobody has shot them down", [of("group.faces", who[name]) for name in ("Mirlo", "On", "Cometa", "Yunque")], [[100, 80, 40, 0], [], [], [0, 0, 0, 0]])
    same("a squad's name, and whether it is a word of ours", [(of("group.squad", group, wing), of("group.given", group, wing)) for wing in (0, 1, 3, 4)], [("No squad", ""), ("Fighters", "given"), ("Casa Pepe", "given"), ("Squad 4", "")])
    same("... the made-up group has only words of ours", of("group.given", {**group, "demo": True}, 1), "")
    same("oneself is the first of all", [(one["name"], one["hull"]) for one in of("group.everybody", group, 86)][:2], [("Kestrel", 86), ("Mirlo", 62)])
    same("the squad of somebody by their name", [of("group.wingOf", group, name) for name in ("Kestrel", "On", "Garza")], [1, 2, 0])
    same("a pilot's figures", [says(f"group.{name}", {**who["Mirlo"], **one}) for name, one in (("speed", {"speed": None}), ("boost", {"boost": 35}), ("boost", {"boost": 34}), ("decoys", {"decoys": 9}), ("decoys", {"decoys": 8}), ("decoys", {"decoys": 0}), ("noise", {"noise": 1}), ("health", {"health": 49}), ("health", {"health": 24}))],
         [(NONE, ""), ("35 %", ""), ("34 %", "low"), ("9", ""), ("8", "low"), ("0", "critical"), ("1", "low"), ("49 %", "low"), ("24 %", "critical")])
    same("... by the same limits as one's own", [says("group.decoys", {**who["Mirlo"], "decoys": one})[1] == says("ship.decoys", {**ship, "decoys": one})[1] for one in range(12)], [True] * 12)
    same("the mean of some faces", (of("group.mean", [100, 80, 40, 0]), of("group.mean", [])), (55, None))

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
