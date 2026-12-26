r"""Tests for where each pilot is, as the overlay writes it: "Nyx > People's Service Station
Alpha" from the outside in. The column is narrow, and what matters is its end: when the
two names do not fit, the inner one goes alone (2026-12-26: "Nyx > People's Servi..." said
which system a pilot was in, and not where).

Run from the project root:  .venv\Scripts\python.exe tests\test_overlay_where.py

The canvas is the real one with every word written down. No window is shown, and nothing is
read of the player's own settings.
"""

import copy
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.core import config_utils  # noqa: E402

_OWN = tempfile.TemporaryDirectory(prefix="scdash-settings-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the player's own settings

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:900])
    if not cond:
        failures.append(name)


def finish():
    print()
    if failures:
        print(ascii(f"FAILURES: {len(failures)}: " + ", ".join(failures)).strip("'\""))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


import wx  # noqa: E402,F401

from overlay_fakes import pilot  # noqa: E402

from helpers.overlay.canvas import GdipCanvas  # noqa: E402
from helpers.overlay.panel import BITMAP_H, CCOL_LOCATION, CCOL_TAGS, COL_LOCATION, COL_TAGS, W, compact_panel, panel  # noqa: E402
from helpers.overlay.state import Tracker  # noqa: E402

INTO = " \u203a "
FULL, COMPACT = ("full", panel, COL_LOCATION, COL_TAGS), ("compact", compact_panel, CCOL_LOCATION, CCOL_TAGS)
FRAME = {
    "header": {"sequence": "1"},
    "game": {"state": "GAME_STATE_IN_GAME", "debug": {"shard_id": "pub_euw1b_13459838_230"}},
    "actor": {"vitals": {"health": {"current": 100.0}}, "state": {"player_name": "Me"}},
}


class Drawn:
    """A real canvas that writes down every word: (left, baseline, words, size, weight, width)."""

    def __init__(self, draw, S):
        self.canvas = GdipCanvas(W, BITMAP_H)
        self.texts = []
        self.canvas.begin()
        draw(self, S)
        self.canvas.end()

    def text(self, x, y, s, size, color, align="l", weight=400, **more):
        width = self.canvas.text_width(s, size, weight)
        self.texts.append((x - (width if align == "r" else width / 2 if align == "c" else 0), y, s, size, weight, width))
        self.canvas.text(x, y, s, size, color, align, weight, **more)

    def __getattr__(self, name):
        return getattr(self.canvas, name)


def state(places=(), frame=FRAME, **own):
    tracker = Tracker()
    tracker.set_participants([dict(pilot(number), location=place) for number, place in enumerate(places)])
    S = tracker.update(copy.deepcopy(frame), 10.0)
    for name, value in own.items():
        setattr(S, name, value)
    return S


def written(layout, places):
    """What each pilot's row says in its column of places, from the top one down: [(words, width)]."""
    _name, draw, (left, _width), _tags = layout
    found = [(y, s, width) for x, y, s, _size, _weight, width in Drawn(draw, state(places)).texts if abs(x - left) < 0.5]
    rows = [(s, width) for _y, s, width in sorted(found)]
    return rows[-len(places):]


# 1. The pilots -------------------------------------------------------------------------------

def pilots():
    whole = f"Stanton{INTO}Port Tressler"
    station = f"Nyx{INTO}People's Service Station Alpha"
    for layout in (FULL, COMPACT):
        name, _draw, (left, room), tags = layout
        (short, _w), (one, _w1), (none, _w2) = written(layout, [f"Nyx{INTO}Levski", "Stanton", ""])
        check(f"{name}: a place that fits is whole", (short, one, none) == (f"Nyx{INTO}Levski", "Stanton", "-"), (short, one, none))
        ((far, width),) = written(layout, [station])
        check(f"{name}: one that does not leaves the outer name out, and says where the pilot is", far.startswith("People's Serv")
              and "Nyx" not in far and "\u203a" not in far, far)
        check(f"{name}: ... inside its column, as far as it goes", width <= room and left + width <= tags, (width, room))
        ((alone, width),) = written(layout, ["A Place With A Name Of Its Own That Never Ends"])
        check(f"{name}: one name alone ends in dots, as it did", alone.startswith("A Place With") and alone.endswith("...") and width <= room, (alone, width))
        ((deep, _w),) = written(layout, [f"Stanton{INTO}Hurston{INTO}A Moon With A Long Name{INTO}Lorville"])
        check(f"{name}: of several names, the last one", deep == "Lorville", deep)
        ((odd, width),) = written(layout, ["N" * 60 + INTO + "M" * 60])
        check(f"{name}: two names that are too long: the last one, cut", odd.startswith("MMM") and odd.endswith("...") and width <= room, (odd, width))
    ((full, _w),), ((half, _w1),) = written(FULL, [whole]), written(COMPACT, [whole])
    check("the same place whole in the full layout, and its end in the compact one", (full, half) == (whole, "Port Tressler"), (full, half))


# 2. Mine -------------------------------------------------------------------------------------

def mine():
    station = f"Nyx{INTO}People's Service Station Alpha"

    def own(draw, **more):
        S = state(location=station, shard="pub_euw1b_13459838_230", **more)
        return next(s for x, _y, s, size, weight, _w in Drawn(draw, S).texts if x == 25 and size == 12 and weight == 600)

    check("my own place is whole when there is room, in both layouts", own(panel) == own(compact_panel) == station, (own(panel), own(compact_panel)))
    tight = own(compact_panel, armistice=True, crime_stat=3, replay=True, replay_paused=True)
    check("... and with all the tags beside it, where I am", tight.startswith("People's Serv") and "Nyx" not in tight, tight)

    # Whatever the game calls a place, the tags and the shard stay where one reads them.
    for name, draw in (("full", panel), ("compact", compact_panel)):
        close = []
        for length in range(4, 130, 3):
            for tags in ({}, {"armistice": True, "crime_stat": 3}):
                S = state(location="n" * length, shard="pub_euw1b_13459838_230", **tags)
                texts = Drawn(draw, S).texts
                line = next(y for x, y, _s, size, weight, _w in texts if x == 25 and size == 12 and weight == 600)
                row = sorted((x, x + width) for x, y, _s, _size, _weight, width in texts if y == line)
                close += [(length, len(tags), round(after - before, 1)) for (_left, before), (after, _right) in zip(row, row[1:]) if after - before < 7.5]
        check(f"{name}: however long it is, my own place leaves room for the tags and the shard", close == [], close[:4])


section("the pilots", pilots)
section("mine", mine)
finish()
