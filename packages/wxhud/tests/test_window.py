r"""Acceptance tests for the wxhud window adapter and the gallery — plan
docs/superpowers/plans/2026-12-19-wxhud-core.md, task 6.

Written by the reviewer before the code: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong).

Rules these checks pin, beyond the plan's list:
- `SurfaceWindow.renderer` holds the renderer it chose, "direct2d" or
  "default"; "auto" picks Direct2D when the machine has it.
- `scale` can be set (the tests do): the surface is laid out again at the
  logical size, physical / scale; so is a resize of the window.
- The window paints with the same path `render_to_bitmap()` uses, with the
  window's renderer: on the default renderer at scale 1 that equals
  `testing.paint(surface)` pixel for pixel, and the same scene drawn by a
  Direct2D window differs in its text; at scale 1.5 a widget at logical
  (10, 10, 20, 20) covers physical (15, 15)-(45, 45).
- An invalidated logical rect refreshes the physical rect that covers it,
  rounded outward (at most a pixel of slack per side), without erasing the
  background.
- Mouse: left down / up, motion, leaving the window and the wheel become
  surface events in logical coordinates. A wheel event carries whole
  notches, rotation / delta, keeping the remainder for the next event (a
  touchpad sends fractions of a notch). Leaving the window clears the
  hover. A left down gives the window the keyboard focus (`SetFocus`).
- Keys: a key down sends the named keys (tab, enter — the numpad's too —
  space, escape, left, right, up, down, home, end, pageup, pagedown,
  backspace, delete) with ctrl / shift / alt; a letter with Ctrl or Alt
  held arrives as KeyEvent("char", mods, the letter in lower case) from the
  key down, because Windows turns Ctrl+A into a control character;
  printable characters come from EVT_CHAR as KeyEvent("char", mods, char).
- The gallery (`packages/wxhud/examples/gallery.py`) shows nothing when it
  is imported: `make_frame()` builds its framed wx.Frame, laid out but not
  shown, holding a SurfaceWindow whose tree holds a Tabs (its root in plan
  1, inside the HudFrame's Chrome since plan 2 task 6), with every widget
  kind of the plan in it (a disabled Button among them); running the file
  calls `make_frame()`, shows the frame and runs the app.
- Nothing here ever shows a window: frames are created, driven through
  `ProcessEvent` and destroyed.

Rules added by the review of task 6 (section 6, items 102-105):
- EVT_PAINT draws the surface. A paint event cannot be built in Python, so
  the test sends a generic event of type wxEVT_PAINT, puts a memory DC in
  the place of `wx.AutoBufferedPaintDC` and shadows the window's
  `GetUpdateRegion()` with the whole client area: create the paint DC as
  `wx.AutoBufferedPaintDC(self)` and read the region from the window — a DC
  has no `GetUpdateRegion` (item 102).
- The window asks for every key (`wx.WANTS_CHARS`): without it a frame's
  keyboard navigation takes Tab, Enter and the arrows before the window
  sees them (item 103).
- Mouse capture: capture only when not captured and release only when
  captured, so an up with no down before it (a press that began outside)
  still reaches the surface; a lost capture (Alt+Tab or a dialog
  mid-press) releases the press; a double click's second press arrives as
  EVT_LEFT_DCLICK and is a press too (item 104).
- A horizontal wheel (a tilt, a touchpad swipe) does not scroll
  vertically (item 105).
- The scale-1 check sets `scale = 1.0` first: the monitor's factor need not
  be 1 (flagged by the coding agent under item 101).

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_window.py
"""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


import wx  # noqa: E402

import wxhud  # noqa: E402
from wxhud.containers import Section, Tabs  # noqa: E402
from wxhud.layout import Column  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.testing import count, differs, ensure_app, paint, pixel  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Bar, Button, Label, Note, Segmented, StatusDot, Toggle  # noqa: E402
from wxhud.window import SurfaceWindow  # noqa: E402

ensure_app()
FRAMES = []


class Board(Widget):
    """Places each (widget, x, y, w, h) at that rect."""

    def __init__(self, *spots):
        super().__init__()
        self.spots = spots
        for spot in spots:
            self.add(spot[0])

    def layout(self, x, y, w, h):
        self.rect = (x, y, w, h)
        for widget, sx, sy, sw, sh in self.spots:
            widget.layout(sx, sy, sw, sh)


class Swatch(Widget):
    """Fills its rect with the theme's CYAN."""

    def paint(self, painter):
        x, y, w, h = self.rect
        painter.rect(x, y, w, h, fill=painter.theme.cyan)


class Box(Widget):
    def __init__(self, w, h):
        super().__init__()
        self.natural = (w, h)

    def measure(self, painter, width):
        return self.natural


class Rec(Widget):
    """A focusable widget that logs every key event as (name, key, mods, char)."""

    focusable = True

    def __init__(self, name, log):
        super().__init__()
        self.name = name
        self.log = log

    def on_key(self, event):
        self.log.append((self.name, event.key, event.mods, event.char))
        return True


def window_for(root, size=(300, 200), renderer="auto"):
    frame = wx.Frame(None)
    FRAMES.append(frame)
    window = SurfaceWindow(frame, root, renderer=renderer)
    window.SetSize(size)
    return window


def send_mouse(window, kind, x, y, rotation=0, delta=120):
    event = wx.MouseEvent(kind)
    event.SetPosition(wx.Point(int(x), int(y)))
    event.SetEventObject(window)
    if rotation:
        event.SetWheelRotation(rotation)
        event.SetWheelDelta(delta)
    window.GetEventHandler().ProcessEvent(event)


def send_key(window, kind, code, unicode=None, ctrl=False, shift=False, alt=False):
    event = wx.KeyEvent(kind)
    event.SetKeyCode(code)
    if unicode is not None:
        event.SetUnicodeKey(unicode)
    event.SetControlDown(ctrl)
    event.SetShiftDown(shift)
    event.SetAltDown(alt)
    event.SetEventObject(window)
    window.GetEventHandler().ProcessEvent(event)


def near(pair, expected, tol=0.01):
    return all(abs(a - b) <= tol for a, b in zip(pair, expected))


def descendants(widget):
    yield widget
    for child in widget.children:
        yield from descendants(child)


def wx_descendants(window):
    for child in window.GetChildren():
        yield child
        yield from wx_descendants(child)


# 1. the window, its renderer and its size ----------------------------------------------------------
check("the package exports SurfaceWindow", getattr(wxhud, "SurfaceWindow", None) is SurfaceWindow)
window = window_for(Board())
check("'auto' picks Direct2D on this machine", window.renderer == "direct2d", window.renderer)
check("a SurfaceWindow paints its background itself", window.GetBackgroundStyle() == wx.BG_STYLE_PAINT)
check("'default' keeps the default renderer", window_for(Board(), renderer="default").renderer == "default")
window.scale = 1.0  # the monitor's factor need not be 1 (flagged by the coding agent under item 101)
check("at scale 1 the logical size is the physical size", near(window.surface.size, (300, 200)), window.surface.size)
window.scale = 1.5
check("at scale 1.5 the surface is laid out at physical / 1.5", near(window.surface.size, (200, 400 / 3)),
      window.surface.size)
window.SetSize((360, 240))
check("a resize lays the surface out again at the new logical size", near(window.surface.size, (240, 160)),
      window.surface.size)

# 2. painting --------------------------------------------------------------------------------------------
scene = Board((Swatch(), 10, 10, 20, 20), (Button("APPLY"), 60, 10, 80, 22))
window = window_for(scene, renderer="default")
check("render_to_bitmap() equals testing.paint(surface) on the default renderer",
      not differs(window.render_to_bitmap(), paint(window.surface), (0, 0, 300, 200)))
direct = window_for(Board((Swatch(), 10, 10, 20, 20), (Button("APPLY"), 60, 10, 80, 22)), renderer="direct2d")
check("render_to_bitmap() draws with the window's renderer: the same scene's text differs on Direct2D",
      differs(direct.render_to_bitmap(), window.render_to_bitmap(), (0, 0, 300, 200)))
window = window_for(Board((Swatch(), 10, 10, 20, 20)), renderer="default")
window.scale = 1.5
bmp = window.render_to_bitmap()
check("render_to_bitmap() has the physical size", (bmp.GetWidth(), bmp.GetHeight()) == (300, 200),
      (bmp.GetWidth(), bmp.GetHeight()))
check("at scale 1.5 a widget at logical (10, 10, 20, 20) covers physical (15, 15)-(45, 45)",
      pixel(bmp, 16, 16) == T.cyan and pixel(bmp, 44, 44) == T.cyan
      and pixel(bmp, 13, 13) == T.background and pixel(bmp, 46, 46) == T.background,
      (pixel(bmp, 16, 16), pixel(bmp, 44, 44), pixel(bmp, 13, 13), pixel(bmp, 46, 46)))

calls = []
window.RefreshRect = lambda rect, eraseBackground=True: calls.append((wx.Rect(rect), eraseBackground))
window.surface.invalidate((10, 10, 5, 5))
if calls:
    rect, erase = calls[-1]
    check("an invalidated logical rect refreshes the physical rect covering it, rounded outward",
          rect.x <= 15 and rect.y <= 15 and rect.x + rect.width >= 23 and rect.y + rect.height >= 23, rect)
    check("... with at most a pixel of slack per side",
          rect.x >= 14 and rect.y >= 14 and rect.x + rect.width <= 24 and rect.y + rect.height <= 24, rect)
    check("... and without erasing the background", erase is False, erase)
else:
    check("an invalidated logical rect refreshes the physical rect covering it, rounded outward", False,
          "RefreshRect was not called")

# 3. the mouse at scale 1.5 ----------------------------------------------------------------------------
clicks = []
button = Button("GO", on_click=lambda: clicks.append(1))
window = window_for(Board((button, 50, 30, 40, 20)))
window.scale = 1.5
focus_calls = []
window.SetFocus = lambda: focus_calls.append(1)
send_mouse(window, wx.wxEVT_MOTION, 75, 45)
check("a motion at physical (75, 45) hovers the widget at logical (50, 30)", window.surface.hovered is button,
      window.surface.hovered)
send_mouse(window, wx.wxEVT_LEFT_DOWN, 75, 45)
send_mouse(window, wx.wxEVT_LEFT_UP, 75, 45)
check("a left down and up there click it", clicks == [1], clicks)
check("a left down gives the window the keyboard focus", focus_calls != [], focus_calls)
send_mouse(window, wx.wxEVT_LEAVE_WINDOW, 0, 0)
check("leaving the window clears the hover", window.surface.hovered is None, window.surface.hovered)
send_mouse(window, wx.wxEVT_LEFT_DOWN, 82, 52)
send_mouse(window, wx.wxEVT_LEFT_UP, 82, 52)
check("a click with no motion before it still reaches the widget", clicks == [1, 1], clicks)

view = ScrollView(Column(*[Box(50, 20) for _ in range(50)]))
view.flex = 1
window = window_for(Column(view))
send_mouse(window, wx.wxEVT_MOUSEWHEEL, 50, 50, rotation=-240, delta=120)
check("a wheel event of -240 / 120 scrolls two notches down", view.offset == 2 * 3 * T.row_h, view.offset)
send_mouse(window, wx.wxEVT_MOUSEWHEEL, 50, 50, rotation=-60, delta=120)
check("half a notch does not scroll yet", view.offset == 2 * 3 * T.row_h, view.offset)
send_mouse(window, wx.wxEVT_MOUSEWHEEL, 50, 50, rotation=-60, delta=120)
check("... and a second half completes the notch", view.offset == 3 * 3 * T.row_h, view.offset)

# 4. keys ---------------------------------------------------------------------------------------------
log = []
first, second = Rec("first", log), Rec("second", log)
window = window_for(Board((first, 10, 10, 20, 20), (second, 40, 10, 20, 20)))
send_key(window, wx.wxEVT_KEY_DOWN, wx.WXK_TAB)
check("Tab moves the surface focus", window.surface.focused is first, window.surface.focused)
send_key(window, wx.wxEVT_KEY_DOWN, wx.WXK_TAB, shift=True)
check("Shift+Tab goes back (and wraps)", window.surface.focused is second, window.surface.focused)
named = {wx.WXK_SPACE: "space", wx.WXK_RETURN: "enter", wx.WXK_NUMPAD_ENTER: "enter", wx.WXK_ESCAPE: "escape",
         wx.WXK_LEFT: "left", wx.WXK_RIGHT: "right", wx.WXK_UP: "up", wx.WXK_DOWN: "down", wx.WXK_HOME: "home",
         wx.WXK_END: "end", wx.WXK_PAGEUP: "pageup", wx.WXK_PAGEDOWN: "pagedown", wx.WXK_BACK: "backspace",
         wx.WXK_DELETE: "delete"}
wrong = []
for code, name in named.items():
    log.clear()
    send_key(window, wx.wxEVT_KEY_DOWN, code)
    if log != [("second", name, frozenset(), "")]:
        wrong.append((name, list(log)))
check("every named key reaches the focused widget by its name", wrong == [], wrong)
log.clear()
send_key(window, wx.wxEVT_KEY_DOWN, wx.WXK_RIGHT, ctrl=True, shift=True)
check("the modifiers come along", log == [("second", "right", frozenset({"ctrl", "shift"}), "")], log)
log.clear()
send_key(window, wx.wxEVT_CHAR, ord("a"), unicode=ord("a"))
check("a printable character arrives as char", log == [("second", "char", frozenset(), "a")], log)
log.clear()
send_key(window, wx.wxEVT_KEY_DOWN, ord("A"), ctrl=True)
check("Ctrl+A arrives from the key down as char 'a' with ctrl",
      log == [("second", "char", frozenset({"ctrl"}), "a")], log)
# 2026-12-25: AltGr is Ctrl+Alt. wx takes them off a character that it makes only when the
# character has a byte in the C library's locale: @ has one, the euro sign has none, and it
# came with both, as a shortcut that no field writes.
for sign in "@\u20ac\u0142":
    for held in (False, True):
        log.clear()
        send_key(window, wx.wxEVT_CHAR, ord(sign) if ord(sign) < 128 else 0, unicode=ord(sign), ctrl=held, alt=held)
        check(f"a character of AltGr arrives as what it is ({ascii(sign)}, {'with' if held else 'without'} Ctrl+Alt on it)",
              log == [("second", "char", frozenset(), sign)], log)
log.clear()
send_key(window, wx.wxEVT_CHAR, 0, unicode=ord("\u20ac"), ctrl=True, alt=True, shift=True)
check("... and keeps Shift", log == [("second", "char", frozenset({"shift"}), "\u20ac")], log)
for held in ("ctrl", "alt"):
    log.clear()
    send_key(window, wx.wxEVT_CHAR, ord("1"), unicode=ord("1"), **{held: True})
    check(f"with {held} alone it is a shortcut still", log == [("second", "char", frozenset({held}), "1")], log)

# 5. the gallery and the README --------------------------------------------------------------------------
gallery_path = ROOT / "examples" / "gallery.py"
check("examples/gallery.py exists", gallery_path.exists())
if gallery_path.exists():
    shown_before = [w for w in wx.GetTopLevelWindows() if w.IsShown()]
    spec = importlib.util.spec_from_file_location("wxhud_gallery", gallery_path)
    gallery = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gallery)
    check("importing the gallery shows nothing", [w for w in wx.GetTopLevelWindows() if w.IsShown()] == shown_before)
    make_frame = getattr(gallery, "make_frame", None)
    check("the gallery has make_frame()", callable(make_frame))
    if callable(make_frame):
        frame = make_frame()
        FRAMES.append(frame)
        check("make_frame() returns a wx.Frame, not shown", isinstance(frame, wx.Frame) and not frame.IsShown())
        hosts = [child for child in wx_descendants(frame) if isinstance(child, SurfaceWindow)]
        check("... holding a SurfaceWindow whose tree holds a Tabs",
              len(hosts) == 1 and any(isinstance(w, Tabs) for w in descendants(hosts[0].surface.root)),
              hosts)
        if hosts:
            kinds = {type(widget) for widget in descendants(hosts[0].surface.root)}
            wanted = {Label, Note, StatusDot, Bar, Button, Toggle, Segmented, Section, ScrollView}
            check("... with every widget kind of the plan in it", wanted <= kinds,
                  sorted(kind.__name__ for kind in wanted - kinds))
            check("... a disabled Button among them",
                  any(isinstance(w, Button) and not w.enabled for w in descendants(hosts[0].surface.root)))
            shot = hosts[0].render_to_bitmap()
            area = shot.GetWidth() * shot.GetHeight()
            check("... laid out: its window has a real size and draws something",
                  shot.GetWidth() >= 200 and shot.GetHeight() >= 150
                  and count(shot, (0, 0, shot.GetWidth(), shot.GetHeight()), T.background, tol=0) < area,
                  (shot.GetWidth(), shot.GetHeight()))
readme = (ROOT / "README.md").read_text(encoding="utf-8")
check("the README names SurfaceWindow and how to run the gallery",
      "SurfaceWindow" in readme and "gallery.py" in readme)

# 6. review of task 6: a real paint, every key, the mouse capture, a sideways wheel --------------------
class Logger(Widget):
    """Logs the kind of every mouse event that reaches it."""

    def __init__(self, log):
        super().__init__()
        self.log = log

    def on_mouse(self, event):
        self.log.append(event.kind)
        return False


painted = []


class StandInPaintDC(wx.MemoryDC):
    """Takes wx.AutoBufferedPaintDC's place: a memory DC on a bitmap of the client size."""

    def __init__(self, target):
        width, height = target.GetClientSize()
        self.bitmap = wx.Bitmap(width, height, 32)
        super().__init__(self.bitmap)
        painted.append(self)


window = window_for(Board((Swatch(), 10, 10, 20, 20)), size=(100, 80), renderer="default")
window.GetUpdateRegion = lambda: wx.Region(0, 0, 100, 80)
original_dc = wx.AutoBufferedPaintDC
wx.AutoBufferedPaintDC = StandInPaintDC
try:
    paint_event = wx.PyEvent(window.GetId(), wx.wxEVT_PAINT)
    paint_event.SetEventObject(window)
    window.GetEventHandler().ProcessEvent(paint_event)
finally:
    wx.AutoBufferedPaintDC = original_dc
drawn = None
if painted:
    painted[0].SelectObject(wx.NullBitmap)
    drawn = pixel(painted[0].bitmap, 20, 20)
check("EVT_PAINT draws the surface (item 102)", drawn == T.cyan, drawn)
check("the window asks for every key: wx.WANTS_CHARS (item 103)",
      bool(window.GetWindowStyleFlag() & wx.WANTS_CHARS))

log = []
window = window_for(Board((Logger(log), 10, 10, 50, 30)))
send_mouse(window, wx.wxEVT_LEFT_UP, 20, 20)
check("an up with no down before it (a press that began outside) still reaches the surface (item 104)",
      "up" in log, log)

held = Button("HOLD")
window = window_for(Board((held, 10, 10, 60, 22)))
send_mouse(window, wx.wxEVT_MOTION, 20, 20)
send_mouse(window, wx.wxEVT_LEFT_DOWN, 20, 20)
lost = wx.MouseCaptureLostEvent(window.GetId())
lost.SetEventObject(window)
window.GetEventHandler().ProcessEvent(lost)
check("losing the mouse capture mid-press releases the press (item 104)",
      window.surface.captured is None and not held.pressed, (window.surface.captured, held.pressed))
if window.HasCapture():
    window.ReleaseMouse()

twice = []
double = Button("TWICE", on_click=lambda: twice.append(1))
window = window_for(Board((double, 10, 10, 60, 22)))
for kind in (wx.wxEVT_LEFT_DOWN, wx.wxEVT_LEFT_UP, wx.wxEVT_LEFT_DCLICK, wx.wxEVT_LEFT_UP):
    send_mouse(window, kind, 20, 20)
check("a double click counts two clicks: EVT_LEFT_DCLICK is a press too (item 104)", twice == [1, 1], twice)
halves = []
window.surface.dispatch_mouse = lambda event: halves.append((event.kind, event.double))
for kind in (wx.wxEVT_LEFT_DOWN, wx.wxEVT_LEFT_UP, wx.wxEVT_LEFT_DCLICK, wx.wxEVT_LEFT_UP):
    send_mouse(window, kind, 20, 20)
check("... and its second press says that it is one", halves == [("down", False), ("up", False), ("down", True), ("up", False)], halves)
del window.surface.dispatch_mouse
if window.HasCapture():
    window.ReleaseMouse()

view = ScrollView(Column(*[Box(50, 20) for _ in range(50)]))
view.flex = 1
window = window_for(Column(view))
sideways = wx.MouseEvent(wx.wxEVT_MOUSEWHEEL)
sideways.SetPosition(wx.Point(50, 50))
sideways.SetWheelRotation(-120)
sideways.SetWheelDelta(120)
sideways.SetWheelAxis(wx.MOUSE_WHEEL_HORIZONTAL)
sideways.SetEventObject(window)
window.GetEventHandler().ProcessEvent(sideways)
check("a horizontal wheel (a tilt, a touchpad swipe) does not scroll vertically (item 105)", view.offset == 0,
      view.offset)

for frame in FRAMES:
    frame.Destroy()

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
