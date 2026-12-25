r"""Tests for the overlay's PVP mode (helpers.overlay.pvp and what panel.py asks it).

Run from the project root:  .venv\Scripts\python.exe tests\test_overlay_pvp.py

The canvas here is the real one with every stroke written down: the checks read what
is drawn, where and in which colour, and never pixels. PVE is the overlay as it was:
tests/test_overlay.py pins it, and here only that nothing of this reaches it.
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
    AMBER, CW, CYAN, DARK, DIM, EVENT_H, GREEN, HMAX, LOCATION_H, MISSION_H, OWN_H, RED, ROW_H, TEXT, W, Changes,
    STATUS_COLORS, compact_height, compact_panel, height, panel,
)
from helpers.overlay.state import Tracker  # noqa: E402

try:
    from helpers.overlay import pvp
except ImportError as exc:
    check("helpers.overlay.pvp imports", False, f"{type(exc).__name__}: {exc}")
    finish()

FRAME = {
    "game": {"state": "GAME_STATE_IN_GAME", "debug": {"shard_id": "pub_euw1b_13459838_230"}},
    "actor": {"vitals": {"health": {"current": 100.0}},
              "state": {"player_name": "Me", "locomotion": "ACTOR_LOCOMOTION_STATE_SEATED",
                        "location": {"hierarchy": [{"display_name": "Pyro"}, {"display_name": "Ruin Station"}]},
                        "tracked_contract": {"revision": 1, "details": {
                            "title": "MY MISSION", "current_objective": {"text": "MY OBJECTIVE"}, "objectives_total": 2}}}},
    "vehicle": {"state": {"class_name": "DRAK_Cutlass", "name": "Drake Cutlass", "health": 0.86,
                          "shields": {"level": 0.9, "faces": [0.9, 0.9, 0.9, 0.9]},
                          "power": {"powerplants": True, "shield_generators": True},
                          "master_mode": {"mode": "VEHICLE_MASTER_MODE_SCM"},
                          "flight": {"state": {}, "instruments": {"speed": 212.0, "boost": {"reserves": 0.6}}}}},
}


def pilot(handle="Vexa", ship="GLADIUS", status="FLYING", faces=(0.9, 0.5, 0.2, 0.7), hull=0.58, health=100.0, combat=None, **more):
    return {"handle": handle, "ship": ship, "status": status, "faces": list(faces), "hull": hull, "health": health,
            "mission": ("THEIR MISSION", "THEIR OBJECTIVE"), "location": "Pyro \u203a Ruin Station",
            "shard": "pub_euw1b_13459838_230", "crime_stat": 0, "armistice": False, "game_mode": "SC_Default",
            "combat": combat, **more}


def fight(mode="SCM", speed=214, boost=0.31, cm=(6, 2), alarms=(("thr", "major"), ("wpn", "major")), hit=None, lock=False):
    return {"mode": mode, "speed": speed, "boost": boost, "cm": cm, "alarms": list(alarms), "hit": hit, "lock": lock}


def on_foot(eva=False, air=True, crew=""):
    return {"eva": eva, "air": air, "crew": crew}


def state(*pilots, view="pvp", events=(), t=40.0, frame=FRAME):
    tracker = Tracker()
    for age, (kind, text) in enumerate(events, 1):  # the newest first
        tracker.add_event(kind, text, t - age)
    tracker.set_participants(pilots)
    S = tracker.update(copy.deepcopy(frame), t)
    if view:
        S.view = view
    return S


class Drawn:
    """A real canvas that writes down every stroke."""

    def __init__(self, draw, S):
        self.canvas = GdipCanvas(W, HMAX)
        self.texts, self.rects, self.arcs, self.lines = [], [], [], []
        self.canvas.begin()
        draw(self, S)
        self.canvas.end()

    def text(self, x, y, s, size, color, align="l", weight=400, **more):
        width = self.canvas.text_width(s, size, weight)
        left = x - (width if align == "r" else width / 2 if align == "c" else 0)
        self.texts.append((left, left + width, y, s, tuple(color[:3]), size))
        self.canvas.text(x, y, s, size, color, align, weight, **more)

    def rect(self, x, y, w, h, fill=None, stroke=None, sw=1, r=0, **more):
        self.rects.append((x, y, w, h, fill, stroke))
        self.canvas.rect(x, y, w, h, fill, stroke, sw, r, **more)

    def arc(self, cx, cy, radius, start, span, color, sw=1, **more):
        self.arcs.append((cx, cy, radius, start, span, tuple(color[:3]), color[3]))
        self.canvas.arc(cx, cy, radius, start, span, color, sw, **more)

    def line(self, x0, y0, x1, y1, color, sw=1, **more):
        self.lines.append((x0, y0, x1, y1))
        self.canvas.line(x0, y0, x1, y1, color, sw, **more)

    def __getattr__(self, name):
        return getattr(self.canvas, name)

    # -- reading it ----------------------------------------------------------------------------

    @property
    def words(self):
        return [entry[3] for entry in self.texts]

    def color(self, word):
        return next((entry[4] for entry in self.texts if entry[3] == word), None)

    def row(self, index, S, compact=False):
        """What one pilot's row has: (texts, rects, arcs) between its top and its bottom."""
        top = rows_top(S, compact) + index * ROW_H
        inside = lambda y: top <= y < top + ROW_H  # noqa: E731
        return ([t for t in self.texts if inside(t[2])], [r for r in self.rects if inside(r[1])], [a for a in self.arcs if inside(a[1])])


def rows_top(S, compact=False):
    from helpers.overlay.panel import own_block_height
    return own_block_height(S, compact=compact) + LOCATION_H + pvp.HEAD_H


def chips(rects):
    """The chips of a row: 13 px tall."""
    return sorted((r for r in rects if r[3] == 13), key=lambda r: r[0])


LAYOUTS = (("full", panel, height, W, False), ("compact", compact_panel, compact_height, CW, True))
SHIP, WALKER = pilot(combat=fight(hit=1)), pilot("Orca", "", "ON FOOT", faces=(), health=41.0, combat=on_foot(eva=True, air=False))


# 1. What leaves and what comes -------------------------------------------------------------------------

def panel_checks():
    for name, draw, tall, _width, _compact in LAYOUTS:
        pve, both = state(SHIP, WALKER, view=None), state(SHIP, WALKER)
        words = Drawn(draw, both).words
        check(f"{name}: no mission is left, mine or theirs", not [w for w in words if "MISSION" in w or "OBJECTIVE" in w or w == "No mission"], words)
        check(f"{name}: a header instead of my mission's line", tall(both) == tall(pve) + pvp.HEAD_H - MISSION_H == tall(pve) - 5, (tall(both), tall(pve)))
        alone = state()
        check(f"{name}: with nobody in the group there is no header", tall(alone) == tall(both) - pvp.HEAD_H - 2 * ROW_H
              and "PILOT" not in Drawn(draw, alone).words, (tall(alone), Drawn(draw, alone).words))
        for kind, shown in (("contract_accepted", False), ("objective_new", False), ("objective_complete", False), ("mission_complete", False),
                            ("payment", False), ("kill", True), ("ship_destroyed", True), ("hangar_granted", True), ("downed", True)):
            S = state(SHIP, events=[(kind, "SOMETHING")])
            seen = any("SOMETHING" in w for w in Drawn(draw, S).words)
            check(f"{name}: the event {kind} {'stays' if shown else 'goes with the missions'}",
                  seen is shown and tall(S) == tall(state(SHIP)) + (EVENT_H - 3 if shown else 0), (seen, tall(S)))
        S = state(SHIP, events=[("contract_accepted", "NEWEST"), ("kill", "OLDER")])
        check(f"{name}: under a mission's event the kill still shows", any("OLDER" in w for w in Drawn(draw, S).words))
        old = {key: value for key, value in vars(pve).items()}
        check(f"{name}: a state that says nothing of a mode is PVE", "MY MISSION" in Drawn(draw, pve).words and "view" not in old)
        fits = [t for t in Drawn(draw, state(*[SHIP] * 8, events=[("kill", "X")])).texts if t[2] > tall(state(*[SHIP] * 8, events=[("kill", "X")]))]
        check(f"{name}: eight pilots and an event fit in the window", not fits and tall(state(*[SHIP] * 8, events=[("kill", "X")])) <= HMAX, fits)


section("the panel", panel_checks)


def header_checks():
    full, compact = Drawn(panel, state(SHIP)), Drawn(compact_panel, state(SHIP))
    names = ["PILOT", "SHIP", "SHIELDS \u00b7 HULL", "STATUS", "MODE", "M/S", "BOOST", "CM", "ALARMS", "WHERE"]
    head = lambda drawn: [t[3] for t in drawn.texts if t[5] < 10]  # noqa: E731 - nothing else is so small
    check("the columns have their names", head(full) == names, head(full))
    small = ["PILOT", "SH \u00b7 HULL", "STATUS", "MODE", "CM", "ALARMS"]
    check("... fewer of them in the compact layout", head(compact) == small, head(compact))
    for name, drawn, words, pairs in (("full", full, names, (("PILOT", "Vexa"), ("SHIP", "GLADIUS"), ("STATUS", "FLYING"), ("CM", "6/2"))),
                                      ("compact", compact, small, (("PILOT", "Vexa"), ("STATUS", "FLYING"), ("CM", "6/2")))):
        at = {t[3]: t[0] for t in drawn.texts}
        check(f"{name}: each name begins where its column does", all(abs(at[a] - at[b]) < 1 for a, b in pairs), {a: (at[a], at[b]) for a, b in pairs})
        ends = sorted((t[0], t[1]) for t in drawn.texts if t[3] in words and t[5] < 10)
        check(f"{name}: no two names touch", all(ends[i][1] + 3 <= ends[i + 1][0] for i in range(len(ends) - 1)), ends)


section("the header", header_checks)


# 2. A ship ------------------------------------------------------------------------------------------------

def ship_checks():
    for name, draw, _tall, _width, compact in LAYOUTS:
        S = state(SHIP)
        drawn = Drawn(draw, S)
        texts, rects, arcs = drawn.row(0, S, compact)
        said = {t[3]: t[4] for t in texts}
        spans = {round((a[3] + a[4] / 2) % 360): (round(a[4], 1), a[5]) for a in arcs if a[6] == 1.0}
        check(f"{name}: the shield by sides, each as long as it is full, in its colour; the one being hit in red", spans == {
            0: (64.8, CYAN), 180: (36.0, RED), 270: (14.4, RED), 90: (50.4, CYAN)}, spans)
        tracks = {round((a[3] + a[4] / 2) % 360): a[5] for a in arcs if a[6] < 1.0}
        check(f"{name}: ... over what it can be", tracks == {0: CYAN, 180: RED, 270: CYAN, 90: CYAN}, tracks)
        check(f"{name}: the hull as a number, amber at 58", said.get("58") == AMBER, said)
        check(f"{name}: the mode, countermeasures and status", (said.get("SCM"), said.get("6/2"), said.get("FLYING")) == (CYAN, AMBER, CYAN), said)
        check(f"{name}: its alarms", (said.get("THR"), said.get("WPN")) == (DARK, DARK)
              and [tuple(c[4][:3]) for c in chips(rects)[-2:]] == [RED, RED], (said, chips(rects)))
        if not compact:
            check("full: the speed and what is left of the boost, amber when it is little", said.get("214") == TEXT
                  and [(round(r[2], 1), tuple(r[4][:3])) for r in rects if r[3] == 4] == [(34, CYAN), (10.5, AMBER)],
                  (said, [r for r in rects if r[3] == 4]))
            check("full: the ship and where they are stay", said.get("GLADIUS") == DIM and "Pyro \u203a Ruin Station" in said and "euw1b-230" in said, said)
        else:
            check("compact: no room for the ship, the place nor the shard", not {"GLADIUS", "Pyro \u203a Ruin Station", "euw1b-230", "214"} & set(said), said)


section("a ship", ship_checks)


def variety_checks():
    def row(p, compact=False):
        S = state(p)
        texts, rects, arcs = Drawn(compact_panel if compact else panel, S).row(0, S, compact)
        return {t[3]: t[4] for t in texts}, rects, arcs

    said, _rects, _arcs = row(pilot(combat=fight(mode="NAV", speed=1012, cm=(40, 12), alarms=())))
    check("NAV is amber, for its shields are down; thousands have their comma; plenty of countermeasures are no alarm",
          (said.get("NAV"), said.get("1,012"), said.get("40/12")) == (AMBER, TEXT, DIM), said)
    check("nine decoys are plenty, eight are few", (row(pilot(combat=fight(cm=(9, 0))))[0].get("9/0"), row(pilot(combat=fight(cm=(8, 9))))[0].get("8/9")) == (DIM, AMBER))
    said = row(pilot(status="QUANTUM", combat=fight(mode="QT", speed=0)))[0]
    check("in quantum there is no speed to tell, as in one's own block", said.get("QT") == CYAN and "--" in said and "0" not in said, said)
    said, rects, _arcs = row(pilot(combat=fight(mode="", alarms=())))
    check("no mode said: no chip", chips(rects) == [], chips(rects))
    said, rects, _arcs = row(pilot(combat=fight(alarms=[("pwr", "major"), ("shld", "major"), ("cool", "minor")])))
    check("two alarms at most, the red ones", "PWR" in said and "SHLD" in said and "COOL" not in said, said)
    said, rects, _arcs = row(pilot(combat=fight(alarms=[("cool", "minor")])))
    check("a minor one is amber", [tuple(c[4][:3]) for c in chips(rects)[-1:]] == [AMBER], chips(rects))
    check("the boost from 35 % up is cyan", [tuple(r[4][:3]) for r in row(pilot(combat=fight(boost=0.35)))[1] if r[3] == 4] == [CYAN, CYAN])
    check("an empty one is only its track", len([r for r in row(pilot(combat=fight(boost=0.0)))[1] if r[3] == 4]) == 1)
    for hull, color in ((1.0, TEXT), (0.8, GREEN), (0.3, RED)):
        said = row(pilot(hull=hull, combat=fight()))[0]
        check(f"the hull at {hull * 100:.0f} is {color}", said.get(f"{hull * 100:.0f}") == color, said)
    arcs = row(pilot(faces=(0.5,), combat=fight(hit=None)))[2]
    check("one shield all around is a ring", [(round(a[4]), a[5]) for a in arcs] == [(360, CYAN), (180, AMBER)], arcs)
    arcs = row(pilot(faces=(0.5,), combat=fight(hit=0)))[2]
    check("... red when it is hit", {a[5] for a in arcs} == {RED}, arcs)
    arcs = row(pilot(faces=(), combat=fight(hit=2)))[2]
    check("a ship without shields has a dim ring", [(round(a[4]), a[5]) for a in arcs] == [(360, DIM)], arcs)
    arcs = row(pilot(faces=(0.0, 0.0, 0.0, 0.0), combat=fight(mode="NAV")))[2]
    check("shields that are down are four empty sides", len(arcs) == 4 and all(a[6] < 1.0 for a in arcs), arcs)
    check("... in the colour of what is not there, never red", {a[5] for a in arcs} == {CYAN}, arcs)

    def sides(arcs):
        """What is drawn of each side: {angle: [(span, colour, alpha)]}, the front at 0."""
        found = {}
        for a in arcs:
            found.setdefault(round((a[3] + a[4] / 2) % 360 / 90) % 4 * 90, []).append((round(a[4], 1), a[5], a[6]))
        return found

    def in_pieces(drawn, count):
        """Bright red and broken, as one's own compass draws a side that is gone."""
        return len(drawn) == count and all(color == RED and alpha == 1.0 and span < 30 for span, color, alpha in drawn)

    for compact in (False, True):
        layout = "compact" if compact else "full"
        for status in ("UNDER FIRE", "MISSILE", "DISABLED"):
            got = sides(row(pilot(status=status, faces=(0.0, 1.0, 1.0, 1.0), combat=fight(hit=None)), compact)[2])
            check(f"{status}: a side that is gone is what one sees first, red and in pieces ({layout})", in_pieces(got[0], 3)
                  and all(color == CYAN for angle in (90, 180, 270) for _span, color, _alpha in got[angle]), got)
        arcs = row(pilot(status="UNDER FIRE", faces=(0.0,), combat=fight(hit=None)), compact)[2]
        check(f"the only shield, gone: a red ring in pieces ({layout})", in_pieces([(round(a[4], 1), a[5], a[6]) for a in arcs], 9), arcs)
        got = sides(row(pilot(status="UNDER FIRE", faces=(1.0, 0.0, 1.0, 1.0), combat=fight(hit=0)), compact)[2])
        check(f"a whole side that is hit does not look like one that is gone ({layout})", (72.0, RED, 1.0) in got[0] and in_pieces(got[180], 3), got)
        arcs = row(pilot(status="UNDER FIRE", faces=(0.0, 1.0, 1.0, 1.0), combat=None), compact)[2]
        check(f"an older app under fire has its lost side in red too ({layout})", in_pieces(sides(arcs)[0], 3), arcs)
    for odd in ((0.5, 0.5), (0.5,) * 8):
        check(f"{len(odd)} sides, from who knows what, do not break it", row(pilot(faces=odd, combat=fight(hit=3)))[2] is not None)


section("all kinds of ships", variety_checks)


# 2026-12-25 (user): in the PVP mode the pilot somebody has targeted shows LOCK, in red.
# It is on for the whole of a fight, so it is no alarm among the others, that tell of
# damage: it goes where the status is, while the status says nothing worse.

def lock_checks():
    for name, draw, _tall, _width, compact in LAYOUTS:
        def row(**more):
            S = state(pilot(**more))
            drawn = Drawn(draw, S)
            texts, rects, arcs = drawn.row(0, S, compact)
            return {t[3]: (round(t[0]), t[4]) for t in texts}, rects, arcs

        for status in ("FLYING", "LANDED", "QUANTUM"):
            calm, calm_rects, calm_arcs = row(status=status, combat=fight())
            said, rects, arcs = row(status=status, combat=fight(lock=True))
            check(f"{name}: {status} and targeted: LOCK, in red, in the place of the status", said.get("LOCK") == (calm[status][0], RED)
                  and status not in said, said)
            check(f"{name}: ... and the rest of the row as it was", (rects, arcs) == (calm_rects, calm_arcs)
                  and {word: at for word, at in said.items() if word != "LOCK"} == {word: at for word, at in calm.items() if word != status}, (said, calm))
        for status in ("UNDER FIRE", "MISSILE", "DISABLED", "DOWN"):
            said, _rects, _arcs = row(status=status, combat=fight(lock=True))
            check(f"{name}: {status} says more than that, and stays", status in said and "LOCK" not in said, said)
        for what, combat in (("nobody has them targeted", fight()), ("a version that says nothing of it", {k: v for k, v in fight().items() if k != "lock"}),
                             ("a version older than this mode", None)):
            said, _rects, _arcs = row(combat=combat)
            check(f"{name}: {what}: the status, as before", "FLYING" in said and "LOCK" not in said, said)
        said, _rects, _arcs = row(status="A STATUS OF ANOTHER VERSION", combat=fight(lock=True))
        check(f"{name}: a status this version does not know stays too", "LOCK" not in said, said)
        for who, p in (("on foot", pilot("Orca", "", "ON FOOT", faces=(), combat={**on_foot(), "lock": True})),
                       ("at the menu", pilot("Away", "", "MENU", faces=(), combat=fight(lock=True)))):
            S = state(p)
            check(f"{name}: {who} there is none", "LOCK" not in Drawn(draw, S).words, Drawn(draw, S).words)
    said = Drawn(panel, state(pilot(combat=fight(lock=True)), view=None)).words
    check("in PVE the rows are as they were", "LOCK" not in said and "FLYING" in said, said)


section("who somebody has targeted", lock_checks)


def own_light_checks():
    def own(level, view, t=40.0, **others):
        """What is drawn, and the filled chips of my own block, with the light at this level."""
        frame = copy.deepcopy(FRAME)
        frame["vehicle"]["state"]["annunciators"] = {"radr": level, **others}
        drawn = Drawn(panel, state(view=view, frame=frame, t=t))
        return drawn, [r for r in drawn.rects if r[3] == 13 and r[1] == 49 and r[4]]

    for view in (None, "pvp"):
        for level, color in (("ANNUNCIATOR_STATE_MAJOR_ON", RED), ("ANNUNCIATOR_STATE_MINOR_ON", AMBER)):
            drawn, lights = own(level, view)
            word = next((t for t in drawn.texts if t[3] == "LOCK"), None)
            check(f"{view or 'pve'}: my own light says LOCK too, in its colour ({level[18:]})", word is not None and "RADR" not in drawn.words
                  and [tuple(r[4][:3]) for r in lights] == [color], (drawn.words, lights))
            check("... whole inside its chip", word is not None and lights and lights[0][0] <= word[0] and word[1] <= lights[0][0] + lights[0][2], (word, lights))
        flashes = {}
        for t in (40.0 + n / 20 for n in range(20)):
            drawn, lights = own("ANNUNCIATOR_STATE_MAJOR_FLASHING", view, t)
            flashes.setdefault(bool(lights), []).append("LOCK" in drawn.words and "RADR" not in drawn.words)
        check(f"{view or 'pve'}: flashing, it says it in both halves of the flash", set(flashes) == {True, False} and all(map(all, flashes.values())), flashes)
        drawn, lights = own("ANNUNCIATOR_STATE_NOMINAL", view)
        check(f"{view or 'pve'}: nobody has me targeted: no light", "LOCK" not in drawn.words and lights == [], (drawn.words, lights))
        drawn, _lights = own("ANNUNCIATOR_STATE_MAJOR_ON", view, thr="ANNUNCIATOR_STATE_MAJOR_ON", misl="ANNUNCIATOR_STATE_MAJOR_ON")
        check(f"{view or 'pve'}: the other lights keep their names", {"THR", "MISL", "LOCK"} <= set(drawn.words), drawn.words)


section("my own light", own_light_checks)


# 3. A person, and who says nothing ----------------------------------------------------------------------------

def person_checks():
    for name, draw, _tall, _width, compact in LAYOUTS:
        def row(p):
            S = state(p)
            texts, rects, arcs = Drawn(draw, S).row(0, S, compact)
            return {t[3]: t[4] for t in texts}, rects, arcs

        said, rects, arcs = row(WALKER)
        check(f"{name}: outside without air: their health, and both things said", said.get("41") == AMBER and said.get("NO AIR") == DARK and said.get("EVA") == TEXT
              and [tuple(c[4][:3]) for c in chips(rects)] == [AMBER], (said, chips(rects)))
        check(f"{name}: ... with a ring as long as their health", [(round(a[4]), a[5]) for a in arcs] == [(360, GREEN), (148, AMBER)], arcs)
        said, rects, _arcs = row(pilot("Juno", "", "SEATED", faces=(), combat=on_foot(crew="Gunner")))
        check(f"{name}: a gunner", said.get("SEATED") == DIM and said.get("Gunner") == TEXT and said.get("100") == TEXT and chips(rects) == [], said)
        said, rects, arcs = row(pilot("Pell", "", "DOWN", faces=(), health=0.0, combat=None))
        check(f"{name}: down: nothing but that", said.get("0") == RED and said.get("DOWN") == RED and chips(rects) == [] and len(arcs) == 1, (said, arcs))
        said, rects, arcs = row(pilot("Old", combat=None))
        check(f"{name}: an older version: shields, hull and status, and nothing made up", said.get("58") == AMBER and "FLYING" in said and chips(rects) == []
              and len(arcs) == 8 and not {"SCM", "0", "0/0", "--"} & set(said) and not [r for r in rects if r[3] == 4], (said, rects))
        missing = pilot("Older")
        del missing["combat"]
        check(f"{name}: ... also when its row says nothing at all of it", "58" in row(missing)[0])
        for status in ("MENU", "LOADING"):
            said, rects, arcs = row(pilot("Away", "", status, faces=(), combat=None))
            check(f"{name}: {status}: neither shields nor numbers", arcs == [] and chips(rects) == [] and not [w for w in said if w.isdigit()], (said, arcs))
    check("SEATED is said as ON FOOT is", STATUS_COLORS.get("SEATED") == DIM)


section("a person", person_checks)


# 4. Everything in its place ---------------------------------------------------------------------------------------

def place_checks():
    long_ship = pilot("WWWWWWWWWWWWWWWWWWWW", "WWWWWWWWWWWWWWWW WWWWWW", "UNDER FIRE", faces=(1.0,) * 4, hull=1.0, location="W" * 90, crime_stat=5, armistice=True,
                      shard="W" * 60,
                      combat=fight(speed=9999, boost=1.0, cm=(999, 999), alarms=[("shld", "major"), ("cool", "major")], hit=0))
    long_person = pilot("WWWWWWWWWWWWWWWWWWWW", "", "W" * 40, faces=(), health=100.0, location="W" * 90, combat=on_foot(eva=True, air=False, crew="W" * 40))
    for name, draw, _tall, width, compact in LAYOUTS:
        for who, p in (("a ship", long_ship), ("a person", long_person)):
            S = state(p)
            texts, rects, arcs = Drawn(draw, S).row(0, S, compact)
            boxes = [(t[0], t[1], t[3]) for t in texts if not any(c[0] <= t[0] and t[1] <= c[0] + c[2] for c in chips(rects))]
            boxes += [(c[0], c[0] + c[2], "chip") for c in chips(rects)] + [(r[0], r[0] + r[2], "bar") for r in rects if r[3] == 4][:1]
            boxes += [(a[0] - a[2], a[0] + a[2], "compass") for a in arcs[:1]]
            boxes.sort()
            clash = [(a, b) for a, b in zip(boxes, boxes[1:]) if a[1] > b[0] + 0.5]
            check(f"{name}: with everything as long as it can be, nothing of {who} touches the next thing", not clash, clash)
            check(f"{name}: ... nor leaves the panel", boxes[0][0] >= 8 and boxes[-1][1] <= width - 8, (boxes[0], boxes[-1]))


section("everything in its place", place_checks)


# 5. When it is drawn again --------------------------------------------------------------------------------------------

def changes_checks():
    base = fight(alarms=[("thr", "major")])

    def redraws(before, after, view="pvp", compact=False, **second):
        changes = Changes(compact)
        both = {key: second.pop(key) for key in ("ship",) if key in second}
        one, two = state(pilot(combat=before, **both), view=view), state(pilot(combat=after, **both, **second), view=view)
        changes.visible(one)
        return changes.visible(two)

    others = {"mode": "NAV", "speed": 215, "boost": 0.5, "cm": (5, 2), "alarms": [("thr", "minor")], "hit": 2, "lock": True}
    check("the same again draws nothing", not redraws(base, copy.deepcopy(base)))
    got = {key: redraws(base, {**base, key: value}) for key, value in others.items()}
    check("each thing it shows draws it again when it changes", all(got.values()), got)
    got = {key: redraws(on_foot(), {**on_foot(), key: value}, ship="") for key, value in (("eva", True), ("air", False), ("crew", "Gunner"))}
    check("... also of a person", all(got.values()), got)
    check("the first news of a pilot draws it", redraws(None, base))
    check("a boost that moves less than the eye sees does not", not redraws(base, {**base, "boost": 0.312}))
    check("a third alarm, which does not show, does not", not redraws({**base, "alarms": [("thr", "major"), ("wpn", "major")]},
                                                                             {**base, "alarms": [("thr", "major"), ("wpn", "major"), ("cool", "minor")]}))
    got = {key: redraws(base, {**base, key: value}, compact=True) for key, value in others.items()}
    check("the compact layout has neither speed nor boost: they do not draw it", got == {key: key not in ("speed", "boost") for key in others}, got)

    def locked(before, after, status):
        changes = Changes()
        changes.visible(state(pilot(status=status, combat={**base, "lock": before})))
        return changes.visible(state(pilot(status=status, combat={**base, "lock": after})))

    got = {status: (locked(False, True, status), locked(True, False, status), locked(True, True, status)) for status in ("LANDED", "UNDER FIRE", "DISABLED")}
    check("LOCK draws the row when it comes and when it goes, and not under a status that hides it", got == {
        "LANDED": (True, True, False), "UNDER FIRE": (False, False, False), "DISABLED": (False, False, False)}, got)

    def hull(before, after, view="pvp"):
        changes = Changes()
        changes.visible(state(pilot(hull=before, combat=base), view=view))
        return changes.visible(state(pilot(hull=after, combat=base), view=view))

    check("the hull is a number here: one that changes draws it", hull(0.75, 0.77) and not hull(0.7501, 0.7503))
    check("... and so does its colour", hull(0.8996, 0.9004))
    check("... while in PVE it is a bar, as before", not hull(0.75, 0.77, view=None))
    changes = Changes()
    changes.visible(state(pilot(status="MENU", hull=0.75, combat=base)))
    check("at the main menu nothing of it shows: nothing of it draws",
          not changes.visible(state(pilot(status="MENU", hull=0.77, combat={**base, "speed": 999, "hit": 3}))))
    check("a mission does not: it is not there", not redraws(base, base, mission=("ANOTHER", "ONE")))
    got = {key: redraws(base, {**base, key: value}, view=None) for key, value in others.items()}
    check("in PVE none of it draws anything", not any(got.values()), got)
    check("... and a mission does", redraws(base, base, view=None, mission=("ANOTHER", "ONE")))
    other = copy.deepcopy(FRAME)
    other["actor"]["state"]["tracked_contract"]["details"]["title"] = "MY NEXT MISSION"
    got = {}
    for view in (None, "pvp"):
        changes = Changes()
        changes.visible(state(SHIP, view=view))
        got[view] = changes.visible(state(SHIP, view=view, frame=other))
    check("my own mission draws PVE again, and not PVP", got == {None: True, "pvp": False}, got)
    changes, S = Changes(), state(SHIP, view=None)
    changes.visible(S)
    S.view = "pvp"
    check("changing the mode draws it again", changes.visible(S))


section("when it is drawn again", changes_checks)
finish()
