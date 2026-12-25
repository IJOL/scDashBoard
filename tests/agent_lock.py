r"""Edge cases of the LOCK light (review items 316 and 317) that the reviewer's
checks leave out:

- 316: a radr level that is none or unspecified, a lock key that is not True
  (a float one, a zero, a string, a list), a person's combat that carries one
  anyway, and the tester's fighter targeted in every flight that comes right
  before UNDER FIRE — and in no other;
- 317: the PVP row with a status that hides LOCK (TUNNEL, SEATED, ON FOOT),
  the dot and the background of the row, the size and weight of the LOCK word,
  the signature carrying whether LOCK shows, the radr chip in both halves of
  its flash with its colours, and PROX keeping its name.

Nothing here shows a window. Run from the project root:

    .venv\Scripts\python.exe -B tests\agent_lock.py
"""

import copy
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from helpers.core import config_utils  # noqa: E402

_OWN = tempfile.TemporaryDirectory(prefix="scdash-settings-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the player's own settings

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


def section(name, body):
    try:
        body()
    except Exception as exc:
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


from helpers.overlay.canvas import GdipCanvas  # noqa: E402
from helpers.overlay.panel import (  # noqa: E402
    AMBER, CW, HMAX, LOCATION_H, OWN_H, RED, ROW_H, STATUS_COLORS, W, compact_panel, own_block_height, panel,
)
from helpers.overlay.state import Tracker  # noqa: E402
from helpers.overlay import pvp  # noqa: E402
from helpers.realtime.payload import combat_payload, participant_from_envelope  # noqa: E402

GAME = {"state": "GAME_STATE_IN_GAME", "debug": {"shard_id": "pub_euw1b_13459838_230"}}
MAJOR_ON = "ANNUNCIATOR_STATE_MAJOR_ON"
MAJOR_FLASH = "ANNUNCIATOR_STATE_MAJOR_FLASHING"
MINOR_ON = "ANNUNCIATOR_STATE_MINOR_ON"
UNSPECIFIED = "ANNUNCIATOR_STATE_UNSPECIFIED"


def ship(ann=None, speed=214.4, mode="SCM"):
    """A frame of somebody in a ship, with these annunciators."""
    vehicle = {"class_name": "AEGS_Gladius", "name": "Gladius", "health": 0.58,
               "shields": {"level": 0.8, "faces": [0.9, 0.8, 1.0, 0.7]},
               "power": {"powerplants": True, "shield_generators": True},
               "annunciators": dict(ann or {}),
               "master_mode": {"mode": {"SCM": "VEHICLE_MASTER_MODE_SCM", "NAV": "VEHICLE_MASTER_MODE_NAVIGATION"}.get(mode)},
               "flight": {"state": {}, "instruments": {"speed": speed, "boost": {"reserves": 0.314}}}}
    return {"game": copy.deepcopy(GAME),
            "actor": {"vitals": {"health": {"current": 100.0}},
                      "state": {"locomotion": "ACTOR_LOCOMOTION_STATE_SEATED", "crew_role": "ACTOR_CREW_ROLE_PILOT",
                                "player_name": "Ana"}},
            "vehicle": {"state": vehicle},
            "weapons": {"countermeasures": [{"amount": 6, "type": "COUNTERMEASURE_TYPE_DECOY"}]}}


def seen(*frames, every=0.1):
    tracker, S = Tracker(), None
    for i, frame in enumerate(frames):
        S = tracker.update(frame, 1.0 + i * every)
    return S


# 1. 316: what goes out, the levels the reviewer's checks leave out -------------------

def sent_gaps():
    got = {level: combat_payload(seen(ship(ann={"radr": level}))).get("lock")
           for level in (UNSPECIFIED, "ANNUNCIATOR_STATE_MINOR_FLASHING", "ANNUNCIATOR_STATE_OFF", "garbage")}
    check("316: a radr level that is none — unspecified, off, garbage — is nobody", got == dict.fromkeys(got, False), got)
    check("316: ... and so is no annunciators at all", combat_payload(seen(ship(ann={}))).get("lock") is False)
    got = [combat_payload(seen(frame))["lock"] for frame in
           (ship(ann={"radr": MAJOR_ON}), ship(ann={"radr": UNSPECIFIED}), ship(ann={"radr": MAJOR_FLASH}))]
    check("316: the light follows the level from frame to frame: on, none, on again", got == [True, False, True], got)
    got = combat_payload(seen(ship(ann={"radr": MAJOR_ON, "hit": MAJOR_ON})))
    check("316: targeted while the hit light is on: the lock travels, and neither light is among the alarms",
          got["lock"] is True and got["alarms"] == [], got)


# 2. 316: what is accepted, a lock that is not True ----------------------------------

def received(combat, cls="AEGS_Gladius"):
    return participant_from_envelope("Peer", {"type": "player_state", "cls": cls,
                                              "status": "FLYING", "combat": combat})["combat"]


GOOD = {"mode": "SCM", "speed": 214, "boost": 0.31, "cm": [6, 2], "alarms": [["wpn", "major"]], "hit": 1}


def received_gaps():
    got = {repr(value): received({**GOOD, "lock": value})["lock"]
           for value in (1.0, 0, "True", {}, [1], "1", True)}
    check("316: a lock that is not the True is nobody: only the True itself", got == {
        "1.0": False, "0": False, "'True'": False, "{}": False, "[1]": False, "'1'": False, "True": True}, got)
    check("316: ... and the True that arrives is the True, not one that equals it",
          received({**GOOD, "lock": True})["lock"] is True)
    check("316: a person's combat carries no lock, even when the sender puts one there",
          received({**GOOD, "lock": True}, cls="") == {"eva": False, "air": True, "crew": ""},
          received({**GOOD, "lock": True}, cls=""))


# 3. 316: the tester's ships, step by step ----------------------------------------------

import realtime_tester  # noqa: E402

FIGHTER_STATUSES = realtime_tester.FIGHTER_STATUSES


def tester_gaps():
    cycle = len(FIGHTER_STATUSES)
    flights = {}
    for step in range(cycle):
        status = FIGHTER_STATUSES[step]
        combat = realtime_tester._fighter(step * realtime_tester.STEP_S + 2.0)["combat"]
        wanted = status in ("UNDER FIRE", "MISSILE") or (
            status == "FLYING" and FIGHTER_STATUSES[(step + 1) % cycle] == "UNDER FIRE")
        check(f"316: the fighter at {status} (step {step}) is targeted {wanted} and only then",
              combat.get("lock") is wanted, combat.get("lock"))
        if status == "FLYING":
            flights[step] = combat.get("lock")
    check("316: of the fighter's flights, only the one right before UNDER FIRE is targeted",
          flights == {0: False, 2: True, 5: False}, flights)
    check("316: the flight before UNDER FIRE is FLYING, and after it a missile comes",
          FIGHTER_STATUSES[(FIGHTER_STATUSES.index("UNDER FIRE") - 1) % cycle] == "FLYING"
          and FIGHTER_STATUSES[(FIGHTER_STATUSES.index("UNDER FIRE") + 1) % cycle] == "MISSILE")
    for step in range(9):
        hauler = realtime_tester._hauler(step * realtime_tester.STEP_S + 1.0)
        check(f"316: the hauler at {hauler['status']} says nobody has it targeted",
              hauler["combat"].get("lock") is False, hauler["combat"])
    ships = [realtime_tester._fighter(step * 3.0)["combat"] for step in range(21)] + \
            [realtime_tester._hauler(step * 3.0)["combat"] for step in range(21)]
    check("316: every ship state says lock, and it is a True or a False",
          all(type(combat.get("lock")) is bool for combat in ships))


# 4. 317: the row, the statuses that hide LOCK and what does not change -----------------

FRAME = {
    "game": {"state": "GAME_STATE_IN_GAME", "debug": {"shard_id": "pub_euw1b_13459838_230"}},
    "actor": {"vitals": {"health": {"current": 100.0}},
              "state": {"player_name": "Me", "locomotion": "ACTOR_LOCOMOTION_STATE_SEATED",
                        "location": {"hierarchy": [{"display_name": "Pyro"}, {"display_name": "Ruin Station"}]}}},
    "vehicle": {"state": {"class_name": "DRAK_Cutlass", "name": "Drake Cutlass", "health": 0.86,
                          "shields": {"level": 0.9, "faces": [0.9, 0.9, 0.9, 0.9]},
                          "power": {"powerplants": True, "shield_generators": True},
                          "master_mode": {"mode": "VEHICLE_MASTER_MODE_SCM"},
                          "flight": {"state": {}, "instruments": {"speed": 212.0, "boost": {"reserves": 0.6}}}}},
}


def pilot(handle="Vexa", ship="GLADIUS", status="FLYING", faces=(0.9, 0.5, 0.2, 0.7), hull=0.58, health=100.0, combat=None):
    return {"handle": handle, "ship": ship, "status": status, "faces": list(faces), "hull": hull, "health": health,
            "mission": None, "location": "Pyro › Ruin Station",
            "shard": "pub_euw1b_13459838_230", "crime_stat": 0, "armistice": False, "game_mode": "SC_Default",
            "combat": combat}


def fight(mode="SCM", speed=214, boost=0.31, cm=(6, 2), alarms=(("thr", "major"),), hit=None, lock=False):
    return {"mode": mode, "speed": speed, "boost": boost, "cm": cm, "alarms": list(alarms), "hit": hit, "lock": lock}


def state(*pilots, view="pvp", t=40.0, frame=FRAME):
    tracker = Tracker()
    tracker.set_participants(pilots)
    S = tracker.update(copy.deepcopy(frame), t)
    if view:
        S.view = view
    return S


class Drawn:
    """A real canvas that writes down every stroke: texts with their size and
    weight, rects, arcs and the circles (the row's dot)."""

    def __init__(self, draw, S):
        self.canvas = GdipCanvas(W, HMAX)
        self.texts, self.rects, self.arcs, self.circles = [], [], [], []
        self.canvas.begin()
        draw(self, S)
        self.canvas.end()

    def text(self, x, y, s, size, color, align="l", weight=400, **more):
        width = self.canvas.text_width(s, size, weight)
        left = x - (width if align == "r" else width / 2 if align == "c" else 0)
        self.texts.append((left, left + width, y, s, tuple(color[:3]), size, weight))
        self.canvas.text(x, y, s, size, color, align, weight, **more)

    def rect(self, x, y, w, h, fill=None, stroke=None, sw=1, r=0, **more):
        self.rects.append((x, y, w, h, fill, stroke))
        self.canvas.rect(x, y, w, h, fill, stroke, sw, r, **more)

    def arc(self, cx, cy, radius, start, span, color, sw=1, **more):
        self.arcs.append((cx, cy, radius, start, span, tuple(color[:3]), color[3]))
        self.canvas.arc(cx, cy, radius, start, span, color, sw, **more)

    def circle(self, cx, cy, r, fill=None, stroke=None, sw=1, **more):
        self.circles.append((cx, cy, r, fill))
        self.canvas.circle(cx, cy, r, fill, stroke, sw, **more)

    def line(self, x0, y0, x1, y1, color, sw=1, **more):
        self.canvas.line(x0, y0, x1, y1, color, sw, **more)

    def __getattr__(self, name):
        return getattr(self.canvas, name)

    def row(self, index, S, compact=False):
        top = rows_top(S, compact) + index * ROW_H
        inside = lambda y: top <= y < top + ROW_H  # noqa: E731
        return ([t for t in self.texts if inside(t[2])], [r for r in self.rects if inside(r[1])],
                [a for a in self.arcs if inside(a[1])], [ci for ci in self.circles if inside(ci[1])])


def rows_top(S, compact=False):
    from helpers.overlay.panel import _above_rows  # the mission's line, or the header in PVP
    return own_block_height(S, compact=compact) + LOCATION_H + _above_rows(S)


LAYOUTS = (("full", panel, False), ("compact", compact_panel, True))


def row_for(p, draw, compact, view="pvp"):
    S = state(p, view=view)
    texts, rects, arcs, circles = Drawn(draw, S).row(0, S, compact)
    return {t[3]: t for t in texts}, rects, arcs, circles


def row_gaps():
    for name, draw, compact in LAYOUTS:
        for status in ("TUNNEL", "SEATED", "ON FOOT", "MENU", "LOADING"):
            said, _rects, _arcs, _circles = row_for(pilot(status=status, combat=fight(lock=True)), draw, compact)
            check(f"317 {name}: {status} says more than LOCK, or is nothing to say, and stays",
                  ("LOCK" not in said) and (status in said or status in ("MENU", "LOADING")))
        for status in ("FLYING", "LANDED", "QUANTUM"):
            calm, calm_rects, calm_arcs, calm_circles = row_for(pilot(status=status, combat=fight()), draw, compact)
            said, rects, arcs, circles = row_for(pilot(status=status, combat=fight(lock=True)), draw, compact)
            lock = said.get("LOCK")
            check(f"317 {name}: {status} and targeted: LOCK, whole, in the place of the status, in red",
                  lock is not None and lock[3] == "LOCK" and lock[4] == RED and lock[0] == calm[status][0]
                  and status not in said, (said.get("LOCK"), calm[status][0], status in said))
            check(f"317 {name}: ... the same size and weight as the status had",
                  lock is not None and (lock[5], lock[6]) == (calm[status][5], calm[status][6])
                  and (calm[status][5], calm[status][6]) == (10.5, 700), lock)
            check(f"317 {name}: ... neither its dot nor its background nor the rest changes",
                  (rects, arcs, circles) == (calm_rects, calm_arcs, calm_circles)
                  and {w: t for w, t in said.items() if w != "LOCK"} == {w: t for w, t in calm.items() if w != status},
                  (said.keys(), calm.keys()))
            check(f"317 {name}: ... the dot is the colour of the status it hides",
                  circles and circles[0][3][:3] == STATUS_COLORS[status], circles)
    said = [t[3] for t in Drawn(panel, state(pilot(combat=fight(lock=True)), view=None)).texts]
    check("317: in PVE the full row is as it was", "LOCK" not in said and "FLYING" in said, said)
    _said, _rects, _arcs, _circles = row_for(pilot(combat=fight(lock=True)), compact_panel, True, view=None)
    check("317: in PVE the compact row is as it was too", "LOCK" not in _said and "FLYING" in _said)


def rule_gaps():
    person = {"eva": False, "air": True, "crew": "Gunner", "lock": True}
    check("317: one rule for both shapes and both layouts: the key says so and the status says nothing worse",
          pvp.shows_lock({"status": "FLYING", "combat": {"lock": True}}) is True
          and pvp.shows_lock({"status": "LANDED", "combat": {"lock": True}}) is True
          and pvp.shows_lock({"status": "QUANTUM", "combat": {"lock": True}}) is True
          and pvp.shows_lock({"status": "FLYING", "combat": person}) is True,  # a person's row says it too: the rule is the word and the key
          "")
    check("317: ... and nothing else: no combat, no key, a key that is not True, a status that hides it",
          pvp.shows_lock({"status": "FLYING"}) is False
          and pvp.shows_lock({"status": "FLYING", "combat": None}) is False
          and pvp.shows_lock({"status": "FLYING", "combat": {"lock": 1}}) is False
          and all(pvp.shows_lock({"status": status, "combat": {"lock": True}}) is False
                  for status in ("UNDER FIRE", "MISSILE", "DISABLED", "DOWN", "TUNNEL", "SEATED", "ON FOOT",
                                 "MENU", "LOADING", "A STATUS OF ANOTHER VERSION")))
    base = fight()
    check("317: the signature carries whether LOCK shows, not the bare key",
          pvp.signature(pilot(status="FLYING", combat=fight(lock=True))) != pvp.signature(pilot(status="FLYING", combat=base))
          and pvp.signature(pilot(status="LANDED", combat=fight(lock=True)), True) != pvp.signature(pilot(status="LANDED", combat=base), True)
          and all(pvp.signature(pilot(status=status, combat=fight(lock=True))) == pvp.signature(pilot(status=status, combat=base))
                  for status in ("UNDER FIRE", "TUNNEL", "DOWN", "A STATUS OF ANOTHER VERSION")))


# 5. 317: one's own light, both halves of the flash ------------------------------------

def own(level, view=None, t=40.0, **others):
    frame = copy.deepcopy(FRAME)
    frame["vehicle"]["state"]["annunciators"] = {"radr": level, **others}
    drawn = Drawn(panel, state(view=view, frame=frame, t=t))
    chips = [r for r in drawn.rects if r[3] == 13 and r[1] == 49]
    words = [t for t in drawn.texts if t[3] == "LOCK"]
    return drawn, chips, words


def own_gaps():
    _drawn, chips, words = own(MAJOR_ON)
    check("317: my own light, steady red: one filled chip in red, and LOCK whole inside it",
          len(chips) == 1 and chips[0][4] == RED + (0.92,) and len(words) == 1
          and chips[0][0] <= words[0][0] and words[0][1] <= chips[0][0] + chips[0][2], (chips, words))
    check("317: ... LOCK fits the chip at its size and weight",
          GdipCanvas(W, HMAX).text_width("LOCK", 10, 700) <= chips[0][2], chips)
    _drawn, chips, _words = own(MINOR_ON)
    check("317: minor is amber, and says LOCK too", len(chips) == 1 and chips[0][4] == AMBER + (0.92,), chips)
    for level in (UNSPECIFIED, "ANNUNCIATOR_STATE_OFF", "ANNUNCIATOR_STATE_NOMINAL", "garbage"):
        _drawn, chips, _words = own(level)
        check(f"317: {level[18:] or level}: nobody has me targeted, no chip and no LOCK", chips == [], chips)
    # blink(t, 2.2) is (t * 2.2) % 1 < 0.55: t=40.0 fills the chip, t=40.3 only outlines it.
    drawn, chips, words = own(MAJOR_FLASH, t=40.0)
    drawn2, chips2, words2 = own(MAJOR_FLASH, t=40.3)
    filled = [r for r in chips if r[4]]
    check("317: flashing, the filled half: a chip filled in red with LOCK whole inside it",
          len(filled) == 1 and filled[0][4] == RED + (0.92,) and [w[3] for w in words] == ["LOCK"]
          and filled[0][0] <= words[0][0] and words[0][1] <= filled[0][0] + filled[0][2], (chips, words))
    check("317: flashing, the other half: only its outline in red, and LOCK still there, RADR never",
          not [r for r in chips2 if r[4]] and chips2[0][4] is None and chips2[0][5] == RED + (0.7,)
          and [w[3] for w in words2] == ["LOCK"]
          and all("RADR" not in [t[3] for t in d.texts] for d in (drawn, drawn2)), (chips2, words2))
    _drawn, _chips, _words = own(MAJOR_ON, view="pvp")
    check("317: in PVP the own light is the same", _chips and _words)
    drawn, chips, _words = own(MAJOR_ON, thr=MAJOR_ON, prox=MAJOR_ON, misl=MAJOR_ON)
    names = [t[3] for t in sorted((t for t in drawn.texts if t[5] == 10 and t[6] == 700 and 49 <= t[2] < 62),
                                  key=lambda t: t[0])]
    check("317: the others keep their names: THR, LOCK, PROX and MISL, in the order of the lights",
          names == ["THR", "LOCK", "PROX", "MISL"], names)
    widths = [r[2] for r in sorted(chips, key=lambda r: r[0])]
    check("317: ... each in its own chip: the three-letter ones narrower", widths == [29, 33, 33, 33], widths)


for name, body in (("316 the levels", sent_gaps), ("316 what is accepted", received_gaps),
                   ("316 the tester", tester_gaps), ("317 the row", row_gaps),
                   ("317 the one rule", rule_gaps), ("317 my own light", own_gaps)):
    section(name, body)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
