r"""My own checks for the pilot on foot (review item 334): the cases the
arbiter (tests/test_on_foot.py) leaves out — the person kept frame over frame,
the figures that do not fit going smaller, the compact second line, the chips
that fit before the pulse, the mission's end kept while the contract is
revision-gated, the thin line at x 388 and the heart before the pulse.

Run from the project root:  .venv\Scripts\python.exe tests\agent_on_foot.py
"""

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
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:900])
    if not cond:
        failures.append(name)


def finish():
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


def section(name, body):
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


from helpers.overlay.canvas import GdipCanvas  # noqa: E402
from helpers.overlay.panel import (  # noqa: E402
    DIM, HMAX, RED, W, Changes, compact_panel, panel, time_left,
)
from helpers.overlay.state import MissionCache, Person, Tracker, figure, money, read_person  # noqa: E402

FULL = {
    "health": {"current": 78.0, "max": 88.0}, "oxygen": {"current": 1.0, "max": 1.0},
    "hunger": {"current": 64.0, "max": 100.0}, "thirst": {"current": 24.0, "max": 100.0},
    "body_temperature": {"current": 36.5, "max": 100.0}, "heart_rate": 119.0, "gravity": 0.9, "pressure": 0.31,
    "intoxication_level": 0,
}
OUTSIDE = {"external_temperature": -12.3, "ambient_radiation_rate": 0}
WALKING = "ACTOR_LOCOMOTION_STATE_ON_FOOT"
NOW = 1_800_000_000.0


def frame(vitals=FULL, environment=OUTSIDE, name="Demo_Pilot", balance=None, locomotion=WALKING,
          contract=None, vehicle=None, **state):
    actor = {"state": {"locomotion": locomotion, "location": {"hierarchy": [{"display_name": "Nyx I"}]}, **state}}
    if vitals is not None:
        actor["vitals"] = vitals
    if environment is not None:
        actor["environment"] = environment
    if name:
        actor["state"]["player_name"] = name
    if balance is not None:
        actor["state"]["uec_balance"] = balance
    if contract is not None:
        actor["state"]["tracked_contract"] = {"revision": 1, "details": contract}
    out = {"game": {"state": "GAME_STATE_IN_GAME", "debug": {"shard_id": "pub_euw1b_13486822_230"}}, "actor": actor}
    if vehicle:
        out["vehicle"] = {"state": vehicle}
    return out


def seen(*frames, at=40.0):
    tracker = Tracker()
    for n, one in enumerate(frames):
        S = tracker.update(one, at + n / 10)
    return S


class Drawn:
    """A real canvas that writes down every stroke, lines and shapes too."""

    def __init__(self, draw, S):
        self.canvas = GdipCanvas(W, HMAX)
        self.texts, self.lines, self.fills = [], [], []
        self.canvas.begin()
        draw(self, S)
        self.canvas.end()

    def text(self, x, y, s, size, color, align="l", weight=400, **more):
        width = self.canvas.text_width(s, size, weight)
        left = x - (width if align == "r" else width / 2 if align == "c" else 0)
        self.texts.append((left, left + width, y, s, tuple(color[:3]), size))
        self.canvas.text(x, y, s, size, color, align, weight, **more)

    def line(self, x1, y1, x2, y2, color, sw=1, **more):
        self.lines.append((x1, y1, x2, y2))
        self.canvas.line(x1, y1, x2, y2, color, sw, **more)

    def poly(self, points, fill=None, stroke=None, sw=1, closed=True, **more):
        if fill:
            self.fills.append(tuple(fill[:3]))
        self.canvas.poly(points, fill, stroke, sw, closed, **more)

    def circle(self, cx, cy, r, fill=None, stroke=None, sw=1, **more):
        if fill:
            self.fills.append(tuple(fill[:3]))
        self.canvas.circle(cx, cy, r, fill, stroke, sw, **more)

    def __getattr__(self, name):
        return getattr(self.canvas, name)

    @property
    def words(self):
        return [entry[3] for entry in self.texts]


def person(**changed):
    S = seen(frame())
    S.person = S.person._replace(**changed)
    return S


# 1. The person, frame over frame ------------------------------------------------

def person_checks():
    check("a figure is an int or a float, never a bool, a text or FLT_MAX",
          (figure(2.5), figure(0), figure(True), figure("12"), figure("NaN"),
           figure(3.4028235e38), figure(-3.4028235e38)) == (2.5, 0.0, None, None, None, None, None), "the figures")
    check("the balance, an int64 as text, and nothing else",
          (money("1204500"), money(42), money(42.0), money(" 7 "), money(True), money("12,5"), money([]))
          == (1204500, 42, 42, 7, None, None, None), "the money")
    S = seen(frame(), frame(vitals=None, environment=None), frame(environment=None))
    check("a frame without the vitals keeps the body and the place",
          (S.person.heart, S.person.outside) == (119.0, -12.3), S.person)
    S = seen(frame(environment=None), frame(vitals=None, environment=OUTSIDE))
    check("a frame without the environment keeps the place, and a new one takes",
          (S.person.outside, S.person.radiation) == (-12.3, 0), S.person)
    check("the vitals without the place read the place as zero, not unknown",
          read_person({"vitals": FULL, "environment": {}, "state": {}}, Person()).outside == 0, "zero")
    check("... and without the place's message it is unknown, kept from the last",
          read_person({"vitals": FULL, "state": {}}, Person()).outside is None, "unknown")
    check("no jurisdiction is nobody's law",
          (read_person({"state": {}}, Person()).law, read_person({"state": {}}, Person()).lawless) == ("", True), "law")
    cache = MissionCache()
    with_end = {"title": "T", "current_objective": {"text": "o"}, "objectives_total": 2, "ends_at_unix_ms": "1798390000500"}
    cache.update(frame(contract=with_end))
    check("the cache keeps the end in seconds", cache.ends == 1798390000.5, cache.ends)
    cache.update({"game": {"state": "GAME_STATE_IN_GAME"}, "actor": {"state": {"tracked_contract": {"revision": 2}}}})
    check("... and the revision gate keeps it", cache.ends == 1798390000.5, cache.ends)
    cache.update(frame())
    check("the contract gone takes it", cache.ends is None and cache.mission is None, cache.ends)
    check("the state's mission carries the end too", seen(frame(contract=with_end)).mission["ends"] == 1798390000.5, "state")


# 2. The figures that do not fit ------------------------------------------------

def figures_checks():
    from helpers.overlay import foot
    check("the figures are the six that move, as the eye reads them",
          foot.figures(person(heart=119.4, heat=36.56, outside=-12.6, pressure=0.314, gravity=0.9, radiation=0.24))
          == (119.0, 36.6, -13.0, 0.31, 0.9, 0.2), foot.figures(person()))
    drawn = Drawn(panel, person(balance=999999999999999))
    balance = next(t for t in drawn.texts if t[3].startswith("999,999"))
    check("a balance over its column goes smaller, and is never cut",
          balance[3] == "999,999,999,999,999" and balance[5] < 14, balance)
    drawn = Drawn(panel, person(heart=123456789012.0))
    heart = next(t for t in drawn.texts if t[3] == "123456789012")
    check("a pulse over its column goes smaller too", heart[5] < 14, heart)
    small = Drawn(compact_panel, person(outside=-12.3, pressure=None, gravity=0.9))
    line2 = [t[3] for t in small.texts if t[2] == 41]
    check("the compact second line joins only the known ones", "-12 °C   0.90 g" in line2, line2)
    check("the compact pulse says two dashes unknown", "--" in Drawn(compact_panel, person(heart=None)).words,
          Drawn(compact_panel, person(heart=None)).words)
    check("... and the long name is cut there too",
          any(w.startswith("D_") and w.endswith("...") for w in Drawn(compact_panel, seen(frame(name="D_" * 60))).words),
          "the name")
    drawn = Drawn(panel, person(law="Crusader Industries Security Zone"))
    law = next(t for t in drawn.texts if t[3].startswith("Crusader"))
    check("a law that does not fit is cut with fit, at its size",
          law[3].endswith("...") and law[5] == 14, law)


# 3. The chips, the line and the heart -------------------------------------------

def chips_checks():
    S = seen(frame(vitals=dict(FULL, oxygen={"current": 0.64, "max": 1.0}, intoxication_level=1)))
    full = Drawn(panel, S)
    check("the full block shows the three chips", {"NO AIR", "O2 64", "INTOXICATED"} <= set(full.words), full.words)
    check("... and the thin line at x 388 parts them from the cells",
          any(abs(x - 388) < 0.01 and abs(x2 - 388) < 0.01 for x, _y, x2, _y2 in full.lines), full.lines[:6])
    check("... and a red heart is drawn before the HEART figure", RED in full.fills, full.fills)
    compact = Drawn(compact_panel, S)
    check("the compact chips that fit before the pulse are NO AIR and O2; INTOXICATED does not fit",
          {"NO AIR", "O2 64"} <= set(compact.words) and "INTOXICATED" not in compact.words, compact.words)
    ship_S = Tracker().update(frame(vehicle={"class_name": "DRAK_Cutlass", "name": "Drake", "health": 0.9}), 40.0)
    check("in a ship none of the chips shows",
          not ({"NO AIR", "O2", "INTOX"} & set(Drawn(panel, ship_S).words)), Drawn(panel, ship_S).words[:9])


# 4. The time left ---------------------------------------------------------------

def time_checks():
    S = seen(frame(contract={"title": "T", "ends_at_unix_ms": str(int((NOW + 360000) * 1000))}))
    S.wall = NOW
    check("a hundred hours is the last one shown", time_left(S) == ("100:00:00", DIM), time_left(S))
    S = seen(frame(contract={"title": "T", "ends_at_unix_ms": str(int((NOW + 360000.4) * 1000))}))
    S.wall = NOW
    check("... and a second over it is nothing", time_left(S) is None, time_left(S))
    S = seen(frame(contract={"title": "T", "ends_at_unix_ms": str(int((NOW + 1) * 1000))}))
    S.wall = NOW
    check("a second left reads 0:01, red", time_left(S) == ("0:01", RED), time_left(S))
    S = _timed(600)
    check("ten minutes is still dim, a second less amber", time_left(S) == ("10:00", DIM), time_left(S))
    S = _timed(2530)
    S.view = "pvp"
    check("in PVP the time left says nothing either", time_left(S) is None, time_left(S))


def _timed(left):
    S = seen(frame(contract={"title": "T", "ends_at_unix_ms": str(int((NOW + left) * 1000))}))
    S.wall = NOW
    return S


# 5. The redraws the arbiter leaves out -------------------------------------------

def redraw_checks():
    tracker = Tracker()
    changes = Changes()
    changes.visible(tracker.update(frame(), 40.0))
    check("a still frame draws nothing again", changes.visible(tracker.update(frame(), 40.05)) is False)
    check("... and a pressure that moves redraws at once when held refreshes",
          changes.visible(tracker.update(frame(vitals=dict(FULL, pressure=0.32)), 40.3)) is True)
    changes = Changes()
    tracker = Tracker()
    changes.visible(tracker.update(frame(), 40.0))
    check("a frame without the vitals message keeps the person and draws nothing",
          changes.visible(tracker.update({"game": {"state": "GAME_STATE_IN_GAME"}}, 40.1)) is False)


for title, body in (("the person", person_checks), ("the figures", figures_checks),
                    ("the chips and the line", chips_checks), ("the time left", time_checks),
                    ("the redraws", redraw_checks)):
    section(title, body)
finish()
