r"""Tests for the pilot out of their ship: what the telemetry says of the person
(helpers.overlay.state.Person), their block (helpers.overlay.foot) and the time their
contract has left (helpers.overlay.panel.time_left).

Run from the project root:  .venv\Scripts\python.exe tests\test_on_foot.py

The canvas is the real one with every stroke written down: the checks read what is drawn,
where and in which colour, and never pixels.
"""

import copy
import json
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
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


from helpers.overlay.canvas import GdipCanvas  # noqa: E402
from helpers.overlay.panel import (  # noqa: E402
    AMBER, COMPACT_OWN_H, CW, DIM, GREEN, HMAX, LOCATION_H, MISSION_H, OWN_H, RED, TEXT, W, Changes, compact_height,
    compact_panel, height, panel,
)
from helpers.overlay.state import Tracker  # noqa: E402

FULL = {
    "health": {"current": 78.0, "max": 88.0}, "oxygen": {"current": 0.64, "max": 1.0},
    "hunger": {"current": 64.0, "max": 100.0}, "thirst": {"current": 24.0, "max": 100.0},
    "body_temperature": {"current": 36.5, "max": 100.0}, "heart_rate": 128.4, "gravity": 0.9, "pressure": 0.31,
    "intoxication_level": 1,
}
OUTSIDE = {"external_temperature": -12.3, "ambient_radiation_rate": 4.6}
WALKING = "ACTOR_LOCOMOTION_STATE_ON_FOOT"


def frame(vitals=FULL, environment=OUTSIDE, name="Demo_Pilot", balance="1204500", law=("UnclaimedSpace", "Ungoverned"),
          locomotion=WALKING, contract=None, game="GAME_STATE_IN_GAME", vehicle=None, **state):
    actor = {"state": {"locomotion": locomotion, "location": {"hierarchy": [{"display_name": "Nyx I"}]}, **state}}
    if vitals is not None:
        actor["vitals"] = vitals
    if environment is not None:
        actor["environment"] = environment
    if name:
        actor["state"]["player_name"] = name
    if balance is not None:
        actor["state"]["uec_balance"] = balance
    if law is not None:
        actor["state"]["location"]["jurisdiction"] = {"id": law[0], "display_name": law[1]}
    if contract is not None:
        actor["state"]["tracked_contract"] = {"revision": 1, "details": contract}
    out = {"game": {"state": game, "debug": {"shard_id": "pub_euw1b_13486822_230"}}, "actor": actor}
    if vehicle:
        out["vehicle"] = {"state": vehicle}
    return copy.deepcopy(out)


SHIP = {"class_name": "DRAK_Cutlass", "name": "Drake Cutlass", "health": 0.86, "shields": {"level": 0.9, "faces": [0.9] * 4},
        "power": {"powerplants": True, "shield_generators": True}, "master_mode": {"mode": "VEHICLE_MASTER_MODE_SCM"},
        "flight": {"state": {}, "instruments": {"speed": 212.0}}}
CONTRACT = {"title": "Put a Stop to Tango Oram", "current_objective": {"text": "Go to Padre's Storage"}, "objectives_total": 2}


def seen(*frames, at=40.0):
    """The state after those frames, a tenth of a second apart."""
    tracker = Tracker()
    for n, one in enumerate(frames):
        S = tracker.update(one, at + n / 10)
    return S


def without(table, *keys):
    return {key: value for key, value in table.items() if key not in keys}


# 1. What the game says of the person ------------------------------------------------------------

def person_checks():
    from helpers.overlay.state import Person
    S = seen(frame())
    got = S.person
    check("the name is the player's own", S.handle == "Demo_Pilot", S.handle)
    check("the health's ceiling is the gauge's maximum", got.ceiling == 88.0, got)
    check("the blood oxygen in hundredths of its gauge", round(got.oxygen) == 64, got)
    check("pulse, body, outside, pressure and gravity as they come",
          (got.heart, got.heat, got.outside, got.pressure, got.gravity) == (128.4, 36.5, -12.3, 0.31, 0.9), got)
    check("radiation and intoxication too", (got.radiation, got.drunk) == (4.6, 1), got)
    check("the balance, an int64 that arrives as text", got.balance == 1204500, got.balance)
    check("whose law applies, and that it is nobody's", (got.law, got.lawless) == ("Ungoverned", True), got)
    law = seen(frame(law=("UEE", "UEE"))).person
    check("... and somebody's", (law.law, law.lawless) == ("UEE", False), law)
    none = seen(frame(law=None)).person
    check("... and with no jurisdiction there is no law", (none.law, none.lawless) == ("", True), none)

    zero = seen(frame(vitals=without(FULL, "gravity", "pressure", "heart_rate", "intoxication_level"), environment={},
                      balance=None)).person
    check("what proto3 leaves out is a zero: weightless, airless, no radiation, no money",
          (zero.gravity, zero.pressure, zero.radiation, zero.outside, zero.drunk, zero.balance) == (0, 0, 0, 0, 0, 0), zero)
    bare = seen(frame(vitals=None, environment=None)).person
    check("... but without the vitals nothing is known of the body",
          (bare.heart, bare.heat, bare.gravity, bare.pressure, bare.oxygen, bare.ceiling) == (None,) * 5 + (100.0,), bare)
    check("... nor of the place without its environment", (bare.outside, bare.radiation) == (None, None), bare)
    kept = seen(frame(), frame(environment=None)).person
    check("a frame without the environment keeps the last one, as the air does", (kept.outside, kept.radiation) == (-12.3, 4.6), kept)

    def blood(gauge):
        return seen(frame(vitals=dict(without(FULL, "oxygen"), **({"oxygen": gauge} if gauge is not None else {})))).person.oxygen
    check("the blood's oxygen is measured by its own gauge", [round(blood({"current": c, "max": m}), 1) for c, m in ((0.949, 1.0), (64.0, 100.0), (45.0, 90.0))] == [94.9, 64.0, 50.0],
          [blood({"current": c, "max": m}) for c, m in ((0.949, 1.0), (64.0, 100.0), (45.0, 90.0))])
    check("... whose missing figure is a zero, but which is unknown when the game sends none", (blood({"max": 1.0}), blood(None)) == (0, None), (blood({"max": 1.0}), blood(None)))
    check("... and without a maximum it cannot be told", blood({"current": 0.5}) is None and blood({"current": 0.5, "max": 0.0}) is None)
    check("a body without its gauge is unknown too", seen(frame(vitals=without(FULL, "body_temperature"))).person.heat is None)

    for bad in (3.4028235e38, "NaN", "Infinity", "-Infinity", "what", [], True):
        odd = seen(frame(vitals=dict(FULL, heart_rate=bad, gravity=bad), environment=dict(OUTSIDE, external_temperature=bad),
                         balance=bad)).person
        check(f"{bad!r} is no figure", (odd.heart, odd.gravity, odd.outside, odd.balance) == (None,) * 4, odd)
    for gauge, ceiling in (({"current": 78.0}, 100.0), ({"current": 78.0, "max": 0.0}, 100.0), ({"current": 78.0, "max": 100.0}, 100.0),
                           ({"current": 78.0, "max": "NaN"}, 100.0), ({"current": 78.0, "max": 140.0}, 100.0)):
        check(f"a ceiling of {gauge.get('max')!r} is none", seen(frame(vitals=dict(FULL, health=gauge))).person.ceiling == ceiling)

    gap = {"game": {"state": "GAME_STATE_IN_GAME"}}
    check("a frame without the player keeps the person and the name",
          (lambda s: (s.person.heart, s.handle))(seen(frame(), gap)) == (128.4, "Demo_Pilot"))
    menu = seen(frame(), {"game": {"state": "GAME_STATE_FRONT_END"}})
    check("... and another state of the game forgets the person, not the name", (menu.person, menu.handle) == (Person(), "Demo_Pilot"),
          (menu.person, menu.handle))
    check("nobody seen yet: nothing is known", (lambda s: (s.person, s.handle))(seen(gap)) == (Person(), ""))
    check("a name that comes later is taken", seen(frame(name=""), frame()).handle == "Demo_Pilot")

    ends = seen(frame(contract=dict(CONTRACT, ends_at_unix_ms="1798390000500"))).mission
    check("when the contract ends, in seconds", ends["ends"] == 1798390000.5, ends)
    for bad in (None, "0", 0, "what", "NaN", -5):
        with_bad = CONTRACT if bad is None else dict(CONTRACT, ends_at_unix_ms=bad)
        got = seen(frame(contract=with_bad)).mission
        check(f"an end of {bad!r} is none", got["ends"] is None, got)


# 2. The block on foot ----------------------------------------------------------------------------

class Drawn:
    """A real canvas that writes down every stroke."""

    def __init__(self, draw, S):
        self.canvas = GdipCanvas(W, HMAX)
        self.texts, self.rects, self.arcs, self.strokes = [], [], [], []
        self.canvas.begin()
        draw(self, S)
        self.canvas.end()

    def text(self, x, y, s, size, color, align="l", weight=400, **more):
        width = self.canvas.text_width(s, size, weight)
        left = x - (width if align == "r" else width / 2 if align == "c" else 0)
        self.texts.append((left, left + width, y, s, tuple(color[:3]), size))
        self.strokes.append(("text", x, y, s, size, color, align, weight))
        self.canvas.text(x, y, s, size, color, align, weight, **more)

    def rect(self, x, y, w, h, fill=None, stroke=None, sw=1, r=0, **more):
        self.rects.append((x, y, w, h, fill, stroke))
        self.strokes.append(("rect", x, y, w, h, fill, stroke, sw, r))
        self.canvas.rect(x, y, w, h, fill, stroke, sw, r, **more)

    def arc(self, cx, cy, radius, start, span, color, sw=1, **more):
        self.arcs.append((cx, cy, radius, start, span, tuple(color[:3]), color[3]))
        self.canvas.arc(cx, cy, radius, start, span, color, sw, **more)

    def __getattr__(self, name):
        return getattr(self.canvas, name)

    @property
    def words(self):
        return [entry[3] for entry in self.texts]

    def color(self, word):
        return next((entry[4] for entry in self.texts if entry[3] == word), None)

    def place(self, word):
        return next((entry for entry in self.texts if entry[3] == word), None)


LAYOUTS = (("full", panel, W, OWN_H), ("compact", compact_panel, CW, COMPACT_OWN_H))
LABELS = ["OUTSIDE", "PRESSURE", "GRAVITY", "RADIATION", "BODY", "HEART", "LAW", "BALANCE"]
VALUES = ["-12 \u00b0C", "0.31 atm", "0.90 g", "5", "36.5 \u00b0C", "128", "Ungoverned", "1,204,500"]


def person(**changed):
    """A state on foot with those things of the person changed."""
    S = seen(frame(vitals=dict(FULL, health={"current": 78.0, "max": 100.0}, oxygen={"current": 1.0, "max": 1.0}, intoxication_level=0),
                   law=("UEE", "UEE"), environment=dict(OUTSIDE, breathable_atmosphere=True, ambient_radiation_rate=0)))
    S.person = S.person._replace(**changed)
    return S


def block_checks():
    from helpers.overlay import foot
    S = seen(frame())
    for name, draw, width, _tall in LAYOUTS:
        words = Drawn(draw, S).words
        check(f"the player's name stands where PILOT was ({name})", "Demo_Pilot" in words and "PILOT" not in words, words[:6])
        check(f"... and PILOT only while the game has not said it ({name})", "PILOT" in Drawn(draw, seen(frame(name=""))).words)
        ship = Drawn(draw, seen(frame(vehicle=SHIP, locomotion="ACTOR_LOCOMOTION_STATE_SEATED"))).words
        check(f"in a ship it is still the ship's ({name})", "Drake Cutlass" in ship and not {"Demo_Pilot", "OUTSIDE", "HEART"} & set(ship), ship[:9])

    drawn = Drawn(panel, S)
    cells = foot.cells(S)
    check("eight figures, in their order", [c[0] for c in cells] == LABELS, [c[0] for c in cells])
    check("... each as it reads", [c[1] for c in cells] == VALUES, [c[1] for c in cells])
    check("... all drawn, each label over its figure", all(
        drawn.place(label)[2] < drawn.place(value)[2] and abs(drawn.place(label)[0] - drawn.place(value)[0]) <= 14
        for label, value in zip(LABELS, VALUES)))
    unknown = foot.cells(seen({"game": {"state": "GAME_STATE_IN_GAME"}}))
    check("what is not known is two dashes, dim", all(value == "--" and color == DIM for label, value, color in unknown), unknown)
    near = foot.cells(person(outside=-0.4, pressure=0.0, gravity=-0.004))
    check("nothing reads -0", [c[1] for c in near[:3]] == ["0 \u00b0C", "0.00 atm", "0.00 g"], near[:3])

    def color(label, **changed):
        return next(c[2] for c in foot.cells(person(**changed)) if c[0] == label)
    for heat, wanted in ((36.5, TEXT), (35.5, TEXT), (35.4, AMBER), (34.0, AMBER), (33.9, RED), (38.5, TEXT), (38.6, AMBER), (40.0, AMBER),
                         (40.1, RED)):
        check(f"a body at {heat} is {'calm' if wanted == TEXT else 'amber' if wanted == AMBER else 'red'}", color("BODY", heat=heat) == wanted)
    check("any radiation is amber, none is not", (color("RADIATION", radiation=0.0), color("RADIATION", radiation=0.2)) == (TEXT, AMBER))
    check("... and less than one does not read as none", next(c[1] for c in foot.cells(person(radiation=0.2)) if c[0] == "RADIATION") == "0.2")
    check("nobody's law is amber, somebody's is not", (color("LAW"), color("LAW", law="Ungoverned", lawless=True)) == (TEXT, AMBER))
    check("... and with no jurisdiction it says None", foot.cells(person(law="", lawless=True))[6][1:] == ("None", AMBER))
    check("cold, thin air and gravity do not warn by themselves",
          [color(label, outside=-200.0, pressure=0.0, gravity=2.5) for label in ("OUTSIDE", "PRESSURE", "GRAVITY")] == [TEXT] * 3)

    # the ceiling of the health
    ceiling = [r for r in drawn.rects if r[4] and tuple(r[4][:3]) == RED]
    bar = next(r for r in drawn.rects if r[4] and tuple(r[4][:3]) == GREEN and r[3] == 3)
    check("the end of the health's bar that is out of reach is red, from the ceiling to the end",
          len(ceiling) == 1 and abs(ceiling[0][0] - (bar[0] + 86 * .88)) < .01 and abs(ceiling[0][0] + ceiling[0][2] - (bar[0] + 86)) < .01, ceiling)
    arcs = [a for a in drawn.arcs if a[5] == RED]
    check("... and that of the ring", len(arcs) == 1 and abs(arcs[0][3] - 360 * .88) < .01 and abs(arcs[0][4] - 360 * .12) < .01, arcs)
    for name, draw, _width, _tall in LAYOUTS:
        whole = Drawn(draw, person())
        check(f"with the ceiling at 100 nothing is red ({name})",
              not [r for r in whole.rects if r[4] and tuple(r[4][:3]) == RED] and not [a for a in whole.arcs if a[5] == RED])
        for move, word in ((WALKING, "ON FOOT"), ("ACTOR_LOCOMOTION_STATE_EVA", "EVA"), ("ACTOR_LOCOMOTION_STATE_SEATED", "SEATED")):
            low, fine = Drawn(draw, seen(frame(locomotion=move))), Drawn(draw, seen(frame(vitals=dict(FULL, health={"current": 78.0}), locomotion=move)))
            check(f"{word} says the ceiling, in amber ({name})", low.color(f"{word} - MAX HEALTH 88") == AMBER, low.words[:12])
            check(f"... and alone when there is none ({name})", fine.color(word) == DIM, fine.words[:12])
        dead = Drawn(draw, seen(frame(vitals=dict(FULL, health={"max": 95.2}))))
        check(f"a pilot down is a pilot down, whatever the ceiling ({name})", "PILOT DOWN" in dead.words and not [w for w in dead.words if "MAX HEALTH" in w])

    odd = seen(frame(vitals=dict(FULL, health={"current": 78.0, "max": 95.161})))
    near = seen(frame(vitals=dict(FULL, health={"current": 78.0, "max": 99.7})))
    for name, draw, _width, _tall in LAYOUTS:
        check(f"the ceiling reads without decimals ({name})", "ON FOOT - MAX HEALTH 95" in Drawn(draw, odd).words, Drawn(draw, odd).words[:12])
        check(f"... and one that reads 100 is none ({name})", "ON FOOT" in Drawn(draw, near).words and not [r for r in Drawn(draw, near).rects if r[4] and tuple(r[4][:3]) == RED])
        low = Drawn(draw, seen(frame(vitals=dict(FULL, health={"current": 31.0, "max": 70.0}))))
        reds = sorted((r[0], r[4][3]) for r in low.rects if r[4] and tuple(r[4][:3]) == RED and r[3] in (3, 4) and r[4][3] > 0.2)
        check(f"a low health, red itself, is not taken for what is out of reach: that is fainter ({name})", len(reds) == 2 and reds[0][1] == 1.0 and reds[1][1] <= 0.5, reds)
    ring = sorted((a[3], a[6]) for a in Drawn(panel, seen(frame(vitals=dict(FULL, health={"current": 31.0, "max": 70.0})))).arcs if a[5] == RED)
    check("... in the ring as well, where the two would meet at the top", len(ring) == 2 and ring[0][1] == 1.0 and ring[1][1] <= 0.5, ring)

    # the chips
    for name, draw, _width, _tall in LAYOUTS:
        words = Drawn(draw, S).words
        check(f"NO AIR, the blood's oxygen and INTOXICATED are chips ({name})", {"NO AIR", "O2 64"} <= set(words) and
              ("INTOXICATED" in words or name == "compact"), words)
        calm = Drawn(draw, person()).words
        check(f"... and none of them when all is well ({name})", not [w for w in calm if w.startswith(("NO AIR", "O2", "INTOX"))], calm)
    from helpers.overlay.panel import own_chips
    check("the oxygen speaks under 95", [[c[0] for c in own_chips(person(oxygen=v))] for v in (100.0, 95.0, 94.9, 7.2, None)]
          == [[], [], ["O2 95"], ["O2 7"], []], [own_chips(person(oxygen=v)) for v in (95.0, 94.9)])
    check("intoxicated: amber at first, red after", [own_chips(person(drunk=n)) for n in range(4)] ==
          [[], [("INTOXICATED", AMBER)], [("INTOXICATED", RED)], [("INTOXICATED", RED)]])

    # the balance is the player's own business
    S.show_balance = False
    check("with its switch off the balance is not there", "BALANCE" not in Drawn(panel, S).words and [c[0] for c in foot.cells(S)] == LABELS[:-1])
    from helpers.realtime.payload import player_state_payload
    sent = json.dumps(player_state_payload(seen(frame()), "Demo_Pilot"))
    check("the group never gets it", "1204500" not in sent and "balance" not in sent.lower(), sent[:200])

    # everything in its place, whatever its length
    long = seen(frame(name="A_Handle_" + "That_Is_Far_Longer_Than_The_Game_Lets_Anybody_Have_" * 2, law=("Crusader", "Crusader Industries Security Zone"),
                      balance="9223372036854775807", vitals=dict(FULL, heart_rate=211.0, pressure=1234.56), environment={"external_temperature": -273.15,
                                                                                              "ambient_radiation_rate": 12345.6}))
    for name, draw, width, tall in LAYOUTS:
        for what, one in (("long", long), ("usual", S), ("unknown", seen({"game": {"state": "GAME_STATE_IN_GAME"}}))):
            drawn = Drawn(draw, one)
            block = [t for t in drawn.texts if t[2] <= tall and t[2] > 0]
            check(f"nothing leaves the block ({name}, {what})", all(t[0] >= 8 and t[1] <= width - 8 for t in block),
                  [t[:4] for t in block if t[0] < 8 or t[1] > width - 8])
            clash = [(a[3], b[3]) for n, a in enumerate(block) for b in block[n + 1:]
                     if abs(a[2] - b[2]) <= 4 and a[0] < b[1] and b[0] < a[1]]
            check(f"... and no two texts of a line touch ({name}, {what})", not clash, clash)
    tall = Drawn(panel, long)
    check("a figure too long is whole, only smaller", {"9,223,372,036,854,775,807", "1234.56 atm"} <= set(tall.words), tall.words[-16:])
    check("a name too long is cut", [w for w in tall.words if w.startswith("A_Handle") and w.endswith("...")], tall.words[:4])
    check("the pilot on foot takes no more height than before", (height(S), compact_height(S)) ==
          (OWN_H + LOCATION_H + MISSION_H + 3, COMPACT_OWN_H + LOCATION_H + MISSION_H + 3), (height(S), compact_height(S)))
    small = Drawn(compact_panel, S).words
    check("compact: the pulse, and what is outside", {"128", "-12 \u00b0C   0.31 atm   0.90 g"} <= set(small), small)


def redraw_checks():
    tracker, changes = Tracker(), Changes()
    drawn = [changes.visible(tracker.update(frame(vitals=dict(FULL, heart_rate=60.0 + n)), 40 + n / 30)) for n in range(60)]
    check("a pulse that moves in every frame redraws five times a second at most", 2 <= sum(drawn) <= 11, sum(drawn))
    still = [changes.visible(tracker.update(frame(vitals=dict(FULL, heart_rate=119.0)), 43 + n / 30)) for n in range(60)]
    check("a still one, not at all", sum(still) <= 1, sum(still))
    for what, other in (("the name", frame(name="Other_Pilot", vitals=dict(FULL, heart_rate=119.0))),
                        ("the ceiling", frame(vitals=dict(FULL, heart_rate=119.0, health={"current": 78.0, "max": 70.0}))),
                        ("a chip", frame(vitals=dict(FULL, heart_rate=119.0, intoxication_level=3)))):
        changes = Changes()
        changes.visible(Tracker().update(frame(vitals=dict(FULL, heart_rate=119.0)), 50.0))
        check(f"{what} changing redraws at once", changes.visible(Tracker().update(other, 50.01)))
    for what, other in (("whose law it is", dict(law=("UEE", "UEE"))), ("the balance", dict(balance="1204501"))):
        changes = Changes()
        changes.visible(Tracker().update(frame(), 50.0))
        check(f"{what} changing redraws too", changes.visible(Tracker().update(frame(**other), 50.3)))
    S, changes = seen(frame()), Changes()
    changes.visible(S)
    S.show_balance = False
    S.t += 1
    check("so does the balance's switch", changes.visible(S))


# 3. The time that the contract has left ------------------------------------------------------------

NOW = 1_800_000_000.0


def timed(left, **more):
    S = seen(frame(contract=dict(CONTRACT, ends_at_unix_ms=str(int((NOW + left) * 1000))), **more))
    S.wall = NOW
    return S


def time_checks():
    from helpers.overlay.panel import time_left
    for left, wanted in ((2530, ("42:10", DIM)), (600, ("10:00", DIM)), (599, ("9:59", AMBER)), (120, ("2:00", AMBER)), (119, ("1:59", RED)),
                         (5, ("0:05", RED)), (6130, ("1:42:10", DIM)), (359999, ("99:59:59", DIM))):
        check(f"{left} s left read {wanted[0]}", time_left(timed(left)) == wanted, time_left(timed(left)))
    for what, S in (("past", timed(-1)), ("just over", timed(0)), ("absurdly far", timed(360001)), ("no contract", seen(frame()))):
        check(f"{what}: nothing", time_left(S) is None, time_left(S))
    unlimited = seen(frame(contract=CONTRACT))
    unlimited.wall = NOW
    check("a contract without a limit: nothing", time_left(unlimited) is None)
    replayed = timed(2530)
    replayed.wall = None
    check("in a capture played later: nothing", time_left(replayed) is None)

    wordy = dict(CONTRACT, title="Orange Lvl. Contract: Protect Fuel Tanks and Escort Employees", current_objective={
        "text": "Eliminate every hostile that is still on board of the freighter and get clear of it"}, ends_at_unix_ms=str(int((NOW + 6130) * 1000)))
    for vehicle in (None, SHIP):
        for name, draw, width, _tall in LAYOUTS:
            S = seen(frame(contract=wordy, vehicle=vehicle))
            S.wall = NOW
            drawn = Drawn(draw, S)
            left, progress = drawn.place("1:42:10"), drawn.place("0/2")
            line = sorted(t for t in drawn.texts if t[2] == left[2])
            check(f"it stands at the end of the mission's line, after the progress ({name}, {'ship' if vehicle else 'on foot'})",
                  abs(left[1] - (width - 12)) < 1 and progress[1] < left[0] and line[-1] == left and line[-2] == progress, [t[:4] for t in line])
            check(f"... and the mission's words end before both ({name}, {'ship' if vehicle else 'on foot'})",
                  all(a[1] <= b[0] for a, b in zip(line, line[1:])), [t[:4] for t in line])
            plain = seen(frame(contract=without(wordy, "ends_at_unix_ms"), vehicle=vehicle))
            plain.wall = NOW
            drawn = Drawn(draw, plain)
            line = sorted(t for t in drawn.texts if t[2] == drawn.place("0/2")[2])
            check(f"without a limit the line is as it was ({name}, {'ship' if vehicle else 'on foot'})", line[-1][3] == "0/2" and
                  abs(line[-1][1] - (width - 12)) < 1 and width - 25 - 40 - 12 < line[-2][1] - 25 <= width - 25 - 40, [t[:4] for t in line])
    pvp = timed(2530)
    pvp.view = "pvp"
    check("in PVP, which shows no mission, neither", "42:10" not in Drawn(panel, pvp).words)
    for view, wanted in (("pve", True), ("pvp", False)):
        S, changes = timed(2530), Changes()
        S.view = view
        changes.visible(S)
        S.wall, S.t = NOW + 1, S.t + 1
        check(f"a second less {'redraws' if wanted else 'redraws nothing where it does not show'} ({view})", changes.visible(S) is wanted)

    S, changes = timed(2530), Changes()
    S.wall = NOW + 0.1
    changes.visible(S)
    S.wall = NOW + 0.9
    check("within the same second nothing is drawn again", changes.visible(S) is False)
    S.wall = NOW + 1.1
    check("... and the next one is", changes.visible(S) is True)


def overlay_checks():
    from helpers.core.message_bus import MessageBus
    from helpers.overlay.overlay import Overlay

    class Settings:
        def __init__(self, **values):
            self.values = {"overlay.enabled": True, **values}

        def get(self, key, default=None):
            return self.values.get(key, default)

        def set(self, key, value, save=True):
            self.values[key] = value

    class NoKeys:
        def keys(self):
            return False, False

        def key(self, vk):
            return False

        def button(self):
            return False

        def cursor(self):
            return 0, 0

        def monitor(self, point):
            return 0, 0, 2560, 1440

        def bounds(self):
            return 0, 0, 2560, 1440

    class Window:
        def show(self):
            pass

        def rect(self):
            return 100, 100, W, HMAX

        def present(self, *args, **more):
            pass

        def set_click_through(self, on):
            pass

    import time
    for values, shows in (({}, True), ({"overlay.balance": False}, False), ({"overlay.balance": True}, True)):
        made = Overlay(MessageBus(), Settings(**values), inputs=NoKeys())
        made._window, made._canvas = Window(), GdipCanvas(W, HMAX)
        made._on_frame(dict(frame(), header={"sequence": "7"}))
        made._on_tick()
        check(f"the overlay asks the settings for the balance ({values or 'nothing saved'})", made._state.show_balance is shows)
        check("... and has the time of day for the contract", abs((made._state.wall or 0) - time.time()) < 5, made._state.wall)
    made._replay_tracker, made._playback = made._tracker, {"state": "playing", "speed": 1.0}
    made._state.replay = True
    made._on_tick()
    check("a capture being played has none", made._state.wall is None, made._state.wall)

    from helpers.ui.settings_schema import SCHEMA
    template = json.loads((ROOT / "src" / "config.json.template").read_text(encoding="utf-8"))
    check("the switch is in SETTINGS and on by default", template["overlay"].get("balance") is True and SCHEMA["overlay.balance"].kind == "bool")
    check("... and says that the group never gets it", "group" in SCHEMA["overlay.balance"].help.lower(), SCHEMA["overlay.balance"])


for title, body in (("the person", person_checks), ("the block", block_checks), ("the redraws", redraw_checks),
                    ("the time left", time_checks), ("the overlay", overlay_checks)):
    section(title, body)
finish()
