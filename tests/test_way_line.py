r"""The overlay's line of the way back to a saved spot (helpers.overlay.way_line), 2026-12-30.

Run from the project root:  .venv\Scripts\python.exe -B tests\test_way_line.py
"""

import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.core import config_utils  # noqa: E402

_OWN = tempfile.TemporaryDirectory(prefix="scdash-settings-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the player's own settings

import wx  # noqa: E402

app = wx.App()
wx.Log.SetActiveTarget(wx.LogStderr())

import overlay_fakes  # noqa: E402
from drawn import Drawn  # noqa: E402

from helpers.overlay.panel import AMBER, BITMAP_H, CHAT_MAX_H, CW, CYAN, DIM, GREEN, HMAX, ORDERS_H, TEXT, W, WAY_H, Changes, compact_height, compact_panel, height, panel, settled_height  # noqa: E402
from helpers.overlay.state import Tracker  # noqa: E402
from helpers.services.capture import REPLAY_KEY  # noqa: E402
from helpers.services.orders_desk import DeskState  # noqa: E402
from helpers.services.saved_spots import Line  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print((("OK   " if cond else "FAIL ") + name + ("" if cond else f"  [{detail}]")).encode("ascii", "backslashreplace").decode("ascii")[:900])
    if not cond:
        failures.append(name)


WAY = Line("Good cave", "HEADING 214\u00b0", "12 km \u00b7 40 s ago", "way")
TURN = Line("Good cave", "38\u00b0", "~6.8 km", "way", 38)
LAYOUTS = (("full", panel, height, W), ("compact", compact_panel, compact_height, CW))


def desk_state():
    return DeskState(role="member", group="Night Ops", following=True, place=2, count=6, now=lambda: 0)


def state(view="pve", orders=None):
    tracker = Tracker()
    tracker.set_participants([overlay_fakes.pilot(number) for number in range(2)])
    S = tracker.update(overlay_fakes.fresh(), 100.0)
    S.view, S.orders, S.orders_keys = view, orders, "Alt+Shift+Delete"
    return S


def with_way(line, **more):
    S = state(**more)
    S.way = line
    return S


check("the bitmap has room for it with all the rest", BITMAP_H == HMAX + ORDERS_H + WAY_H + CHAT_MAX_H, BITMAP_H)
for name, draw, tall, width in LAYOUTS:
    for view in ("pve", "pvp"):
        S, plain = with_way(WAY, view=view), state(view=view)
        check(f"{name}, {view}: a line more, for the panel and for its corner", tall(S) == tall(plain) + WAY_H and settled_height(S, width == CW) == settled_height(plain, width == CW) + WAY_H)
        both = with_way(WAY, view=view, orders=desk_state())
        check("... and with the orders' one, two", tall(both) == tall(plain) + ORDERS_H + WAY_H)
        got = [(text[3], text[4]) for text in sorted(Drawn(draw, S).texts) if text[3] in WAY]
        check("... that says the name, the heading and how far", got == [("Good cave", TEXT), ("HEADING 214\u00b0", CYAN), ("12 km \u00b7 40 s ago", TEXT)], got)
        orders_at = next(text[2] for text in Drawn(draw, both).texts if "Night Ops" in text[3])
        check("... under the orders", next(text[2] for text in Drawn(draw, both).texts if text[3] == "Good cave") == orders_at + ORDERS_H)
    for line, words in ((Line("Good cave", "", "HERE", "here"), [("Good cave", TEXT), ("HERE", GREEN)]), (Line("Good cave, Nyx I", "", "press F9", "wait"), [("Good cave, Nyx I", DIM), ("press F9", AMBER)]),
                        (Line("the game is not open", "", "", "note"), [("the game is not open", AMBER)])):
        got = [(text[3], text[4]) for text in sorted(Drawn(draw, with_way(line)).texts) if text[3] in line and text[3]]
        check(f"{name}: {line.tone}", got == words, got)
    long = sorted(text for text in Drawn(draw, with_way(Line("W" * 60, "HEADING 214\u00b0", "1,234 km \u00b7 59 min ago", "way"))).texts if text[3].startswith("WWW") or "HEADING" in text[3] or "ago" in text[3])
    check(f"{name}: a long name is cut, and nothing else", len(long) == 3 and all(a[1] <= b[0] for a, b in zip(long, long[1:])) and long[-1][1] <= width - 11 and long[0][3].endswith("..."), long)

from helpers.overlay.panel import Grab, chat_button_rect, locate_button_rect, map_button_rect  # noqa: E402
for name, draw, tall, width in LAYOUTS:
    drawn = Drawn(lambda c, S: draw(c, S, grab=Grab(chat=True, map=True, locate=True)), state())  # noqa: B023
    x, y, w, h = locate_button_rect(width, tall(state()), True)
    check(f"{name}: LOCATE is inside, at the left of MAP", x > 6 and x + w < map_button_rect(width, tall(state()), True)[0] and any(text[3] == "LOCATE" and x < text[0] and text[1] < x + w for text in drawn.texts), (x, y, w, h))

for name, draw, _tall, width in LAYOUTS:
    tips = {}
    for turn in (0, 38, -38, 180):
        drawn, still = Drawn(draw, with_way(TURN._replace(turn=turn, middle=f"{abs(turn)}\u00b0" if turn else ""))), Drawn(draw, with_way(TURN._replace(turn=None)))
        arrow = [points for points, _fill, _stroke in drawn.polys if points not in [other[0] for other in still.polys]]
        centre = [sum(point[n] for point in arrow[0]) / len(arrow[0]) for n in (0, 1)]
        tips[turn] = arrow[0][0][0] - centre[0], arrow[0][0][1] - centre[1]
        words = sorted(text for text in drawn.texts if text[3] in ("~6.8 km", f"{abs(turn)}\u00b0", "Good cave"))
        xs = [x for x, _y in arrow[0]] if arrow else [0]
        check(f"{name}: an arrow for {turn}, over no words", len(arrow) == 1 and not any(text[0] < max(xs) and min(xs) < text[1] for text in words), (arrow, words))
    check(f"{name}: it points on, to the right, to the left and back", tips[38][0] > 3 and tips[-38][0] < -3 and abs(tips[0][0]) < 0.01 > abs(tips[180][0]) and tips[0][1] < -5 and tips[180][1] > 5, tips)

for name, draw, tall, width in LAYOUTS:
    from helpers.overlay.panel import save_button_rect
    x, _y, w, _h = save_button_rect(width, tall(state()), True)
    check(f"{name}: SAVE is inside, at the left of LOCATE", x > 6 and x + w < locate_button_rect(width, tall(state()), True)[0], (x, w))

changes = Changes(False)
changes.visible(with_way(WAY))
check("the same words are not drawn again", not changes.visible(with_way(WAY)))
check("others are", changes.visible(with_way(WAY._replace(right="12 km \u00b7 45 s ago"))))

asked = []
spots = types.SimpleNamespace(line=lambda body, jump: (asked.append((body, jump)), WAY)[1], marks=lambda atlas: (), in_space=lambda system: (), chosen=None)
made, _config, _mouse = overlay_fakes.overlay(spots=spots)
check("the overlay asks for it, with what is known of where one is", made._state.way == WAY and asked[-1] == ("", False), (made._state.way, asked[-1:]))
made._on_frame({**overlay_fakes.fresh(), REPLAY_KEY: True})
made._on_tick()
check("there is none in a capture: it is of another moment", made._state.way is None, made._state.way)
menu = overlay_fakes.fresh()
menu["game"]["state"] = "GAME_STATE_FRONT_END"
made._on_playback({"state": "stopped"})
made._on_frame(menu)
made._on_tick()
check("nor at the main menu", made._state.way is None, made._state.way)
made, _config, _mouse = overlay_fakes.overlay()
check("an overlay with no spots has none", made._state.way is None)

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
