r"""Tests for the overlay's line about the orders of a group: what it says, where it goes, and
when it is drawn again.

Run from the project root:  .venv\Scripts\python.exe tests\test_overlay_orders.py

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

from overlay_fakes import fresh, overlay, pilot  # noqa: E402

from helpers.overlay.canvas import GdipCanvas  # noqa: E402
from helpers.overlay.panel import (  # noqa: E402
    AMBER, BITMAP_H, CHAT_MAX_H, CW, CYAN, DIM, GREEN, HMAX, RED, ROW_H, TEXT, W, Changes, box_rect, compact_height, compact_panel,
    height, panel, settled_height,
)
from helpers.overlay.state import Tracker  # noqa: E402
from helpers.services.orders_desk import DeskState  # noqa: E402

try:
    from helpers.overlay.panel import ORDERS_H, WAY_H  # noqa: E402
except ImportError as exc:
    check("the overlay has a line for the orders", False, f"{type(exc).__name__}: {exc}")
    finish()

FRAME = {
    "header": {"sequence": "1"},
    "game": {"state": "GAME_STATE_IN_GAME", "debug": {"shard_id": "pub_euw1b_13459838_230"}},
    "actor": {"vitals": {"health": {"current": 100.0}}, "state": {"player_name": "Me"}},
}
AT_MENU = {"header": {"sequence": "1"}, "game": {"state": "GAME_STATE_FRONT_END"}}
LAYOUTS = (("full", panel, height, W), ("compact", compact_panel, compact_height, CW))
NOW = 1_798_000_000_000
KEYS = "Alt+Shift+Delete"
MEMBER = {"role": "member", "group": "Night Ops", "following": True, "place": 2, "count": 6}
CREATOR = {"role": "creator", "group": "Night Ops", "following": True, "place": 0, "count": 6, "others": 5,
           "followers": tuple((f"P{n}", f"{n:08x}") for n in range(5))}


def desk(ago=None, lasts=0.0, order="Emote salute", did="", now=NOW, **known):
    """The desk's state, with an order whose moment was `ago` seconds ago (under zero: is to come) and that `lasts`."""
    if ago is not None:
        known.update(order=order, order_id="a", by="Demo_Pilot", at_ms=round(NOW - ago * 1000), ends_ms=round(NOW + (lasts - ago) * 1000), did=did)
    return DeskState(**known, now=lambda: now)


def state(orders=None, pilots=2, view="pve", frame=FRAME, keys=KEYS, chat=(), now=100.0):
    tracker = Tracker()
    for who, words in chat:
        tracker.add_chat(who, words, now - 1)
    tracker.set_participants([pilot(number) for number in range(pilots)])
    S = tracker.update(copy.deepcopy(frame), now)
    S.view, S.orders, S.orders_keys = view, orders, keys
    return S


class Drawn:
    """A real canvas that writes down every word: (left, right, baseline, words, colour)."""

    def __init__(self, draw, S):
        self.canvas = GdipCanvas(W, BITMAP_H)
        self.texts, self.rects = [], []
        self.canvas.begin()
        draw(self, S)
        self.canvas.end()

    def text(self, x, y, s, size, color, align="l", weight=400, **more):
        width = self.canvas.text_width(s, size, weight)
        left = x - (width if align == "r" else width / 2 if align == "c" else 0)
        self.texts.append((left, left + width, y, s, tuple(color[:3])))
        self.canvas.text(x, y, s, size, color, align, weight, **more)

    def rect(self, x, y, w, h, *how):
        self.rects.append((x, y, w, h))
        self.canvas.rect(x, y, w, h, *how)

    def __getattr__(self, name):
        return getattr(self.canvas, name)

    def line(self, x1, y1, x2, y2, *how):
        self.canvas.line(x1, y1, x2, y2, *how)


def top_of_line(S, tall):
    """Where the line begins: under the pilots, the last thing before the messages and the event."""
    return tall(S) - ORDERS_H - (tall(state()) - tall_without_event(tall))


def tall_without_event(tall):
    return tall(state()) - 3


def says(draw, tall, S):
    """[(words, colour)] of the line, and what stands out behind it."""
    drawn, plain = Drawn(draw, S), Drawn(draw, state(None))
    top = tall_without_event(tall)
    line = sorted(text for text in drawn.texts if top < text[2] <= top + ORDERS_H)
    lit = [rect for rect in drawn.rects if rect not in plain.rects and top <= rect[1] < top + ORDERS_H]
    return [(text[3], text[4]) for text in line], lit, line


def words():
    mark = ("\u25c6", CYAN)
    for name, draw, tall, width in LAYOUTS:
        them = " them" if width == W else ""
        stop, follow = (f"{KEYS} stops{them}", DIM), (f"{KEYS} follows{them}", DIM)
        takes = ("Night Ops takes orders", TEXT)
        cases = {
            "a member, and which one": (desk(**MEMBER), [mark, takes, ("\u00b7 you are 3 of 6", DIM), stop]),
            "one with no number yet": (desk(**{**MEMBER, "place": None, "count": 0}), [mark, takes, stop]),
            "one that has stopped": (desk(**{**MEMBER, "following": False}), [mark, ("Orders stopped", AMBER), ("\u00b7 Night Ops", DIM), follow]),
            "one that has stopped with an order on its way": (desk(-1, **{**MEMBER, "following": False}), [mark, ("Orders stopped", AMBER), ("\u00b7 Night Ops", DIM), follow]),
            "an order that comes": (desk(-0.9, **MEMBER), [mark, ("Demo_Pilot:", CYAN), ("Emote salute", TEXT), ("in 1 s", CYAN)]),
            "one with some time left": (desk(-3.2, **MEMBER), [mark, ("Demo_Pilot:", CYAN), ("Emote salute", TEXT), ("in 4 s", CYAN)]),
            "just done": (desk(0.4, did="OK", **MEMBER), [mark, ("Demo_Pilot:", CYAN), ("Emote salute", TEXT), ("done", GREEN)]),
            "just refused": (desk(0.4, did="MAP_INACTIVE", **MEMBER), [mark, ("Demo_Pilot:", CYAN), ("Emote salute", TEXT), ("not available now", AMBER)]),
            "failed": (desk(0.4, did="NOT_CONNECTED", **MEMBER), [mark, ("Demo_Pilot:", CYAN), ("Emote salute", TEXT), ("not connected", RED)]),
            "the game has not said yet": (desk(0.1, **MEMBER), [mark, ("Demo_Pilot:", CYAN), ("Emote salute", TEXT), ("\u2026", DIM)]),
            "three seconds later": (desk(3.1, did="OK", **MEMBER), [mark, takes, ("\u00b7 you are 3 of 6", DIM), stop]),
            "a rhythm under way": (desk(2, lasts=10, order="Lights: run", did="OK", **MEMBER), [mark, ("Demo_Pilot:", CYAN), ("Lights: run", TEXT), stop]),
            "a rhythm that has ended": (desk(12, lasts=10, order="Lights: run", did="OK", **MEMBER), [mark, ("Demo_Pilot:", CYAN), ("Lights: run", TEXT), ("done", GREEN)]),
            "the creator": (desk(**CREATOR), [mark, ("You direct Night Ops", TEXT), ("\u00b7 5 of 5 follow", DIM)]),
            "one whom nobody follows": (desk(**{**CREATOR, "followers": ()}), [mark, ("You direct Night Ops", TEXT), ("\u00b7 nobody follows yet", DIM)]),
            "the creator, with an order on its way": (desk(-0.9, **CREATOR), [mark, ("You direct Night Ops", TEXT), ("\u00b7 5 of 5 follow \u00b7", DIM), ("Emote salute", CYAN), ("in 1 s", CYAN)]),
            "the creator, with a rhythm": (desk(2, lasts=10, order="Lights: run", did="OK", **CREATOR), [mark, ("You direct Night Ops", TEXT), ("\u00b7 5 of 5 follow \u00b7", DIM), ("Lights: run", CYAN), stop]),
            "the creator, and theirs did not get there": (desk(0.4, did="LOST", **CREATOR), [mark, ("You direct Night Ops", TEXT), ("\u00b7 5 of 5 follow \u00b7", DIM), ("Emote salute", CYAN), ("did not get to the group", RED)]),
        }
        for what, (orders, wanted) in cases.items():
            got, lit, _line = says(draw, tall, state(orders))
            if width == CW and what.startswith("the creator, "):  # little room: what matters is still there, in its order
                fine = [colour for _words, colour in got] == [colour for _words, colour in wanted] and got[-1] == wanted[-1] and got[2] == wanted[2]
            else:
                fine = got == wanted
            check(f"{name}: {what}", fine, got)
            stands = what in ("an order that comes", "one with some time left", "just done", "just refused", "failed", "the game has not said yet", "a rhythm under way", "a rhythm that has ended")
            check(f"... and {'stands out' if stands else 'is quiet'}", bool(lit) == stands and all(x >= 0 and x + w <= width for x, _y, w, _h in lit), lit)
        got = [says(draw, tall, state(orders, keys=""))[0][-1] for orders in (desk(**MEMBER), desk(**{**MEMBER, "following": False}))]
        check(f"{name}: with the key off it says where the button is", got == [(f"stop{them} in GROUPS", DIM), (f"follow{them} in GROUPS", DIM)], got)


def long_names():
    wide = {"group": "W" * 32}
    for name, draw, tall, width in LAYOUTS:
        for keys in (KEYS, "Alt+Shift+Page Down", ""):
            for what, orders in {
                "a member": desk(**{**MEMBER, **wide, "place": 62, "count": 64}),
                "stopped": desk(**{**MEMBER, **wide, "following": False}),
                "an order": DeskState(**{**MEMBER, **wide, "order": "W" * 60, "by": "W" * 120, "at_ms": NOW + 900, "ends_ms": NOW + 900, "now": lambda: NOW}),
                "a refusal": DeskState(**{**MEMBER, **wide, "order": "W" * 60, "by": "W" * 120, "at_ms": NOW - 900, "ends_ms": NOW - 900, "did": "W" * 40, "now": lambda: NOW}),
                "the creator": DeskState(**{**CREATOR, **wide, "order": "W" * 60, "at_ms": NOW - 900, "ends_ms": NOW + 9000, "did": "OK", "now": lambda: NOW}),
            }.items():
                line = says(draw, tall, state(orders, keys=keys))[2]
                over = [(a[3], b[3]) for a, b in zip(line, line[1:]) if a[1] > b[0]]
                check(f"{name}, {what} with {keys or 'no key'}: nothing over anything, and all of it inside", over == [] and line[0][0] >= 10 and line[-1][1] <= width - 11.5 and len(line) >= 3, [(round(a), round(b), t) for a, b, _y, t, _c in line])
        got = says(draw, tall, state(desk(**{**MEMBER, **wide})))[0][1][0]
        check(f"{name}: of a long name what is cut is the name", got == "W" * 32 + " takes orders" if width == W else got.startswith("WWWWWWWW") and got.endswith("... takes orders"), got)


def places():
    check("the line is as tall as a pilot's, and the bitmap has room for it with all the rest", ORDERS_H == ROW_H == 21 and BITMAP_H == HMAX + ORDERS_H + WAY_H + CHAT_MAX_H, (ORDERS_H, BITMAP_H))
    talk = (("Ana", "one"), ("Bea", "two"))
    for name, draw, tall, _width in LAYOUTS:
        compact = name == "compact"
        for view in ("pve", "pvp"):
            for frame in (FRAME, AT_MENU):
                with_it, without = (state(orders, view=view, frame=frame, chat=talk) for orders in (desk(**MEMBER), None))
                S = f"{name}, {view}, {'at the menu' if frame is AT_MENU else 'in the game'}"
                check(f"{S}: 21 px more, for the panel and for its corner", tall(with_it) == tall(without) + 21 and settled_height(with_it, compact) == settled_height(without, compact) + 21)
                a, b = Drawn(draw, with_it), Drawn(draw, without)
                line = {text[2] for text in a.texts if text[3] == "Night Ops takes orders"}
                rows = [[text for text in drawn.texts if text[3].startswith("Pilot_")] for drawn in (a, b)]
                said = [[text[2] for text in drawn.texts if text[3] in ("one", "two")] for drawn in (a, b)]
                check("... the pilots where they were, the line under them, and the messages under it", rows[0] == rows[1] and len(line) == 1 and max(row[2] for row in rows[0]) < min(line) < min(said[0])
                      and said[0] == [y + 21 for y in said[1]], (line, said))
                with_it.writing = without.writing = True
                one, other = box_rect(with_it, compact), box_rect(without, compact)
                check("... and the line being written over its frame", one == (other[0], other[1] + 21, *other[2:]), (one, other))
        plain, none = state(None), state(desk())
        del plain.orders, plain.orders_keys
        pictures = [bytes(Drawn(draw, S).canvas.buffer) for S in (plain, none)]
        check(f"{name}: out of a group for orders it is the overlay of always, to the pixel", pictures[0] == pictures[1] and tall(plain) == tall(none), tall(none))


def again():
    """Drawn again only when it says something else."""
    for compact in (False, True):
        looks = Changes(compact)
        S = state(desk(**MEMBER))
        seen = lambda orders, S=S, looks=looks: (setattr(S, "orders", orders), looks.visible(S))[1]  # noqa: E731
        got = [seen(desk(**MEMBER)), seen(desk(**MEMBER)), seen(desk(**MEMBER, now=NOW + 60_000))]
        check(f"{'compact' if compact else 'full'}: the same line is not drawn twice", got == [True, False, False], got)
        got = [seen(desk(-1.4, **MEMBER)), seen(desk(-1.3, **MEMBER)), seen(desk(-1.1, **MEMBER)), seen(desk(-0.9, **MEMBER)), seen(desk(0.1, **MEMBER)), seen(desk(0.2, did="OK", **MEMBER)), seen(desk(2.9, did="OK", **MEMBER)), seen(desk(3.1, did="OK", **MEMBER))]
        check("... a countdown once a second, and then its answer, until it goes", got == [True, False, False, True, True, True, False, True], got)
        got = [seen(desk(**{**MEMBER, "count": 7})), seen(desk(**{**MEMBER, "following": False})), seen(desk(**CREATOR)), seen(desk(**{**CREATOR, "others": 6})), seen(desk(**{**CREATOR, "others": 6, "count": 9})), seen(None), seen(desk())]
        check("... and each thing that it says", got == [True, True, True, True, False, True, False], got)
        S.orders = desk(**MEMBER)
        looks.visible(S)
        S.orders_keys = "Alt+Shift+Page Up"
        check("... another key too", looks.visible(S))


def on_the_overlay():
    now = {"orders": DeskState()}
    made, config, _mouse = overlay(orders=lambda: now["orders"], overlay_orders_key="pageup")
    before = made._window.presented[-1]
    now["orders"] = desk(**MEMBER)
    made._on_frame(fresh())
    made._on_tick()
    check("in a group for orders the overlay has the line at the next look", made._window.presented[-1] == (before[0], before[1] + 21), (before, made._window.presented[-1]))
    check("... with the key that SETTINGS says", made._state.orders_keys == "Alt+Shift+Page Up", made._state.orders_keys)
    config["overlay.chat_key"] = "pageup"
    made._on_tick()
    check("... or with none, when the chat has it", made._state.orders_keys == "", made._state.orders_keys)
    config["overlay.chat_key"], config["overlay.orders_key"] = "home", "off"
    made._on_tick()
    check("... or it is off", made._state.orders_keys == "")
    now["orders"] = DeskState()
    made._on_tick()
    check("... and out of it, none", made._window.presented[-1] == before, made._window.presented[-1])
    plain, _config, _mouse = overlay()
    check("an overlay with nobody to ask is the one of always", plain._window.presented[-1] == before, plain._window.presented[-1])

    made, _config, _mouse = overlay(orders=lambda: now["orders"], monitors=((0, 0, 2560, 3 * HMAX + 10),), at=(10, 5), overlay_zoom=3)
    zooms = [made._zoom]
    for orders in (desk(**MEMBER), DeskState()):
        now["orders"] = orders
        made._on_tick()
        zooms.append(made._zoom)
    check("a zoom that fits by a hair without the line gives way while it is there", zooms == [3, 2.5, 3], zooms)


section("what it says", words)
section("long names", long_names)
section("where it goes", places)
section("when it is drawn again", again)
section("on the overlay", on_the_overlay)
finish()
