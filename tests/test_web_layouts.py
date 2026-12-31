r"""MY PANEL (helpers.web.layouts and src/web/pages/layouts.js): what is kept, and the ones that it begins with.

Run from the repository root:  .venv\Scripts\python.exe -B tests\test_web_layouts.py
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.web.layouts import DEVICES_MAX, KEY, LAYOUT, PAGES, PLACE, layouts  # noqa: E402
from helpers.web.server import MAX_BODY  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail!a}]" if detail != "" and not cond else ""))
    if not cond:
        failures.append(name)


class Config(dict):
    writes = 0

    def set(self, key, value, save=True):
        self[key] = value
        self.writes += 1


config = Config()
one = {"device": "touch", "place": "bar-ship", "pieces": "hull,0,0,2,2;key10,4,0,1,1"}
check("nothing at first, and nothing is written for asking", layouts(config, {"device": "touch"}) == {"layouts": {}} and config.writes == 0)
check("kept", layouts(config, one) == {"layouts": {"bar-ship": one["pieces"]}} and layouts(config, {"device": "touch"})["layouts"] == {"bar-ship": one["pieces"]})
check("each device has its own", layouts(config, {"device": "phone"}) == {"layouts": {}})
check("an empty one is one", layouts(config, {**one, "place": "bar-foot", "pieces": ""})["layouts"]["bar-foot"] == "")
check("back to the first one", "bar-ship" not in layouts(config, {**one, "pieces": None})["layouts"])
check("the page that it has open is kept beside them", layouts(config, {"device": "touch", "page": "own"})["layouts"] == {"bar-foot": "", "page": "own"} and layouts(config, {"device": "touch"})["layouts"]["page"] == "own")
before = dict(config[KEY])
for bad in ({"device": "touch", "page": "settings"}, {"device": "touch", "page": ["own"]}, {"device": "../x", "page": "own"}, {"device": "../x"}, {"device": 7}, {**one, "place": "round-ship"}, {**one, "pieces": "hull,0,0,2"}, {**one, "pieces": "<b>,0,0,1,1"}, {**one, "pieces": 7}, {**one, "pieces": "hull,0,0,2,2;" * 80}):
    layouts(config, bad)
check("what is not one changes nothing", config[KEY] == before)
for number in range(40):
    layouts(config, {**one, "device": f"d{number}"})
check("the oldest devices go", len(config[KEY]) == DEVICES_MAX and "d39" in config[KEY] and "touch" not in config[KEY], len(config[KEY]))
config[KEY] = ["broken"]
check("a broken setting is none", layouts(config, one)["layouts"] == {"bar-ship": one["pieces"]})

frame = (ROOT / "src" / "web" / "parts" / "frame.js").read_text(encoding="utf-8")
check("the pages that are remembered are the same here and in the browser", tuple(re.findall(r'"(\w+)"', re.search(r"REMEMBERED = \[(.*?)\]", frame)[1])) == PAGES, PAGES)
js, pieces, panel = ((ROOT / "src" / "web" / name).read_text(encoding="utf-8") for name in ("pages/layouts.js", "parts/pieces.js", "parts/key.js"))
grid = {name: (int(columns), int(rows)) for name, columns, rows in re.findall(r"(desk|bar|wide|tall): \[(\d+), (\d+)\]", js)}
first = dict(re.findall(r'"((?:desk|bar|wide|tall)-(?:ship|foot)(?:-alone)?)": "([^"]*)"', js))
known = set(re.findall(r"^  (\w+): piece\(", pieces, re.M))
check("a big screen's pieces have names that a layout takes", all(re.fullmatch(r"[a-z]{1,12}", name) for name in known), known)
ship_keys = len(re.findall(r'^  \["', panel[panel.index("const SHIP_KEYS"):panel.index("const gesture")], re.M))
check("one to begin with for each place", len(first) == 10 and all(PLACE.fullmatch(name.removesuffix("-alone")) and LAYOUT.fullmatch(text) for name, text in first.items()), list(first))
for name, text in first.items():
    columns, rows = grid[name.split("-")[0]]
    taken, wrong = set(), []
    for piece in text.split(";"):
        kind, *at = piece.split(",")
        x, y, w, h = map(int, at)
        cells = {(a, b) for a in range(x, x + w) for b in range(y, y + h)}
        number = re.fullmatch(r"key(\d+)", kind)
        if cells & taken or x + w > columns or y + h > rows or (int(number[1]) >= ship_keys if number else not kind.startswith("foot") and kind not in known):
            wrong.append(piece)
        taken |= cells
    check(f"{name}: every piece is one, inside, and over no other", not wrong and len({p.split(',')[0] for p in text.split(';')}) == text.count(";") + 1, wrong)
    if name.startswith("desk"):
        check(f"{name}: no hole is left in it", len(taken) == columns * rows, columns * rows - len(taken))
    check(f"{name}: it fits in what the server reads", len(text) + 120 < MAX_BODY, len(text))

for side in ("ship", "foot"):  # a finger that goes to a button finds it, whether somebody has just joined or not
    keys = [{piece for piece in first[f"desk-{side}{alone}"].split(";") if re.match(r"(key|foot)\d", piece)} for alone in ("", "-alone")]
    check(f"desk-{side}: with company or without, the buttons are in the same place", keys[0] == keys[1] and len(keys[0]) >= 18, keys[0] ^ keys[1])

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
