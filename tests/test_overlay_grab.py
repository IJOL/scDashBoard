r"""Regression tests for grabbing the overlay (Ctrl+Alt + drag) and its compact switch.

Run from the project root:  .venv\Scripts\python.exe tests\test_overlay_grab.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


# 1. the pure grab decisions --------------------------------------------------------
# 2026-12-19 (user): move the overlay with the mouse while a key combination
# is held over it (Ctrl+Alt), and switch the compact layout from a button.
from helpers.overlay.grab import clamp_position, drag_position, hit, wants_grab  # noqa: E402

RECT = (1000, 600, 420, 200)  # the presented window: x, y, w, h
check("Ctrl+Alt with the cursor over the overlay grabs it", wants_grab(True, True, (1100, 650), RECT, False))
check("Ctrl alone does not", not wants_grab(True, False, (1100, 650), RECT, False))
check("Alt alone does not", not wants_grab(False, True, (1100, 650), RECT, False))
check("Ctrl+Alt with the cursor elsewhere does not", not wants_grab(True, True, (900, 650), RECT, False))
check("the right and bottom edges are outside",
      not wants_grab(True, True, (1420, 650), RECT, False) and not wants_grab(True, True, (1100, 800), RECT, False))
check("a drag keeps the grab, keys released and cursor outside", wants_grab(False, False, (50, 50), RECT, True))

SCREEN = (0, 0, 2560, 1440)  # the virtual screen
check("a drag keeps the grab offset", drag_position((1300, 700), (100, 40), (420, 200), SCREEN) == (1200, 660))
check("dragging past the left and top edges stops at the screen",
      drag_position((10, 5), (100, 40), (420, 200), SCREEN) == (0, 0))
check("dragging past the right and bottom edges keeps the panel on screen",
      drag_position((2550, 1430), (100, 40), (420, 200), SCREEN) == (2140, 1240))
check("a monitor on the left (negative coordinates) is reachable",
      drag_position((-1500, 300), (100, 40), (420, 200), (-1920, 0, 4480, 1440)) == (-1600, 260))
check("a saved position from another monitor layout comes back on screen",
      clamp_position(5000, -300, (840, 307), SCREEN) == (1720, 0))
check("a position on screen stays", clamp_position(100, 100, (840, 307), SCREEN) == (100, 100))
check("the button is hit inside its rectangle only",
      hit((374, 6, 34, 20), 380, 10) and not hit((374, 6, 34, 20), 373, 10) and not hit((374, 6, 34, 20), 380, 26))

# 2. the window's mouse messages ----------------------------------------------------
from helpers.overlay.layered_window import (  # noqa: E402
    WM_CAPTURECHANGED,
    WM_LBUTTONDOWN,
    WM_LBUTTONUP,
    WM_MOUSEMOVE,
    decode_mouse,
)

check("a click decodes to down at its client position", decode_mouse(WM_LBUTTONDOWN, (40 << 16) | 120) == ("down", 120, 40))
check("coordinates left of or above the window decode as negative (mouse captured)",
      decode_mouse(WM_MOUSEMOVE, ((0x10000 - 3) << 16) | (0x10000 - 5)) == ("move", -5, -3))
check("the button release decodes", decode_mouse(WM_LBUTTONUP, 0)[0] == "up")
check("losing the mouse capture decodes", decode_mouse(WM_CAPTURECHANGED, 0) == ("lost", 0, 0))
check("other messages are left to Windows", decode_mouse(0x0100, 0) is None)

# 3. a real (never shown) window: styles, moving, presenting and the procedure ----
from helpers.overlay import layered_window as lw  # noqa: E402

window = lw.LayeredWindow(-5000, -5000, 120, 60)
try:
    window.set_click_through(False)
    grabbed_style = lw.user32.GetWindowLongPtrW(window.hwnd, lw.GWL_EXSTYLE)
    window.set_click_through(True)
    normal_style = lw.user32.GetWindowLongPtrW(window.hwnd, lw.GWL_EXSTYLE)
    check("grabbed, the window receives the mouse and still never takes focus",
          not grabbed_style & lw.WS_EX_TRANSPARENT and grabbed_style & lw.WS_EX_NOACTIVATE)
    check("released, the window lets the mouse through again", bool(normal_style & lw.WS_EX_TRANSPARENT))
    window.move(-4000, -4100)
    window.present(height=30, width=80)
    check("moving and presenting update the window's rectangle", window.rect() == (-4000, -4100, 80, 30), window.rect())
    events = []
    window.on_mouse = lambda kind, x, y: events.append((kind, x, y))
    answer = lw._window_proc(window.hwnd, lw.WM_LBUTTONDOWN, 0, (7 << 16) | 9)
    check("the window procedure hands a click to its window", events == [("down", 9, 7)] and answer == 0, events)
    check("a click never activates the window",
          lw._window_proc(window.hwnd, lw.WM_MOUSEACTIVATE, 0, 0) == lw.MA_NOACTIVATE)

    def broken(kind, x, y):
        raise RuntimeError("handler bug")

    window.on_mouse = broken
    try:
        lw._window_proc(window.hwnd, lw.WM_MOUSEMOVE, 0, 0)
        check("a failing handler is logged, never raised into the message loop", True)
    except Exception as exc:
        check("a failing handler is logged, never raised into the message loop", False, repr(exc))
finally:
    hwnd = window.hwnd
    window.destroy()
check("a destroyed window leaves the procedure's table", hwnd not in lw.LayeredWindow._windows)

# 4. the overlay: grab, drag, drop and the layout switch ----------------------------
import wx  # noqa: E402

from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.overlay.canvas import GdipCanvas  # noqa: E402
from helpers.overlay.overlay import Overlay  # noqa: E402
from helpers.overlay.panel import CW, HMAX, W, mode_button_rect  # noqa: E402


class FakeConfig:
    def __init__(self, values=None):
        self.values = dict(values or {})
        self.saved = []

    def get(self, path, default=None):
        return self.values.get(path, default)

    def set(self, path, value, save=True):
        self.values[path] = value
        self.saved.append((path, value))


class FakeInput:
    def __init__(self, screen=(0, 0, 2560, 1440)):
        self.ctrl = self.alt = False
        self.pressed = False  # the physical primary mouse button
        self.at = (-10_000, -10_000)
        self.screen = screen

    def keys(self):
        return self.ctrl, self.alt

    def button(self):
        return self.pressed

    def cursor(self):
        return self.at

    def bounds(self):
        return self.screen

    def monitor(self, _point):
        return self.screen


class FakeWindow:
    """Records what the overlay does to its window; no Win32 window is created."""

    def __init__(self, x=1000, y=600):
        self.x, self.y = x, y
        self.size = (W, HMAX)
        self.click_through = True
        self.grab_cursor = False
        self.on_mouse = None
        self.captured = False
        self.shown = False
        self.presented = []

    def show(self):
        self.shown = True

    def hide(self):
        self.shown = False

    def present(self, height=None, width=None):
        self.size = (width or W, height or HMAX)
        self.presented.append(self.size)

    def move(self, x, y):
        self.x, self.y = x, y

    def rect(self):
        return (self.x, self.y) + self.size

    def set_click_through(self, enabled):
        self.click_through = enabled

    def capture(self, on):
        self.captured = on
        if not on and self.on_mouse is not None:
            # The real ReleaseCapture delivers WM_CAPTURECHANGED at once
            # (review item 46), so the tests exercise the "not dragging
            # before releasing" ordering through the same path.
            self.on_mouse("lost", 0, 0)


def windowed(values=None, screen=(0, 0, 2560, 1440)):
    config, keys = FakeConfig(values), FakeInput(screen)
    overlay = Overlay(MessageBus(), config, inputs=keys)
    overlay._window = FakeWindow()
    overlay._canvas = GdipCanvas(W, HMAX)
    overlay._window.on_mouse = overlay._on_mouse
    return overlay, config, keys


ov, cfg, keys = windowed()
ov._on_status({"state": "error", "code": "UNAVAILABLE", "hint": "The game is not reachable."})
ov._on_tick()  # no frames: the status panel
check("not grabbed by default: the mouse passes through", ov._window.click_through and not ov._grabbing)
keys.ctrl = keys.alt = True
keys.at = (1100, 610)
ov._on_tick()
check("Ctrl+Alt over the overlay grabs it: it takes the mouse and shows the move arrows",
      ov._window.click_through is False and ov._window.grab_cursor is True and ov._grabbing)
keys.pressed = True
ov._on_mouse("down", 50, 30)  # not on the mode button
keys.at = (1500, 900)
ov._on_mouse("move", 0, 0)
check("dragging moves the window with the cursor, keeping the grab offset",
      (ov._window.x, ov._window.y) == (1450, 870), (ov._window.x, ov._window.y))
keys.ctrl = keys.alt = False
ov._on_tick()
check("a drag keeps the grab when the keys are let go", ov._grabbing is True)
keys.pressed = False
ov._on_mouse("up", 0, 0)
check("dropping saves the position and frees the mouse",
      ("overlay.position", "1450,870") in cfg.saved and not ov._window.captured, cfg.saved)
ov._on_tick()
check("dropped and let go, the mouse passes through again", ov._window.click_through is True and not ov._grabbing)

keys.ctrl = keys.alt = True
keys.at = (ov._window.x + 10, ov._window.y + 10)
ov._on_tick()
keys.pressed = True
ov._on_mouse("down", 10, 10)
keys.at = (9000, 9000)
ov._on_mouse("move", 0, 0)
x, y, w, h = ov._window.rect()
check("a drag past the screen's edge keeps the overlay on screen", x + w <= 2560 and y + h <= 1440, (x, y, w, h))
ov._on_mouse("lost", 0, 0)  # e.g. Alt-Tab took the mouse
keys.pressed = False
check("losing the mouse mid-drag ends the drag and saves the position",
      not ov._dragging and cfg.saved[-1] == ("overlay.position", f"{x},{y}"), cfg.saved[-1:])

bx, by, bw, bh = mode_button_rect(W)
ov._on_mouse("down", bx + 5, by + 5)
check("a click on the button switches to the compact layout and saves it",
      ov._compact is True and ("overlay.compact", True) in cfg.saved and not ov._dragging)
ov._on_tick()
check("the compact layout presents 420 px wide", ov._window.presented[-1][0] == CW, ov._window.presented[-1:])
bx, by, bw, bh = mode_button_rect(CW)
ov._on_mouse("down", bx + 5, by + 5)
check("the compact layout's button switches back", ov._compact is False and cfg.saved[-1] == ("overlay.compact", False))

live, _cfg, _keys = windowed({"overlay.compact": True})
check("the saved layout is read at startup", live._compact is True)
live._on_frame({"header": {"sequence": "1"}, "game": {"state": "GAME_STATE_IN_GAME"},
                "actor": {"vitals": {"health": {"current": 100.0}}, "state": {"player_name": "N"}}})
live._on_tick()
check("live data in the compact layout presents 420 px wide", live._window.presented[-1][0] == CW,
      live._window.presented[-1:])

wx_app = wx.App(False)  # _placement asks wx for the primary display
far = Overlay(MessageBus(), FakeConfig({"overlay.position": "9000,-500", "overlay.compact": True}), inputs=FakeInput())
fx, fy, _scale = far._placement()
check("a saved position off the screen comes back on it", 0 <= fx <= 2560 - CW and fy == 0, (fx, fy))
left = Overlay(MessageBus(), FakeConfig({"overlay.position": "-1500,200"}), inputs=FakeInput((-1920, 0, 4480, 1440)))
check("a saved position on a monitor at negative coordinates stays", left._placement()[:2] == (-1500, 200),
      left._placement()[:2])

# 5. final review: the panel stays whole on screen as it grows or switches layout,
#    and a drag always ends ----------------------------------------------------------
from helpers.overlay.grab import Win32Input  # noqa: E402
from helpers.overlay.panel import (  # noqa: E402
    COMPACT_OWN_H,
    EVENT_H,
    LOCATION_H,
    MAX_PARTICIPANTS,
    MISSION_H,
    ROW_H,
)

FULL_MAX_H = HMAX + 1  # the tallest presented window (rows + 1 px)
COMPACT_MAX_H = COMPACT_OWN_H + LOCATION_H + MISSION_H + ROW_H * MAX_PARTICIPANTS + EVENT_H + 1
UNREACHABLE = {"state": "error", "code": "UNAVAILABLE", "hint": "The game is not reachable."}


def grabbed(values=None):
    """An overlay showing the status panel, grabbed with Ctrl+Alt over it."""
    overlay, config, keys = windowed(values)
    overlay._on_status(UNREACHABLE)
    overlay._on_tick()
    keys.ctrl = keys.alt = True
    keys.at = (overlay._window.x + 10, overlay._window.y + 10)
    overlay._on_tick()
    return overlay, config, keys


# Important 1: compact at the right edge, switched to full.
edge, edge_cfg, edge_keys = grabbed({"overlay.compact": True})
edge._window.move(2560 - CW, 600)
bx, by, bw, bh = mode_button_rect(CW)
edge._on_mouse("down", bx + 5, by + 5)
check("switching to the full layout at the right edge keeps the whole panel on screen",
      edge._compact is False and edge._window.x + W <= 2560, (edge._window.x, edge._window.y))
check("the position the switch moved it to is saved",
      ("overlay.position", f"{2560 - W},600") in edge_cfg.saved, edge_cfg.saved)
still, still_cfg, _still_keys = grabbed()
still._on_mouse("down", mode_button_rect(W)[0] + 5, mode_button_rect(W)[1] + 5)
check("a switch that needs no move saves no position",
      not any(path == "overlay.position" for path, _value in still_cfg.saved), still_cfg.saved)

# Important 2: dropped at the bottom while small (the 45 px status panel), then grown.
low, low_cfg, low_keys = grabbed()
low_keys.pressed = True
low._on_mouse("down", 50, 10)
low_keys.at = (1100, 1439)
low._on_mouse("move", 0, 0)
check("a panel dragged to the bottom while small leaves room for its full height",
      low._window.y == 1440 - FULL_MAX_H, low._window.y)
low_compact, _lc_cfg, lc_keys = grabbed({"overlay.compact": True})
lc_keys.pressed = True
low_compact._on_mouse("down", 50, 10)
lc_keys.at = (1100, 1439)
low_compact._on_mouse("move", 0, 0)
check("the compact layout leaves room for its own full height",
      low_compact._window.y == 1440 - COMPACT_MAX_H, low_compact._window.y)
bottom = Overlay(MessageBus(), FakeConfig({"overlay.position": "100,1400"}), inputs=FakeInput())
check("a saved position near the bottom leaves room for the full panel at startup",
      bottom._placement()[:2] == (100, 1440 - FULL_MAX_H), bottom._placement()[:2])
bottom_compact = Overlay(MessageBus(), FakeConfig({"overlay.position": "100,1400", "overlay.compact": True}),
                         inputs=FakeInput())
check("... and for the compact panel's full height",
      bottom_compact._placement()[:2] == (100, 1440 - COMPACT_MAX_H), bottom_compact._placement()[:2])

# Review item 43: the auto corner hugs the work area with the layout's size.
from helpers.overlay.overlay import DEFAULT_MARGIN_PX  # noqa: E402
from helpers.overlay.panel import CHMAX  # noqa: E402

auto_compact = Overlay(MessageBus(), FakeConfig({"overlay.position": "auto", "overlay.compact": True}),
                       inputs=FakeInput())
auto_x, auto_y, auto_scale = auto_compact._placement()
_primary = next((wx.Display(i) for i in range(wx.Display.GetCount()) if wx.Display(i).IsPrimary()),
                wx.Display(0))
_client = _primary.GetClientArea()
check("auto placement in compact mode hugs the work area with the compact width",
      auto_x == _client.GetRight() - int(round(CW * auto_scale)) - DEFAULT_MARGIN_PX,
      (auto_x, _client.GetRight()))
check("... and the bottom with the compact tallest height",
      auto_y == _client.GetBottom() - (int(round(CHMAX * auto_scale)) + 1) - DEFAULT_MARGIN_PX,
      (auto_y, _client.GetBottom()))

# Important 3: the button release never reaches the window (another process took
# the mouse, a desktop switch): no "up", no "lost".
stuck, stuck_cfg, stuck_keys = grabbed()
stuck_keys.pressed = True
stuck._on_mouse("down", 50, 10)
stuck_keys.ctrl = stuck_keys.alt = False
stuck_keys.at = (1300, 700)
stuck._on_mouse("move", 0, 0)
stuck_keys.pressed = False
stuck_keys.at = (5, 5)
stuck._on_tick()
check("a drag whose button release never arrives ends on the next tick",
      not stuck._dragging and not stuck._grabbing and stuck._window.click_through is True,
      (stuck._dragging, stuck._grabbing, stuck._window.click_through))
check("... saving where it was dropped and freeing the mouse",
      stuck_cfg.saved[-1:] == [("overlay.position", "1250,690")] and not stuck._window.captured,
      (stuck_cfg.saved[-1:], stuck._window.captured))
held, _held_cfg, held_keys = grabbed()
held_keys.pressed = True
held._on_mouse("down", 50, 10)
held_keys.ctrl = held_keys.alt = False
held._on_tick()
check("a drag with the button still held goes on", held._dragging and held._grabbing)

# Review items 42 and 45: a late grab release must not swallow a game click,
# and a drop that never moved must not rewrite the config.
stale, _stale_cfg, stale_keys = grabbed()
stale_keys.ctrl = stale_keys.alt = False
stale_keys.pressed = True
stale._on_mouse("down", 50, 10)  # no tick in between: the grab poll is late
check("a click just after letting go of Ctrl+Alt does not start a drag",
      not stale._dragging and not stale._grabbing
      and stale._window.click_through is True,
      (stale._dragging, stale._grabbing, stale._window.click_through))
stale_keys.pressed = False

quiet, quiet_cfg, quiet_keys = grabbed()
quiet_keys.pressed = True
quiet._on_mouse("down", 50, 10)
quiet._on_mouse("up", 0, 0)  # no "move" in between
check("a click without moving saves no position",
      not any(path == "overlay.position" for path, _value in quiet_cfg.saved), quiet_cfg.saved)


class RefusingWindow(FakeWindow):
    def capture(self, on):
        if on:
            raise OSError("SetCapture failed")
        self.captured = False


refused, _refused_cfg, refused_keys = grabbed()
refused._window = RefusingWindow(refused._window.x, refused._window.y)
try:
    refused._on_mouse("down", 50, 10)
except OSError:
    pass
check("a drag that could not take the mouse never starts", not refused._dragging)
check("the live input reads the primary mouse button",
      isinstance(getattr(Win32Input(), "button", lambda: None)(), bool))


# 6. the drag polled while grabbed (2026-12-21, user): "si pulso Ctrl+Alt y muevo el
# ratón encima del overlay se ve el puntero de movimiento pero no arrastras la
# ventana; en algún momento lo he visto funcionar". Recorded with a read-only
# watcher: with VS Code in front the window's mouse messages arrived and the drag
# worked; with the game in front they may not, while the key and button states
# and the cursor still read. The drag no longer needs the window's messages.
try:
    from helpers.overlay.overlay import FAST_POLL_MS  # noqa: E402
except ImportError as exc:
    check("FAST_POLL_MS imports", False, f"{type(exc).__name__}: {exc}")
    FAST_POLL_MS = None


class FakeTimer:
    """The overlay's redraw timer: records the intervals it is started with."""

    def __init__(self):
        self.started = []

    def Start(self, ms):  # noqa: N802 - wx's name
        self.started.append(ms)

    def Stop(self):  # noqa: N802 - wx's name
        pass


polled, polled_cfg, polled_keys = grabbed()
x0, y0 = polled._window.x, polled._window.y
polled_keys.at = (x0 + 50, y0 + 20)
polled_keys.pressed = True
polled._on_tick()
check("a press seen by the poll while grabbed starts a drag, with no window message",
      polled._dragging and (polled._window.x, polled._window.y) == (x0, y0),
      (polled._dragging, polled._window.x, polled._window.y))
polled_keys.at = (x0 + 350, y0 + 120)
polled._on_tick()
check("... the window follows the cursor on the poll, keeping the grab offset",
      (polled._window.x, polled._window.y) == (x0 + 300, y0 + 100), (polled._window.x, polled._window.y))
polled_keys.pressed = False
polled._on_tick()
check("... until the button goes up: the drop ends the drag and is saved",
      not polled._dragging and polled_cfg.saved[-1:] == [("overlay.position", f"{x0 + 300},{y0 + 100}")],
      (polled._dragging, polled_cfg.saved[-1:]))

followed, _followed_cfg, followed_keys = grabbed()
x0, y0 = followed._window.x, followed._window.y
followed_keys.pressed = True
followed._on_mouse("down", 50, 20)
followed_keys.at = (x0 + 250, y0 + 70)  # the move message never comes
followed._on_tick()
check("a drag started by a window message follows the cursor on the poll too",
      (followed._window.x, followed._window.y) == (x0 + 200, y0 + 50), (followed._window.x, followed._window.y))

early, _early_cfg, early_keys = windowed()
early._on_status(UNREACHABLE)
early._on_tick()
early_keys.pressed = True  # held before Ctrl+Alt, e.g. in the game
early._on_tick()
early_keys.ctrl = early_keys.alt = True
early_keys.at = (early._window.x + 10, early._window.y + 10)
early._on_tick()
early._on_tick()
check("a button already held when the grab starts does not start a drag",
      early._grabbing and not early._dragging, (early._grabbing, early._dragging))

button, _button_cfg, button_keys = grabbed()
bx, by, _bw, _bh = mode_button_rect(W)
button_keys.at = (button._window.x + bx + 5, button._window.y + by + 5)
button_keys.pressed = True
button._on_tick()
check("a press on the mode button does not start a drag from the poll", not button._dragging)

kept, _kept_cfg, kept_keys = grabbed()
kept_keys.at = (kept._window.x + 50, kept._window.y + 20)
kept_keys.pressed = True
kept._on_tick()
kept._on_mouse("down", 5, 5)
check("a down message during a drag the poll started keeps that drag",
      kept._dragging and kept._drag_offset == (50, 20), (kept._dragging, kept._drag_offset))

timed, _timed_cfg, timed_keys = windowed()
timed._timer = FakeTimer()
timed._on_status(UNREACHABLE)
timed._on_tick()
timed_keys.ctrl = timed_keys.alt = True
timed_keys.at = (timed._window.x + 10, timed._window.y + 10)
timed._on_tick()
check("grabbing polls every 15 ms", FAST_POLL_MS == 15 and timed._timer.started == [15], timed._timer.started)
timed_keys.ctrl = timed_keys.alt = False
timed._on_tick()
check("letting go goes back to the redraw interval", timed._timer.started == [15, timed._interval_ms],
      timed._timer.started)

# Final review: in the usual order the window's "down" is handled before the next
# poll (WM_TIMER comes last). A press a message handled is never started again by
# the poll: not a click on the mode button (checked against the new layout's
# button, the old one missed and the click dragged), not a refused capture.
for compact in (False, True):
    clicked, clicked_cfg, clicked_keys = grabbed({"overlay.compact": compact})
    bx, by, _bw, _bh = mode_button_rect(CW if compact else W)
    clicked_keys.at = (clicked._window.x + bx + 5, clicked._window.y + by + 5)
    clicked_keys.pressed = True
    clicked._on_mouse("down", bx + 5, by + 5)  # the message first: the layout switches
    clicked_keys.at = (clicked_keys.at[0] + 6, clicked_keys.at[1] + 3)  # the hand moves a little
    clicked._on_tick()
    moved = [value for path, value in clicked_cfg.saved if path == "overlay.position"]
    check(f"a click on the {'compact' if compact else 'full'} layout's mode button switches it and is not a drag",
          clicked._compact is (not compact) and not clicked._dragging and moved == [],
          (clicked._compact, clicked._dragging, moved))

refused_poll, _refused_poll_cfg, refused_poll_keys = grabbed()
refused_poll._window = RefusingWindow(refused_poll._window.x, refused_poll._window.y)
refused_poll_keys.at = (refused_poll._window.x + 50, refused_poll._window.y + 10)
refused_poll_keys.pressed = True
try:
    refused_poll._on_mouse("down", 50, 10)
except OSError:
    pass
refused_poll._on_tick()
check("a drag that could not take the mouse never starts, not even on the next poll", not refused_poll._dragging)

# 7. the PVE / PVP button, beside the layout's (2026-12-25, user: "un modo al overlay
# con valores pve o pvp"). Both buttons answer to the poll as well: with the game in
# front the window's own click may never come, as with the drag.
try:
    from helpers.overlay.panel import (  # noqa: E402
        compact_panel, height, panel, status_height, status_panel, view_button_rect,
    )
except ImportError as exc:
    check("view_button_rect imports", False, f"{type(exc).__name__}: {exc}")
else:
    from helpers.overlay.state import Tracker  # noqa: E402

    IN_GAME = {"header": {"sequence": "1"}, "game": {"state": "GAME_STATE_IN_GAME"},
               "actor": {"vitals": {"health": {"current": 100.0}}, "state": {"player_name": "N", "tracked_contract": {
                   "details": {"title": "MY MISSION", "current_objective": {"text": "GO"}}}}}}

    class Words:
        """A real canvas that remembers the words drawn on it, and where."""

        def __init__(self):
            self.canvas, self.said = GdipCanvas(W, HMAX), {}

        def text(self, x, y, s, *args, **kwargs):
            self.said[s] = (x, y)
            self.canvas.text(x, y, s, *args, **kwargs)

        def __getattr__(self, name):
            return getattr(self.canvas, name)

    for width in (W, CW):
        (vx, vy, vw, vh), (mx, my, mw, mh) = view_button_rect(width), mode_button_rect(width)
        check(f"the two buttons of the {width} px layout are side by side and do not touch",
              vx + vw + 2 <= mx and (vy, vh) == (my, mh) and vx > width / 2 and mx + mw <= width, (view_button_rect(width), mode_button_rect(width)))

    def said(draw):
        canvas = Words()
        draw(canvas)
        return canvas.said

    for view, other in (("pve", "PVP"), ("pvp", "PVE")):
        S = Tracker().update(IN_GAME, 1.0)
        S.view = view
        for name, draw, width in (("full", panel, W), ("compact", compact_panel, CW)):
            words, (x, y, w, h) = said(lambda c: draw(c, S, grab=True)), view_button_rect(width)
            check(f"grabbed in {view}, the {name} panel offers {other}, inside its button",
                  other in words and x <= words[other][0] <= x + w and y <= words[other][1] <= y + h, words.get(other))
            check(f"... and nothing of it when it is not grabbed ({name}, {view})", other not in said(lambda c: draw(c, S)))
        check(f"... also over the telemetry's state, with no live data ({view})",
              other in said(lambda c: status_panel(c, UNREACHABLE, grab=True, view=view)))

    def top_right(draw, width, speed):
        """The pixels of the panel's top right corner, where the mode and the speed are."""
        frame = dict(IN_GAME, vehicle={"state": {"class_name": "A_B", "name": "B", "master_mode": {"mode": "VEHICLE_MASTER_MODE_SCM"},
                                                 "flight": {"instruments": {"speed": speed}}}})
        canvas = GdipCanvas(W, HMAX)
        canvas.begin()
        draw(canvas, Tracker().update(frame, 1.0), grab=True)
        canvas.end()
        data = bytes(canvas.buffer)
        return b"".join(data[(y * W + width - 140) * 4:(y * W + width - 4) * 4] for y in range(4, 28))

    for name, draw, width in (("full", panel, W), ("compact", compact_panel, CW)):
        check(f"nothing of the speed is seen around the {name} layout's buttons", top_right(draw, width, 212.0) == top_right(draw, width, 8888.0))
    for view, other in (("pve", "PVP"), ("pvp", "PVE")):
        waiting, _cfg, _keys = grabbed({"overlay.mode": view})
        waiting._canvas, waiting._drawn = Words(), None
        waiting._on_tick()
        check(f"with no live data the overlay's own button offers {other} too", other in waiting._canvas.said and view.upper() not in waiting._canvas.said,
              sorted(waiting._canvas.said))

    # The lowest panels: one line at the main menu in PVP without a group, and the
    # telemetry's state without a hint. The buttons shrink to fit and the edge is whole.
    AT_MENU = {"header": {"sequence": "1"}, "game": {"state": "GAME_STATE_FRONT_END"}}
    CONNECTING = {"state": "connecting", "target": "127.0.0.1:2942"}

    def lowest(kind, compact):
        """(height, draw) of one of those two panels."""
        width = CW if compact else W
        if kind == "status":
            return status_height(CONNECTING, width), lambda c, grab: status_panel(c, CONNECTING, width, grab=grab)
        S = Tracker().update(AT_MENU, 1.0)
        S.view = "pvp"
        return height(S, compact), lambda c, grab: (compact_panel if compact else panel)(c, S, grab=grab)

    for kind in ("menu", "status"):
        for compact in (False, True):
            name, width = f"{kind}, {'compact' if compact else 'full'}", CW if compact else W
            rows, draw = lowest(kind, compact)
            rects = [view_button_rect(width, rows), mode_button_rect(width, rows)]
            check(f"in the lowest panel both buttons are inside, with room for their word ({name})",
                  rows < 32 and all(y >= 2 and y + h <= rows - 2 and h >= 16 for _x, y, _w, h in rects), (rows, rects))
            canvas = GdipCanvas(W, HMAX)
            canvas.begin()
            draw(canvas, True)
            canvas.end()
            data = bytes(canvas.buffer)
            blues = [data[((rows - 1) * W + x) * 4] for x in range(12, width - 12, 4)]
            check(f"... and the bright edge goes all along the bottom ({name})", min(blues) > 150, min(blues))
    check("in a panel with room the buttons are where they were",
          mode_button_rect(W, 107) == mode_button_rect(W) == (W - 46, 6, 34, 20) and view_button_rect(CW, 40) == view_button_rect(CW))
    for where in ("at the menu, alone", "with no live data"):
        for end in ("top", "bottom"):
            alone, alone_cfg, alone_keys = grabbed({"overlay.mode": "pvp"})
            if where == "with no live data":
                alone._status = CONNECTING
            else:
                alone._on_frame(dict(AT_MENU))
            alone._on_tick()
            rows = height(alone._state) if where != "with no live data" else status_height(CONNECTING)
            x, y, w, h = view_button_rect(W, rows)
            alone._on_mouse("down", x + w // 2, y + 1 if end == "top" else y + h - 1)
            check(f"{where}, a click on the {end} of that button changes the mode",
                  rows < 32 and alone_cfg.saved == [("overlay.mode", "pve")], (rows, alone_cfg.saved))

    def on_button(overlay, compact=False):
        x, y, w, h = view_button_rect(CW if compact else W)
        return x + w // 2, y + h // 2

    for compact in (False, True):
        name = "compact" if compact else "full"
        clicked, clicked_cfg, clicked_keys = grabbed({"overlay.compact": compact})
        x, y = on_button(clicked, compact)
        clicked_keys.at = (clicked._window.x + x, clicked._window.y + y)
        clicked_keys.pressed = True
        clicked._on_mouse("down", x, y)
        clicked._on_tick()
        clicked._on_tick()
        check(f"a click on it in the {name} layout changes the mode once and saves it, and moves nothing",
              clicked_cfg.saved == [("overlay.mode", "pvp")] and clicked._compact is compact and not clicked._dragging, clicked_cfg.saved)
        clicked_keys.pressed = False
        clicked._on_tick()
        clicked_keys.pressed = True
        clicked._on_mouse("down", x, y)
        check(f"... and the next one brings PVE back ({name})", clicked_cfg.saved[1:] == [("overlay.mode", "pve")], clicked_cfg.saved)

    for button, saves in ((view_button_rect, ("overlay.mode", "pvp")), (mode_button_rect, ("overlay.compact", True))):
        alone, alone_cfg, alone_keys = grabbed()
        x, y = button(W)[0] + 5, button(W)[1] + 5
        alone_keys.at = (alone._window.x + x, alone._window.y + y)
        alone_keys.pressed = True
        alone._on_tick()  # the window's message never comes
        alone._on_tick()
        check(f"with the game in front the poll takes the click too, once ({saves[0]})", alone_cfg.saved == [saves] and not alone._dragging,
              alone_cfg.saved)
        alone._on_mouse("down", x, y)
        check(f"... and a message that comes late neither takes it again nor drags ({saves[0]})",
              alone_cfg.saved == [saves] and not alone._dragging, (alone_cfg.saved, alone._dragging))
        alone_keys.pressed = False
        alone._on_tick()
        alone_keys.at = (alone._window.x + 50, alone._window.y + 20)
        alone_keys.pressed = True
        alone._on_mouse("down", 50, 20)
        check(f"... nor stop the next press ({saves[0]})", alone._dragging)

    for saved, shows in (("pvp", False), ("pve", True), ("", True), (None, True), ("PVP", False), ("Pvp", False), ("war", True), (5, True)):
        live, _cfg, _keys = windowed({"overlay.mode": saved})
        live._on_frame(dict(IN_GAME))
        live._on_tick()
        check(f"overlay.mode {saved!r} is {'PVE' if shows else 'PVP'}", (live._state.view == "pve") is shows, live._state.view)
    from helpers.realtime.payload import participant_from_envelope  # noqa: E402

    def flying(speed):
        return [participant_from_envelope("Ana", {"cls": "A_B", "faces": [1.0] * 4, "hull": 1.0, "status": "FLYING",
                                                  "combat": {"mode": "SCM", "speed": speed, "boost": 1.0, "cm": [9, 9], "alarms": [], "hit": None}})]

    for compact, more in ((True, 0), (False, 1)):
        calm, _cfg, _keys = windowed({"overlay.mode": "pvp", "overlay.compact": compact})
        for number, speed in enumerate((200, 300)):
            calm.set_participants(flying(speed))
            calm._on_frame(dict(IN_GAME, header={"sequence": str(number)}))
            calm._on_tick()
            shown = len(calm._window.presented) if number == 0 else shown
        check(f"another pilot's speed draws the {'compact' if compact else 'full'} layout {'again' if more else 'no more: it is not there'}",
              len(calm._window.presented) == shown + more, (shown, len(calm._window.presented)))
    live, live_cfg, _keys = windowed()
    live._on_frame(dict(IN_GAME))
    live._on_tick()
    tall = live._window.presented[-1][1]
    live_cfg.values["overlay.mode"] = "pvp"  # SETTINGS saved it
    live._on_tick()
    check("a mode saved in SETTINGS shows on the next tick, without starting the overlay again", live._window.presented[-1][1] == tall - MISSION_H,
          (tall, live._window.presented[-1:]))
    live_cfg.values["overlay.mode"] = "pve"
    live._on_tick()
    check("... and the mission is still there when PVE comes back", live._state.mission and live._state.mission["title"] == "MY MISSION"
          and live._window.presented[-1][1] == tall)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
