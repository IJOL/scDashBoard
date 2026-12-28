r"""The wings of a group: who may move whom, what goes and when, and what is taken of what comes.

Run from the project root:  .venv\Scripts\python.exe -B tests\test_wings.py

No network: relay/tests are the ones that have it.
"""

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from helpers.core import config_utils  # noqa: E402

_OWN = tempfile.TemporaryDirectory(prefix="scdash-settings-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the settings of whoever runs this

from helpers.realtime.wings import EVERY_S, HELLO_S, PILOTS_MAX, WINGS, Wings  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail!a}]" if detail != "" and not cond else ""))
    if not cond:
        failures.append(name)


class Config(dict):
    def set(self, key, value, save=True):
        self[key] = value


def wings(leads, config=None):
    one = Wings(config if config is not None else Config(), lambda group: leads)
    one.entered("g")
    return one


config = Config()
lead = wings(True, config)
check("nothing to say at first", lead.due(0.0) is None)
check("who created it moves people", lead.put(["Ana", "Bea"], 2) == "" and lead.who == {"Ana": 2, "Bea": 2}, lead.who)
check("it goes at once, whole", lead.due(1.0) == {"type": "wings", "who": {"Ana": 2, "Bea": 2}, "names": [""] * WINGS})
check("and not again until its time", lead.due(1.1) is None and lead.due(1.0 + EVERY_S) is not None)
lead.came(40.0)
check("a moment after somebody comes", lead.due(40.0) is None and lead.due(40.0 + HELLO_S) is not None)
lead.put(["Ana"], 0)
check("to none", lead.who == {"Bea": 2} and lead.due(50.0)["who"] == {"Bea": 2})
for names, wing in ((["Ana"], WINGS + 1), (["Ana"], -1), (["Ana"], True), (["Ana"], "1"), ("Ana", 1), (None, 1)):
    check(f"refused: {names!r} to {wing!r}", lead.put(names, wing) != "" and lead.who == {"Bea": 2})
lead.put([7, "", "  ", "Zoe"], 1)
check("what is no name is left out", lead.who == {"Bea": 2, "Zoe": 1}, lead.who)
lead.hear("Eve", {"who": {"Bea": 4}}, {"Eve"})
check("who leads hears nobody", lead.who["Bea"] == 2)
check("the app started again has them, and says them", (again := wings(True, config)).who == lead.who and again.due(0.0) is not None)
lead.name(2, "Capitales")
check("a wing has a name, which goes with the rest", lead.due(60.0)["names"][1] == "Capitales" and lead.names[1] == "Capitales", lead.names)
lead.name(1, "  a\nvery long name indeed ")
check("one short line of it", lead.names[0] == "a very long na", lead.names)
for wing, name in ((0, "x"), (WINGS + 1, "x"), ("1", "x"), (1, None), (True, "x")):
    check(f"refused: {name!r} for {wing!r}", lead.name(wing, name) != "" and lead.names[0] == "a very long na")
other = Wings(config, lambda group: True)
other.entered("another")
check("the next group has the names, and nobody in them", other.who == {} and other.names == lead.names and other.due(0.0) is not None)
lead.entered("")
check("nor in Everyone, which has none", lead.who == {} and not lead.leads and lead.put(["Ana"], 1) != "")

member = wings(False)
check("a member moves nobody, and says nothing", member.put(["Ana"], 1) != "" and member.due(1e9) is None)
check("... nor names a wing", member.name(1, "x") != "")
member.hear("Ana", {"who": {"Bea": 3}, "names": ["Caza", 7, None]}, {"Ana", "Eve"})
check("and hears who leads", member.who == {"Bea": 3} and member.names == ("Caza", "", "", "", "", ""), member.names)
member.hear("Eve", {"who": {"Bea": 1}}, {"Ana", "Eve"})
check("... and nobody else while they are there", member.who == {"Bea": 3})
member.hear("Eve", {"who": {"Bea": 1}}, {"Eve"})
check("... but another once they have gone", member.who == {"Bea": 1})
for bad in (None, [], "x", 3):
    member.hear("Eve", {"who": bad}, {"Eve"})
check("what is broken changes nothing", member.who == {"Bea": 1})
member.hear("Eve", {"who": {"A\nB": 1, "C": 9, "D": True, "E": None, **{f"p{n}": 1 for n in range(500)}}}, {"Eve"})
check("... and what is odd is left out", member.who.get("A B") == 1 and "C" not in member.who and "D" not in member.who and len(member.who) <= PILOTS_MAX, member.who)

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
