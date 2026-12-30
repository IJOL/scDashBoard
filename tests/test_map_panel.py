r"""Tests for the map as the overlay draws it (helpers.overlay.map_panel): the band under the
pilots, its marks with their names, the list beside it, and what the panel makes of its height.

Run from the project root:  .venv\Scripts\python.exe tests\test_map_panel.py

The canvas is the real one with every stroke written down (tests/drawn.py). The pilots are
invented and nothing is shown on the screen.
"""

import copy
import random
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.core import config_utils  # noqa: E402

_OWN = tempfile.TemporaryDirectory(prefix="scdash-settings-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the player's own settings

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]".replace("\n", " ") if detail != "" else "")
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


from drawn import Drawn  # noqa: E402
from helpers.atlas.spots import Spot, far  # noqa: E402
from helpers.overlay.canvas import Picture  # noqa: E402
from helpers.overlay.panel import (  # noqa: E402
    AMBER, CW, DARK, DIM, GREEN, STATUS_COLORS, TEXT, W, Changes, box_rect, compact_height, compact_panel, height, panel, settled_height,
)
from helpers.overlay.state import Tracker  # noqa: E402
from small_atlas import R  # noqa: E402

try:
    from helpers.overlay.map_view import WHOLE, Frame, MapShown, Mark, Row
except ImportError as error:
    check("helpers.overlay.map_view is there", False, error)
    finish()

LAYOUTS = (("full", panel, W, 252, (10, 480, 240)), ("compact", compact_panel, CW, 262, (10, 400, 200)))  # name, draw, width, the band's height, the map in it: x, w, h


def spot(name, longitude, latitude, body="Nyx1"):
    import math
    a, b = math.radians(longitude), math.radians(latitude)
    return Spot(body, name, (R * math.cos(b) * math.cos(a), R * math.cos(b) * math.sin(a), R * math.sin(b)))


CONTRACT = Row(Mark("contract", "Padre's Storage", "your contract", spot("Padre's Storage", 250, -5)), 918.0)
VEXA = Row(Mark("pilot", "Vexa_Nova", "Liberated Stronghold Illyana", spot("x", 170, 40), "LANDED"), 1505.0)
IRON = Row(Mark("pilot", "IronKestrel", "Covalex Town W1ZW93", spot("x", 352, 42), "UNDER FIRE"), 2756.2)
LOST = Row(Mark("pilot", "OldManOrca", "somewhere on Nyx I", Spot("Nyx1", "Nyx I", None), "ON FOOT"), None)
MEET = Row(Mark("meet", "Drury's Capital", "Meet, says Vexa_Nova", spot("Drury's Capital", 99, -40)), 1201.0)
ME = Row(Mark("me", "Covalex Hub G7DD04", "you", spot("Covalex Hub G7DD04", 199, -43)), None)
ROWS = (CONTRACT, VEXA, IRON, MEET, ME)
BLUE = Picture(2, 1, bytes((90, 40, 20, 255)) * 2)


def state(shown=None, pilots=2, chat=False, view="pve", event=False):
    """The overlay's state on foot, with `shown` as its map (none: it is closed)."""
    tracker = Tracker()
    tracker.set_participants([{"handle": f"Pilot_{n}", "shard": "", "ship": "TITAN", "faces": [1.0] * 4, "hull": 1.0, "health": 100.0, "status": "LANDED", "mission": None,
                               "location": "Nyx", "crime_stat": 0, "armistice": False, "game_mode": "SC_Default", "combat": None, "follow": "", "did": (), "goal": None, "spot": None} for n in range(pilots)])
    if chat:
        tracker.add_chat("Pilot_0", "over here", 39.0)
    if event:
        tracker.add_event("kill", "Drake Buccaneer", 39.0)
    S = tracker.update(copy.deepcopy({"game": {"state": "GAME_STATE_IN_GAME"}, "actor": {"vitals": {"health": {"current": 100.0, "max": 100.0}}, "state": {
        "player_name": "Demo_Pilot", "locomotion": "ACTOR_LOCOMOTION_STATE_ON_FOOT", "location": {"hierarchy": [{"id": "Nyx1", "display_name": "Nyx I"}]}}}}), 40.0)
    S.view, S.wall, S.map = view, None, shown
    return S


def shown(rows=ROWS, frame=WHOLE, picture=BLUE, elsewhere=("Tamsin_Rook (Nyx)",), **more):
    return MapShown(**{"body": "Nyx1", "title": "Nyx I", "frame": frame, "rows": tuple(rows), "elsewhere": tuple(elsewhere), "picture": picture, "note": "", **more})


def band_top(draw, S):
    """Where the band begins: under the pilots."""
    closed = copy.copy(S)
    closed.map = None
    return settled_height(closed, compact=draw is compact_panel) - 18  # the event's line, 18 px, is the last thing


# 1. The room it takes ------------------------------------------------------------------------------------------

def height_checks():
    for name, draw, _width, tall, _box in LAYOUTS:
        compact = draw is compact_panel
        for view in ("pve", "pvp"):
            closed, opened = state(view=view), state(shown(), view=view)
            check(f"the map takes its band and no more ({name}, {view})", height(opened, compact) - height(closed, compact) == tall and settled_height(opened, compact) - settled_height(closed, compact) == tall,
                  (height(opened, compact), height(closed, compact)))
            for what, extra in (("a message", dict(chat=True)), ("an event", dict(event=True))):
                a, b = Drawn(draw, state(view=view, **extra)), Drawn(draw, state(shown(), view=view, **extra))
                words = "over here" if extra.get("chat") else "Destroyed Drake Buccaneer"
                check(f"{what} goes under the map, which does not move for it ({name}, {view})", b.place(words)[2] - a.place(words)[2] == tall and
                      [i[2] for i in b.images] == [i[2] for i in Drawn(draw, opened).images], (a.place(words), b.place(words)))
        writing = [state(), state(shown())]
        for S in writing:
            S.writing = True
        check(f"the line that is written goes under it too ({name})", box_rect(writing[1], compact)[1] - box_rect(writing[0], compact)[1] == tall)
        plain, never = state(), state()
        del never.map
        check(f"closed, all is as it was ({name})", Drawn(draw, plain).strokes == Drawn(draw, never).strokes and height(plain, compact) == height(never, compact))


# 2. The map and its marks ------------------------------------------------------------------------------------------

def shapes(drawn, x, y):
    """What is drawn around that point: (kind, colour)."""
    out = [("diamond" if len(points) == 4 and len({round(px) for px, _py in points}) == 3 and max(py for _px, py in points) - y > 4 and y - min(py for _px, py in points) > 4 and
            abs(sum(px for px, _py in points) / 4 - x) < 0.6 and abs(sum(py for _px, py in points) / 4 - y) < 0.6 else "arrow", tuple(fill[:3]))
           for points, fill, _stroke in drawn.polys if fill and abs(sum(px for px, _py in points) / len(points) - x) < 2.5 and abs(sum(py for _px, py in points) / len(points) - y) < 4]
    return out + [("disc" if fill else "ring", tuple((fill or stroke)[:3])) for cx, cy, r, fill, stroke in drawn.circles if abs(cx - x) < 0.6 and abs(cy - y) < 0.6 and r > 2]


def map_checks():
    for name, draw, width, _tall, (left, w, h) in LAYOUTS:
        S = state(shown())
        top = band_top(draw, S) + 6
        drawn = Drawn(draw, S)
        check(f"the picture fills the map ({name})", drawn.images == [(BLUE, left, top, w, h)], drawn.images)
        check(f"... with an edge around ({name})", any(r[:4] == (left, top, w, h) and r[4] is None and r[5] for r in drawn.rects))
        places = {"contract": (250 / 360, 0.5 + 5 / 180), "landed": (170 / 360, 0.5 - 40 / 180), "fire": (352 / 360, 0.5 - 42 / 180), "meet": (99 / 360, 0.5 + 40 / 180), "me": (199 / 360, 0.5 + 43 / 180)}
        wanted = {"contract": ("diamond", AMBER), "landed": ("disc", STATUS_COLORS["LANDED"]), "fire": ("disc", STATUS_COLORS["UNDER FIRE"]), "meet": ("ring", GREEN), "me": ("arrow", TEXT)}
        for what, (x, y) in places.items():
            found = shapes(drawn, left + x * w, top + y * h)
            check(f"the mark is where its place is, with its own shape and colour ({name}, {what})", wanted[what] in found, (wanted[what], found))
        labels = {t[3]: t for t in drawn.texts if t[5] == 10.5 and top <= t[2] <= top + h and t[1] <= left + w}
        check(f"each with its name beside it ({name})", {"Padre's Storage", "Vexa_Nova", "IronKestrel", "MEET", "YOU"} <= set(labels), sorted(labels))
        iron = labels.get("IronKestrel")
        check(f"... at the other side near the edge ({name})", iron is not None and iron[1] < left + 352 / 360 * w, iron)
        check(f"... on a dark ground that lets it be read ({name})", all(any(r[4] and tuple(r[4][:3]) == DARK and r[0] <= t[0] and t[1] <= r[0] + r[2] and r[1] < t[2] <= r[1] + r[3] for r in drawn.rects)
              for t in labels.values()), labels)
        far = Drawn(draw, state(shown(frame=Frame(250.0, -5.0, 6.0))))
        found = {t[3] for t in far.texts if t[5] == 10.5 and top <= t[2] <= top + h and t[1] <= left + w}
        check(f"what the frame leaves out is not on the map ({name})", "Padre's Storage" in found and "Vexa_Nova" not in found and "YOU" not in found, found)
        check(f"... and what it has in its middle is in its middle ({name})", ("diamond", AMBER) in shapes(far, left + w / 2, top + h / 2))
        lost = Drawn(draw, state(shown(rows=(LOST,))))
        check(f"one who is only somewhere on the planet has no mark ({name})", not [c for c in lost.circles if top < c[1] < top + h and c[0] < left + w and c[2] > 2], lost.circles)
        empty = Drawn(draw, state(shown(picture=None)))
        check(f"without its picture the map is there, with a grid to go by ({name})", empty.images == [] and len([s for s in empty.strokes if s[0] == "line" and top <= s[2] <= top + h and s[1] >= left and s[3] <= left + w]) >= 6 and
              ("diamond", AMBER) in shapes(empty, left + 250 / 360 * w, top + (0.5 + 5 / 180) * h))
        none = Drawn(draw, state(MapShown(note="The map opens on your contract's planet, or on yours")))
        said = next((t for t in none.texts if "planet" in t[3]), None)
        check(f"with nothing to show it says why, inside the map ({name})", none.images == [] and said is not None and left < said[0] and said[1] < left + w and top < said[2] < top + h, said)

        # many marks close together
        rng, wrong = random.Random(3), []
        for _ in range(60):
            rows = [Row(Mark("pilot", f"Pilot_Of_Some_Name_{n}"[: rng.randint(6, 21)] + str(n), "somewhere", spot("x", rng.uniform(150, 210), rng.uniform(-30, 30)), "LANDED"), 9.0) for n in range(8)]
            drawn = Drawn(draw, state(shown(rows=[CONTRACT, *rows, ME])))
            words = [t for t in drawn.texts if t[5] == 10.5 and top - 2 <= t[2] <= top + h + 2 and t[1] <= left + w + 2 and t[0] >= left - 2 and t[2] < top + h]
            boxes = [(t[0], t[2] - 9, t[1], t[2] + 2) for t in words]
            if any(b[0] < left or b[2] > left + w or b[1] < top or b[3] > top + h for b in boxes):
                wrong.append("a name leaves the map")
            if any(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3] for n, a in enumerate(boxes) for b in boxes[n + 1:]):
                wrong.append("two names touch")
            if not words:
                wrong.append("no name at all")
            if len([c for c in drawn.circles if c[2] == 4 and top < c[1] < top + h and c[0] < left + w]) != 8:
                wrong.append("a mark is missing")
        check(f"in a crowd every mark is there, and the names that fit without touching ({name})", wrong == [], sorted(set(wrong)))


# 3. The list ------------------------------------------------------------------------------------------------------------

def list_checks():
    S = state(shown())
    top, x0, x1 = band_top(panel, S), 508, W - 12
    drawn = Drawn(panel, S)
    beside = sorted((t for t in drawn.texts if t[0] >= 500 and t[2] > top), key=lambda t: (t[2], t[0]))
    words = [t[3] for t in beside]
    check("the list beside the map: the planet, and what each mark is", words[:2] == ["NYX I", "from you"] and [w for w in words if w in {r.mark.name for r in ROWS}] == [r.mark.name for r in ROWS], words)
    check("... with who or what it is under each", all(drawn.place(r.mark.note)[2] == next(t for t in beside if t[3] == r.mark.name)[2] + 14 and drawn.color(r.mark.note) == DIM for r in ROWS), words)
    check("... and how far at the right", all(abs(drawn.place(far(r.km))[1] - x1) < 1 and drawn.place(far(r.km))[2] == next(t for t in beside if t[3] == r.mark.name)[2] for r in ROWS if r.km is not None))
    check("... each with its mark before it", all(wanted in shapes(drawn, 514, next(t for t in beside if t[3] == r.mark.name)[2] - 4) for r, wanted in zip(ROWS, (
        ("diamond", AMBER), ("disc", STATUS_COLORS["LANDED"]), ("disc", STATUS_COLORS["UNDER FIRE"]), ("ring", GREEN), ("arrow", TEXT)))), [shapes(drawn, 514, t[2] - 4) for t in beside])
    last = beside[-1]
    check("who is elsewhere is at its foot", last[3] == "Not here: Tamsin_Rook (Nyx)" and last[2] < top + 250, last)
    check("without a distance to say, nothing is measured from me", "from you" not in Drawn(panel, state(shown(rows=(LOST, ME)))).words)

    many = [Row(Mark("pilot", f"Pilot_{n}", "somewhere on Nyx I", Spot("Nyx1", "Nyx I", None), "LANDED"), None) for n in range(9)]
    for elsewhere in ((), ("Tamsin_Rook (Nyx)",), tuple(f"A_Pilot_With_A_Long_Name_{n} (Port Tressler)" for n in range(6))):
        drawn = Drawn(panel, state(shown(rows=many, elsewhere=elsewhere)))
        beside = [t for t in drawn.texts if t[0] >= 500 and t[2] > top]
        names = [t[3] for t in beside if t[3].startswith("Pilot_")]
        foot = max(beside, key=lambda t: t[2])
        check(f"more than there is room for: the first ones, and how many are left ({len(elsewhere)} elsewhere)", names == [f"Pilot_{n}" for n in range(len(names))] and 5 <= len(names) <= 6 and
              f"+{9 - len(names)} more" in foot[3] and (not elsewhere or "Not here: " in foot[3] or len(elsewhere) > 3), (names, foot[3]))
        check(f"... and all of it inside ({len(elsewhere)} elsewhere)", all(x0 - 1 <= t[0] and t[1] <= x1 + 1 and t[2] <= top + 249 for t in beside), [(round(t[0]), round(t[1]), t[2], t[3]) for t in beside if t[1] > x1 + 1])

    long = Row(Mark("contract", "Shubin Mining Facility SCD-1 of the North, by the Lake of the Old Lighthouse", "your contract, with words that go on for longer than there is room for them in here", spot("x", 10, 10)), 12345.0)
    drawn = Drawn(panel, state(shown(rows=(long, ME))))
    beside = sorted(t for t in drawn.texts if t[0] >= 500 and t[2] > top)
    check("long names are cut before the distance", all(a[1] <= b[0] for a in beside for b in beside if a is not b and a[2] == b[2] and a[0] < b[0]) and all(t[1] <= x1 + 1 for t in beside) and
          any(t[3].startswith("Shubin") and t[3].endswith("...") for t in beside), [(round(t[0]), round(t[1]), t[3]) for t in beside])

    # the compact one
    S = state(shown())
    top = band_top(compact_panel, S)
    drawn = Drawn(compact_panel, S)
    under = sorted((t for t in drawn.texts if t[2] > top + 206), key=lambda t: (t[2], t[0]))
    check("compact: the three nearest under the map, with how far", [t[3] for t in under] == ["Padre's Storage", "918 km", "Drury's Capital", "1,201 km", "Vexa_Nova", "1,505 km"], [t[3] for t in under])
    check("... inside the band", under[-1][2] <= top + 260 and all(abs(t[1] - (CW - 12)) < 1 for t in under[1::2]), under[-1])
    check("... and nobody else", "NYX I" not in drawn.words and not [w for w in drawn.words if w.startswith("Not here")])


def hand_checks():
    """What is drawn while the map is held."""
    from helpers.overlay.map_hand import Button
    from helpers.overlay.map_panel import button_rects
    names = ("map_prev", "map_auto", "map_next", "map_minus", "map_plus", "map_meet", "map_here")
    for name, draw, width, _tall, (left, w, h) in LAYOUTS:
        for planet in ("NYX I", "MICROTECH", "A PLANET OF A NAME THAT NOBODY HAS EVER WRITTEN"):
            says = ("\u2039", planet, "\u203a", "\u2212", "+", "MEET: JOIN A GROUP", "I AM HERE")
            S = state(shown(buttons=tuple(Button(*one) for one in zip(names, says))))
            rects, drawn, top = button_rects(S.map, width), Drawn(draw, S), band_top(draw, S)
            boxes = list(rects.values())
            check(f"the map's buttons are inside it, over none of the others ({name}, {planet[:9]})", all(left <= x and x + bw <= left + w and 6 <= y and y + bh <= 6 + h for x, y, bw, bh in boxes) and
                  not [1 for n, a in enumerate(boxes) for b in boxes[n + 1:] if a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]], rects)
            check(f"... drawn where they are clicked ({name}, {planet[:9]})", all(any(r[:4] == (x, top + y, bw, bh) for r in drawn.rects) for x, y, bw, bh in boxes) and {"MEET: JOIN A GROUP", "I AM HERE", "+"} <= set(drawn.words))
        S = state(shown(hint="How Daymar turns is not known yet: with Alt+Shift, click the place where you are, and I AM HERE"))
        top = band_top(draw, S) + 6
        drawn = Drawn(draw, S)
        lines = [t for t in drawn.texts if t[4] == AMBER and t[5] == 11 and t[2] > top]
        check(f"the line at its foot is whole, and inside ({name})", " ".join(t[3] for t in lines) == S.map.hint and all(left < t[0] and t[1] < left + w and t[2] < top + h for t in lines), lines)
        picked = Row(Mark("place", "Rahaman's Survey Site", "Survey site", spot("x", 60, 10)), 5000.0)
        S = state(shown(rows=(picked, *ROWS), ring=picked.mark.spot.km))
        drawn = Drawn(draw, S)
        x, y = left + 60 / 360 * w, top + (0.5 - 10 / 180) * h
        check(f"the place that was picked has a ring around it and its name, and heads the list ({name})", [c for c in drawn.circles if abs(c[0] - x) < 1 and abs(c[1] - y) < 1 and c[2] == 9] and
              drawn.words.count("Rahaman's Survey Site") == 2 and (draw is panel or [t[3] for t in sorted((t for t in drawn.texts if t[2] > top + 200), key=lambda t: (t[2], t[0]))][:2] ==
                                                                  ["Rahaman's Survey Site", "5,000 km"]), drawn.words[-12:])


def crowd_checks():
    """A line of peers' names may be thousands of letters long: it is cut without measuring each letter."""
    from helpers.overlay.canvas import GdipCanvas
    from helpers.overlay.panel import fit
    canvas, asked = GdipCanvas(100, 20), []
    measured = types.SimpleNamespace(text_width=lambda words, size, weight=400: asked.append(words) or canvas.text_width(words, size, weight))
    long = ", ".join(f"{'Wm' * 30}{n:02} (somewhere far away)" for n in range(63))
    cut = fit(measured, long, 10.5, 320, 600)
    check("a line of five thousand letters is cut with a few looks", len(asked) <= 20 and cut.endswith("...") and canvas.text_width(cut, 10.5, 600) <= 320 < canvas.text_width(long[:len(cut) - 2] + "...", 10.5, 600), (len(asked), cut))
    rng, wrong = random.Random(3), []
    for _ in range(300):
        words = "".join(rng.choice("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ  .,'-\u00e1\u00f1") for _ in range(rng.randint(0, 40)))
        width, size, weight = rng.uniform(0, 260), rng.choice((10, 10.5, 12, 13)), rng.choice((400, 600, 700))
        plain = words
        if canvas.text_width(words, size, weight) > width:
            while plain and canvas.text_width(plain + "...", size, weight) > width:
                plain = plain[:-1]
            plain = plain.rstrip() + "..."
        if fit(canvas, words, size, width, weight) != plain:
            wrong.append((words, fit(canvas, words, size, width, weight), plain))
    check("... at the same letter as looking at them one by one", not wrong, (len(wrong), wrong[:2]))


# 4. When it is drawn ------------------------------------------------------------------------------------------------------

def redraw_checks():
    def draws(before, after, compact=False):
        changes = Changes(compact)
        changes.visible(before)
        after.t = before.t + 1
        return changes.visible(after)
    for compact in (False, True):
        name = "compact" if compact else "full"
        check(f"nothing new, nothing drawn ({name})", not draws(state(shown()), state(shown()), compact))
        check(f"opening it and closing it are drawn ({name})", draws(state(), state(shown()), compact) and draws(state(shown()), state(), compact))
        check(f"the picture that comes is ({name})", draws(state(shown(picture=None)), state(shown()), compact) and draws(state(shown()), state(shown(picture=Picture(1, 1, bytes(4)))), compact))
        check(f"... another frame ({name})", draws(state(shown()), state(shown(frame=Frame(10.0, 0.0, 2.0))), compact))
        check(f"... a mark that moves, or another status ({name})", draws(state(shown()), state(shown(rows=(CONTRACT, VEXA._replace(mark=VEXA.mark._replace(spot=spot("x", 171, 40))), IRON, MEET, ME))), compact) and
              draws(state(shown()), state(shown(rows=(CONTRACT, VEXA._replace(mark=VEXA.mark._replace(status="DOWN")), IRON, MEET, ME))), compact))
        check(f"... and why there is none ({name})", draws(state(MapShown(note="a")), state(MapShown(note="b")), compact))
    check("the tallest compact panel and the full one are measured alike", compact_height(state(shown())) == height(state(shown()), compact=True))


for title, body in (("the room", height_checks), ("the map", map_checks), ("the list", list_checks), ("the hand", hand_checks), ("a crowd", crowd_checks), ("the redraws", redraw_checks)):
    section(title, body)
finish()
