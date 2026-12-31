r"""The tool that says whether the web panel looks and answers as before (tools/dev/web_shots.py).

Run from the project root:  .venv\Scripts\python.exe -B tests\test_web_shots.py

Plan 2026-12-31-web-templates, Task 1. What compares two folders, with made-up pictures; no browser.
"""

import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "dev"))

import web_shots  # noqa: E402
from helpers.atlas.drawings import _file  # noqa: E402
from web_panel import ANSWERS, MOODS, STATES, answer, drawing, state  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else ""))
    if not cond:
        failures.append(name)


WIDE, HIGH = 40, 30


def picture(*marks, wide=WIDE, high=HIGH, level=6):
    """A dark PNG with a red pixel at each of `marks`."""
    lines = bytearray()
    for y in range(high):
        lines += b"\0" + b"".join(b"\xff\x20\x20" if (x, y) in marks else b"\x0b\x0c\x0e" for x in range(wide))
    return _file(wide, high, 2, lines, level)


FACTS = {"texts": "Hull\n86 %\nLocations", "buttons": [["Gear", 10, 20, 30, 30]], "fields": [], "sent": [["press", {"action": "v_lights_on"}]], "note": 0, "wrong": []}
where = Path(tempfile.mkdtemp(prefix="scdash-shots-"))
try:
    def album(folder, **changes):
        """Two pictures, `main` and `group`; `changes` are the facts of `group`, or its `picture`, or `names` to have others."""
        made = web_shots.Album(where / folder)
        shown = changes.pop("picture", picture((5, 5)))
        for name in changes.pop("names", ("tall en main ship", "tall en group fleet")):
            mine = name.endswith("fleet")
            made.add(name, shown if mine else picture(), {**FACTS, **(changes if mine else {})})
        made.save()
        return where / folder

    before = album("before")
    check("a folder is as itself", web_shots.compare(before, before) == [], web_shots.compare(before, before))
    check("... and as another with the same", web_shots.compare(before, album("same")) == [])
    check("... also when the file is another and the pixels are the same", web_shots.compare(before, album("packed", picture=picture((5, 5), level=1))) == [])
    check("... and no picture of where is left", not (where / "same" / "differ").exists())

    said = web_shots.compare(before, album("pixel", picture=picture((5, 5), (31, 12))))
    check("one pixel that changes is told, with its place", len(said) == 1 and "tall en group fleet" in said[0] and "1 pixel" in said[0] and "31,12" in said[0], said)
    shown = list((where / "pixel" / "differ").glob("*.png"))
    check("... and there is a picture of where", len(shown) == 1 and shown[0].stat().st_size > 100, shown)
    said = web_shots.compare(before, album("size", picture=picture(wide=41)))
    check("another size too", len(said) == 1 and "40x30" in said[0] and "41x30" in said[0], said)

    said = web_shots.compare(before, album("text", texts="Hull\n85 %\nLocations"))
    check("a text that changes, and which", len(said) == 1 and "86 %" in said[0] and "85 %" in said[0] and "Locations" not in said[0], said)
    said = web_shots.compare(before, album("silent", sent=[]))
    check("something that is not sent any more", len(said) == 1 and "sent" in said[0] and "v_lights_on" in said[0], said)
    said = web_shots.compare(before, album("place", buttons=[["Gear", 10, 21, 30, 30]]))
    check("a button that is in another place, though it is not seen", len(said) == 1 and "buttons" in said[0], said)
    said = web_shots.compare(before, album("wrong", wrong=["TypeError: x is not a function"]))
    check("a fault of the page", len(said) == 1 and "TypeError" in said[0], said)

    said = web_shots.compare(before, album("fewer", names=("tall en main ship",)))
    check("a picture that is missing", len(said) == 1 and "tall en group fleet" in said[0] and "missing" in said[0], said)
    said = web_shots.compare(before, album("more", names=("tall en main ship", "tall en group fleet", "tall es group fleet")))
    check("one that is new", len(said) == 1 and "tall es group fleet" in said[0] and "new" in said[0], said)

    check("asked by hand, it ends with 0 when all is as before", web_shots.main(["compare", str(before), str(where / "same")]) == 0)
    check("... and with 1 when it is not", web_shots.main(["compare", str(before), str(where / "pixel")]) == 1)
finally:
    shutil.rmtree(where, ignore_errors=True)

# --- the made-up states and answers that it goes through
asked = {name for _page, name, _shapes in web_shots.LOOKS} | {first for _shapes, _page, first, *_ in web_shots.JOURNEYS}
asked |= {step[1:] for _shapes, _page, _first, steps, *_ in web_shots.JOURNEYS for step in steps if step.startswith(">")}
check("each state that it goes through is there", asked <= set(STATES), asked - set(STATES))
fleet = state("fleet")["group"]
check("sixteen pilots, in squads and in none", len(fleet["pilots"]) == 16 and {one["wing"] for one in fleet["pilots"]} >= {0, 1, 2, 3}, len(fleet["pilots"]))
kinds = {one["state"] for one in fleet["pilots"]}
check("... doing all that one can be doing", kinds == {"flying", "missile", "disabled", "down", "landed", "quantum", "tunnel", "seated", "foot", "menu", "loading"}, kinds)
check("one figure alone changes in the state that comes after", sum(state("ship")["ship"][key] != state("ship-later")["ship"][key] for key in state("ship")["ship"]) == 1)
check("the PC answers all that the page asks", set(ANSWERS) == {"press", "wing", "say", "meet", "mode", "locate", "spots", "groups", "places", "layout", "mouse"}, set(ANSWERS))
check("... well", answer("press", {"action": "x"}, "well") == (200, {"status": "OK", "message": ""}) and answer("spots", {"do": "ask"}, "well") == (200, {"why": ""}))
check("... or saying why not", answer("spots", {"do": "ask"}, "refuses")[1]["why"] != "" and answer("press", {"action": "x"}, "refuses")[1]["status"] != "OK")
check("... or in each way in which it goes wrong", {mood: answer("say", {}, mood)[0] for mood in MOODS if mood not in ("well", "arranged", "refuses")} == {"off": 403, "faulty": 500, "out": 401, "gone": None}, {mood: answer("say", {}, mood)[0] for mood in MOODS})
check("a drawing for what the page asks of the game, each its own", len({drawing("icon", name)[0] for name in ("power", "gear", "body/head", "body/torso")}) == 4 and drawing("ship", "drak_cutlass")[1] == "image/svg+xml")

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
