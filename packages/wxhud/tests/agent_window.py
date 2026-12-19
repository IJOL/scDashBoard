r"""Edge cases of the window adapter the reviewer's test leaves open —
protocol "Before coding a task item", step 3 (packages/wxhud plan task 6).

My own checks, in the same style as the reviewer's: geometry away from
(0, 0) and under other widgets, a fractional scale, a resize under a still
pointer, disabled and hidden widgets, wheel remainders over several events,
keys with alt, and the invalidate slack at fractional coordinates.

Run from the repository root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_window.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


import wx  # noqa: E402

from wxhud.containers import Section  # noqa: E402
from wxhud.events import MouseEvent  # noqa: E402
from wxhud.testing import count as t_count, ensure_app  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widgets import Button, Label, Toggle  # noqa: E402
from wxhud.window import SurfaceWindow  # noqa: E402

ensure_app()
FRAMES = []


from wxhud.widget import Widget  # noqa: E402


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


def window_for(root, size=(300, 200), renderer="default"):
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


# 1. geometry away from (0, 0), under other widgets, at a fractional scale ----
header = Label("HEADER")
button = Button("GO")
board = Board((header, 0, 0, 300, 20), (button, 40, 60, 40, 20))
window = window_for(board)
window.scale = 1.25
send_mouse(window, wx.wxEVT_MOTION, 75, 95)  # physical (75, 95) / 1.25 = logical (60, 76)
check("a motion under a header hovers the button below it at a fractional scale",
      window.surface.hovered is button, window.surface.hovered)
send_mouse(window, wx.wxEVT_LEFT_DOWN, 75, 95)
send_mouse(window, wx.wxEVT_LEFT_UP, 75, 95)
check("... and clicks it", window.surface.captured is None)
window.scale = 1.0

# 2. a resize under a still pointer keeps the hover of what is still there ----
window = window_for(Board((button, 40, 60, 40, 20)))
send_mouse(window, wx.wxEVT_MOTION, 60, 70)
check("the button is hovered before the resize", window.surface.hovered is button)
window.SetSize((400, 300))
send_mouse(window, wx.wxEVT_MOTION, 60, 70)
check("after a resize the pointer still hovers it (the rect did not move)",
      window.surface.hovered is button, window.surface.hovered)
window.SetSize((50, 50))
check("a shrink under a still pointer leaves the hover alone until a move",
      window.surface.hovered is button, window.surface.hovered)

# 3. disabled and hidden widgets inside the window ----------------------------
off = Button("OFF")
off.set_enabled(False)
hidden = Button("HID")
hidden.set_visible(False)
window = window_for(Board((off, 40, 60, 40, 20), (hidden, 40, 90, 40, 20)))
send_mouse(window, wx.wxEVT_LEFT_DOWN, 60, 70)
send_mouse(window, wx.wxEVT_LEFT_UP, 60, 70)
check("a press over a disabled button captures nothing", window.surface.captured is None
      and window.surface.hovered is None, window.surface.hovered)
send_mouse(window, wx.wxEVT_LEFT_DOWN, 60, 100)
send_mouse(window, wx.wxEVT_LEFT_UP, 60, 100)
check("a press over a hidden button reaches nothing", window.surface.captured is None)

# 4. wheel remainders over several events, and clamping at the ends -----------
from wxhud.layout import Column  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402


class Box(Widget):
    def __init__(self, w, h):
        super().__init__()
        self.natural = (w, h)

    def measure(self, painter, width):
        return self.natural


view = ScrollView(Column(*[Box(50, 20) for _ in range(50)]))
view.flex = 1
window = window_for(Column(view))
send_mouse(window, wx.wxEVT_MOUSEWHEEL, 50, 50, rotation=-60, delta=120)
send_mouse(window, wx.wxEVT_MOUSEWHEEL, 50, 50, rotation=-60, delta=120)
send_mouse(window, wx.wxEVT_MOUSEWHEEL, 50, 50, rotation=-60, delta=120)
check("three thirds of a notch scroll one notch", view.offset == 3 * T.row_h, view.offset)
send_mouse(window, wx.wxEVT_MOUSEWHEEL, 50, 50, rotation=+600, delta=120)
check("spinning up clamps at the top", view.offset == 0, view.offset)
# unambiguous burst: five notches in one event, far from any clamp
burst = ScrollView(Column(*[Box(50, 20) for _ in range(50)]))
burst.flex = 1
window = window_for(Column(burst))
send_mouse(window, wx.wxEVT_MOUSEWHEEL, 50, 50, rotation=-600, delta=120)
check("one event of five notches scrolls five steps", burst.offset == 5 * 3 * T.row_h,
      burst.offset)

# 5. keys with alt, and a letter key down without modifiers -------------------
log = []


class Rec(Widget):
    focusable = True

    def on_key(self, event):
        log.append((event.key, event.mods, event.char))
        return True


window = window_for(Board((Rec(), 10, 10, 20, 20)))
send_key(window, wx.wxEVT_KEY_DOWN, wx.WXK_TAB)
send_key(window, wx.wxEVT_KEY_DOWN, ord("K"), alt=True)
check("alt+K arrives from the key down as char 'k' with alt",
      log == [("char", frozenset({"alt"}), "k")], log)
log.clear()
send_key(window, wx.wxEVT_KEY_DOWN, ord("K"))
check("a bare letter key down is skipped, so EVT_CHAR follows", log == [], log)
send_key(window, wx.wxEVT_CHAR, ord("K"), unicode=ord("K"))
check("EVT_CHAR carries the printable character as it is",
      log == [("char", frozenset(), "K")], log)

# 6. the invalidate slack at fractional coordinates ---------------------------
calls = []
window = window_for(Board())
window.scale = 1.5
window.RefreshRect = lambda rect, eraseBackground=True: calls.append((wx.Rect(rect), eraseBackground))
window.surface.invalidate((10.4, 10.4, 5.3, 5.3))
rect, erase = calls[-1]
check("a fractional logical rect refreshes a physical rect rounded outward",
      rect.x <= 15.6 and rect.y <= 15.6 and rect.x + rect.width >= 23.55
      and rect.y + rect.height >= 23.55 and rect.x >= 14 and rect.y >= 14
      and rect.x + rect.width <= 25 and rect.y + rect.height <= 25 and erase is False,
      (rect, erase))

# 7. leaving the window while something is captured keeps the hover -----------
window = window_for(Board((button, 40, 60, 40, 20)))
send_mouse(window, wx.wxEVT_MOTION, 60, 70)
send_mouse(window, wx.wxEVT_LEFT_DOWN, 60, 70)
send_mouse(window, wx.wxEVT_LEAVE_WINDOW, 0, 0)
check("leaving while captured keeps the hover (the drag owns the pointer)",
      window.surface.hovered is button and window.surface.captured is button,
      window.surface.hovered)
if window.HasCapture():
    window.ReleaseMouse()  # no capture left behind at exit

# 8. values: the scale setter and odd wheels ---------------------------------
window = window_for(Board())
for bad in (0, -2, float("nan"), float("inf"), None, ""):
    window.scale = bad
    check(f"scale {bad!r} falls back to 1.0", window.scale == 1.0, window.scale)
view = ScrollView(Column(*[Box(50, 20) for _ in range(50)]))
view.flex = 1
window = window_for(Column(view))
send_mouse(window, wx.wxEVT_MOUSEWHEEL, 50, 50, rotation=-120, delta=0)
check("a wheel event of zero delta falls back to 120", view.offset == 3 * T.row_h, view.offset)
send_mouse(window, wx.wxEVT_MOUSEWHEEL, 50, 50, rotation=0, delta=120)
check("a wheel event of zero rotation does nothing", view.offset == 3 * T.row_h, view.offset)

# 9. geometry: rects off the natural size, fractional hits, overlaps ---------
wide = Toggle(True)
window = window_for(Board((wide, 40, 60, 200, 40)))
bmp = window.render_to_bitmap()
check("a Toggle in a rect larger than its natural size keeps its pill at the start",
      t_count(bmp, (40, 60, 32, 40), T.cyan) > 0 and t_count(bmp, (100, 60, 140, 40), T.cyan) == 0,
      t_count(bmp, (40, 60, 32, 40), T.cyan))
small = Button("A CAPTION FAR TOO LONG FOR THIS BUTTON")
window = window_for(Board((small, 40, 60, 50, 20)))
bmp = window.render_to_bitmap()
check("a Button in a rect smaller than its natural size draws nothing past it",
      t_count(bmp, (95, 60, 200, 20), T.cyan) == 0)
frac = Button("F")
window = window_for(Board((frac, 40, 60, 40, 20)))
window.scale = 1.25
send_mouse(window, wx.wxEVT_MOTION, 81, 81)  # logical (64.8, 64.8): inside; at scale 1 it is outside
check("a fractional hit-test position hovers what is under it",
      window.surface.hovered is frac, window.surface.hovered)
window.scale = 1.0
lower, upper = Button("L"), Button("U")
window = window_for(Board((lower, 40, 60, 40, 20), (upper, 60, 70, 40, 20)))
send_mouse(window, wx.wxEVT_MOTION, 70, 80)  # inside both: the later child is on top
check("overlapping widgets hover the topmost one", window.surface.hovered is upper,
      window.surface.hovered)

# 10. state: the pressed flag and a removed holder ---------------------------
pressed_button = Button("P")
window = window_for(Board((pressed_button, 40, 60, 40, 20)))
send_mouse(window, wx.wxEVT_MOTION, 60, 70)
send_mouse(window, wx.wxEVT_LEFT_DOWN, 60, 70)
check("a press marks the widget pressed and captures it",
      pressed_button.pressed and window.surface.captured is pressed_button)
send_mouse(window, wx.wxEVT_LEFT_UP, 200, 150)
check("an up outside unpresses and releases the capture",
      not pressed_button.pressed and window.surface.captured is None)
holder = Button("H")
window = window_for(Board((holder, 40, 60, 40, 20)))
window.surface.focus(holder)
send_mouse(window, wx.wxEVT_MOTION, 60, 70)
window.surface.root.remove(holder)
check("removing the focused, hovered widget clears both",
      window.surface.focused is None and window.surface.hovered is None,
      (window.surface.focused, window.surface.hovered))

# 11. change: a section expanding under a still pointer ----------------------
section = Section("Telemetry", Label("Port"), advanced=(Toggle(),))
sibling = Label("Below")
window = window_for(Column(section, sibling))
send_mouse(window, wx.wxEVT_MOTION, 150, 20)
before_y = sibling.rect[1]
send_mouse(window, wx.wxEVT_LEFT_DOWN, 280, 10)  # the ADVANCED link
send_mouse(window, wx.wxEVT_LEFT_UP, 280, 10)
check("the section expands under a still pointer and the sibling moves",
      section.expanded and sibling.rect[1] > before_y,
      (section.expanded, sibling.rect[1], before_y))
send_mouse(window, wx.wxEVT_MOTION, 150, int(sibling.rect[1]) + 5)
check("a move after the expansion hovers the moved sibling",
      window.surface.hovered is sibling, window.surface.hovered)

# 12. the real window: paint, every key, sound capture, vertical wheel -----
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
    """Takes wx.AutoBufferedPaintDC's place: a memory DC on a client bitmap."""

    def __init__(self, target):
        width, height = target.GetClientSize()
        self.bitmap = wx.Bitmap(width, height, 32)
        super().__init__(self.bitmap)
        painted.append(self)


class Swatch(Widget):
    """Fills its rect with the theme's CYAN."""

    def paint(self, painter):
        x, y, w, h = self.rect
        painter.rect(x, y, w, h, fill=painter.theme.cyan)


def paint_headless(window, region_box):
    """Drive EVT_PAINT with a memory DC in place of the buffered one."""
    window.GetUpdateRegion = lambda: wx.Region(*region_box)
    del painted[:]
    original_dc = wx.AutoBufferedPaintDC
    wx.AutoBufferedPaintDC = StandInPaintDC
    try:
        paint_event = wx.PyEvent(window.GetId(), wx.wxEVT_PAINT)
        paint_event.SetEventObject(window)
        window.GetEventHandler().ProcessEvent(paint_event)
    finally:
        wx.AutoBufferedPaintDC = original_dc
    if not painted:
        return None
    dc = painted[0]
    dc.SelectObject(wx.NullBitmap)
    return dc.bitmap.ConvertToImage()


def is_cyan(image, px, py):
    return (image.GetRed(px, py), image.GetGreen(px, py), image.GetBlue(px, py)) == T.cyan


window = window_for(Board((Swatch(), 10, 10, 20, 20)), size=(100, 80), renderer="default")
image = paint_headless(window, (0, 0, 100, 80))
check("EVT_PAINT draws the surface through the window's update region",
      image is not None and is_cyan(image, 20, 20), image is not None)
image = paint_headless(window, (0, 0, 0, 0))
check("an empty update region paints the whole client area",
      image is not None and is_cyan(image, 20, 20))
image = paint_headless(window, (0, 0, 5, 5))
check("a partial region skips the widget outside it",
      image is not None and not is_cyan(image, 20, 20))
window.scale = 1.5
image = paint_headless(window, (31, 31, 4, 4))  # a physical box over the swatch's corner
check("the update region is divided by the scale before skipping",
      image is not None and is_cyan(image, 31, 31), image is not None)
window.scale = 1.0
check("the window asks for every key (WANTS_CHARS)",
      bool(window.GetWindowStyleFlag() & wx.WANTS_CHARS))

log = []
window = window_for(Board((Logger(log), 10, 10, 50, 30)))
send_mouse(window, wx.wxEVT_LEFT_UP, 20, 20)
check("an up with no down before it still reaches the surface", "up" in log, log)

hold_clicks = []
held = Button("HOLD", on_click=lambda: hold_clicks.append(1))
window = window_for(Board((held, 10, 10, 60, 22)))
send_mouse(window, wx.wxEVT_MOTION, 20, 20)
send_mouse(window, wx.wxEVT_LEFT_DOWN, 20, 20)
lost = wx.MouseCaptureLostEvent(window.GetId())
lost.SetEventObject(window)
window.GetEventHandler().ProcessEvent(lost)
check("losing the capture mid-press releases the press",
      window.surface.captured is None and not held.pressed, (window.surface.captured, held.pressed))
check("... and the lost capture never clicks", hold_clicks == [], hold_clicks)
if window.HasCapture():
    window.ReleaseMouse()

twice = []
double = Button("TWICE", on_click=lambda: twice.append(1))
window = window_for(Board((double, 10, 10, 60, 22)))
for kind in (wx.wxEVT_LEFT_DOWN, wx.wxEVT_LEFT_UP, wx.wxEVT_LEFT_DCLICK, wx.wxEVT_LEFT_UP):
    send_mouse(window, kind, 20, 20)
check("a double click counts two clicks: DCLICK is a press too", twice == [1, 1], twice)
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
check("a horizontal wheel does not scroll vertically", view.offset == 0, view.offset)

window = window_for(Board())
window.GetDPIScaleFactor = lambda: 2.0
dpi_event = wx.PyEvent(window.GetId(), wx.wxEVT_DPI_CHANGED)
dpi_event.SetEventObject(window)
window.GetEventHandler().ProcessEvent(dpi_event)
check("EVT_DPI_CHANGED re-reads the scale",
      window.scale == 2.0 and abs(window.surface.size[0] - 150) < 0.01
      and abs(window.surface.size[1] - 100) < 0.01, (window.scale, window.surface.size))

for frame in FRAMES:
    frame.Destroy()

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
