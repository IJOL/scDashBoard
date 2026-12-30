r"""Edge cases of the wxhud window chrome, HudFrame and confirm dialog
(plan 2, task 5, review item 132) that the reviewer's test_frame_dialog.py
leaves open — protocol "Before coding a task item", step 3.

The reviewer's test pins the interfaces, fit_geometry's cases, the chrome's
look and input, HudFrame's construction, caption, drag, close, minimize and
focus-clearing, and the dialog's answers. These checks cover what it leaves
out: the chrome at a rect away from (0, 0), an empty subtitle, no buttons,
a disabled chrome, presses at the row's edges and the grip's exact corner,
set_status's off and unknown states, fit_geometry with no displays, a grab
point on a display boundary, min_size beyond a display, float coordinates,
a drag with no on_geometry and no wx capture, two drags in a row, a dialog
with empty and very long message lines, a second answer, confirm() with a
parent, Escape with no button focused, and the close icon under danger.

Nothing here shows a window and nothing runs a real native drag: every
entry point that could show, restore, maximize, raise, iconize or run a
window modally is a stub (Restore, Maximize and Raise record into SHOWN,
Iconize(True) into a list of its own, as test_review_p2t5.py does), the
Win32 calls a drag would make are recorded, wx.Window.SetFocus is a
recorder, and chrome.native_drag is replaced with a recorder. Run from the
repo root:

    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_frame_dialog.py
"""

import contextlib
import ctypes
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


def section(title, body):
    """Run one group of checks; an exception is a FAIL line, not a traceback."""
    try:
        body()
    except Exception as error:  # noqa: BLE001 - reported as a failure
        frame = traceback.extract_tb(error.__traceback__)[-1]
        check(f"{title}: runs to the end without raising", False,
              f"{type(error).__name__}: {error} at {Path(frame.filename).name}:{frame.lineno}")


# -- safety nets, before anything drags or shows ------------------------------------------------------
# Win32 calls that could show, raise, activate or drag a window are recorded,
# never made.
WIN32_CALLS = []
_USER32 = ctypes.windll.user32
for _name in ("SendMessageW", "SendMessageA", "PostMessageW", "PostMessageA", "ReleaseCapture",
              "SetForegroundWindow", "ShowWindow", "ShowWindowAsync", "BringWindowToTop",
              "SetActiveWindow", "AnimateWindow", "FlashWindow", "FlashWindowEx",
              "SetFocus", "SetCapture"):  # item 239: the two 222 named but not stubbed
    setattr(_USER32, _name, (lambda name: lambda *args: WIN32_CALLS.append(name) or 0)(_name))

SWP_SHOWWINDOW = 0x0040
GWL_STYLE = -16
WS_VISIBLE = 0x10000000
_REAL_SET_WINDOW_POS = _USER32.SetWindowPos
_REAL_SET_WINDOW_LONG = _USER32.SetWindowLongW


def _set_window_pos(hwnd, after, x, y, cx, cy, flags):
    flags = int(flags)
    if flags & SWP_SHOWWINDOW:
        WIN32_CALLS.append("SetWindowPos(SWP_SHOWWINDOW)")
        flags &= ~SWP_SHOWWINDOW
    return _REAL_SET_WINDOW_POS(hwnd, after, x, y, cx, cy, flags)


def _set_window_long(hwnd, index, value):
    value = int(value)
    if int(index) == GWL_STYLE and value & WS_VISIBLE:
        WIN32_CALLS.append("SetWindowLongW(WS_VISIBLE)")
        value &= ~WS_VISIBLE
    return _REAL_SET_WINDOW_LONG(hwnd, index, value)


_USER32.SetWindowPos = _set_window_pos
_USER32.SetWindowLongW = _set_window_long

import wx  # noqa: E402

# No top-level window is ever shown, restored, maximized, raised or run
# modally: every entry point that could surface it is a stub. Show and
# ShowFullScreen with a False flag only hide an already hidden window and
# are not recorded; Iconize(True) records into a list of its own (a check
# may call it on purpose to see the focus drop), and ShowModal — whose
# loop is stubbed, so it never shows — records into a list of its own too
# (item 223's check calls it on purpose); wx.Window.SetFocus records into
# SET_FOCUS; everything else — Restore, Maximize, Raise and the show
# variants — records into SHOWN (item 222, as test_review_p2t5.py does).
SHOWN = []
ICONIZED = []
MODAL = []
SET_FOCUS = []
_GUARDED = []
_GUARD_NAMES = ("Show", "ShowModal", "ShowWindowModal", "ShowWindowModalThenDo", "ShowFullScreen",
                "ShowWithoutActivating", "ShowWithEffect", "Restore", "Maximize", "Raise",
                "RequestUserAttention", "Iconize")


def _guard(cls, name):
    if not hasattr(cls, name):
        return
    _GUARDED.append((cls, name, cls.__dict__.get(name)))

    def fake(self, *args, **kwargs):
        flag = args[0] if args else next(iter(kwargs.values()), True)
        if name in ("Show", "ShowFullScreen") and not flag:
            return False  # hiding a hidden window: nothing changes, wx answers False
        if name == "Iconize" and flag:
            ICONIZED.append(type(self).__name__)  # recorded, never made
            return None
        if name == "ShowModal":
            MODAL.append(type(self).__name__)  # the loop is stubbed: never shown
            return wx.ID_CANCEL
        if name == "SetFocus":
            SET_FOCUS.append(type(self).__name__)  # recorded, never made
            return None
        SHOWN.append(f"{type(self).__name__}.{name}")
        return False

    setattr(cls, name, fake)


for _cls in (wx.TopLevelWindow, wx.Frame, wx.Dialog):
    for _method in _GUARD_NAMES:
        _guard(_cls, _method)
_guard(wx.Window, "SetFocus")

import wxhud  # noqa: E402
from wxhud import chrome as chrome_module  # noqa: E402
from wxhud import frame as frame_module  # noqa: E402
from wxhud import dialog as dialog_module  # noqa: E402
from wxhud import testing  # noqa: E402
from wxhud.events import MouseEvent  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, ensure_app, paint  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Button  # noqa: E402

ensure_app()

# the real native_drag never runs here: the recorder replaces it before any
# press, and the Win32 calls above are recorded anyway
EVENTS = []
chrome_module.native_drag = lambda hwnd, hit: EVENTS.append(("drag", int(hwnd), hit))

Chrome = chrome_module.Chrome
HudFrame = frame_module.HudFrame
fit_geometry = frame_module.fit_geometry
ConfirmDialog = dialog_module.ConfirmDialog
confirm = dialog_module.confirm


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


def surface_for(root, size):
    surface = Surface(root)
    surface.resize(*size)
    return surface


def surface_down(surface, x, y):
    surface.dispatch_mouse(MouseEvent("move", float(x), float(y)))
    surface.dispatch_mouse(MouseEvent("down", float(x), float(y)))


def surface_up(surface, x, y):
    surface.dispatch_mouse(MouseEvent("up", float(x), float(y)))


def click_surface(surface, x, y):
    surface_down(surface, x, y)
    surface_up(surface, x, y)


def run_pending():
    wx.GetApp().ProcessPendingEvents()


def rgb(image, x, y):
    return (image.GetRed(int(x), int(y)), image.GetGreen(int(x), int(y)),
            image.GetBlue(int(x), int(y)))


def near(a, b, tol):
    return all(abs(a[i] - b[i]) <= tol for i in range(3))


def blend(colour, alpha):
    return tuple(round(colour[i] * alpha + T.background[i] * (1 - alpha)) for i in range(3))


W, H = 200, 120
BORDER = blend(T.cyan, 0.55)


# 1. The chrome away from (0, 0), with no subtitle and no buttons ----------------------------
def chrome_away():
    widget = Chrome("TITLE", Widget(), "")  # no subtitle, default buttons
    surface = surface_for(Board((widget, 50, 30, W, H)), (50 + W + 10, 30 + H + 10))
    image = paint(surface).ConvertToImage()
    # the border sits on the rect's own edges, away from (0, 0)
    edges = [rgb(image, 50, 30 + H // 2), rgb(image, 50 + W - 1, 30 + H // 2),
             rgb(image, 50 + W // 2, 30), rgb(image, 50 + W // 2, 30 + H - 1)]
    check("a chrome at (50, 30) draws its border on its own edges",
          all(near(p, BORDER, 12) for p in edges), edges)
    check("... and nothing is drawn outside the rect",
          (rgb(image, 49, 30 + H // 2) == T.background
           and rgb(image, 50 + W, 30 + H // 2) == T.background
           and rgb(image, 50 + W // 2, 29) == T.background
           and rgb(image, 50 + W // 2, 30 + H) == T.background), "ink outside")
    log = []
    widget.on_move = lambda: log.append("move")
    surface_down(surface, 50 + W // 2, 30 + 10)  # the row, away from (0, 0)
    surface_up(surface, 50 + W // 2, 30 + 10)
    check("... and a press on its title row calls on_move at the offset",
          log == ["move"], log)


def chrome_empty_subtitle():
    widget = Chrome("TITLE", Widget(), "SUB")
    surface = surface_for(widget, (W, H))
    with testing_recording() as calls:
        paint(surface)
    check("the subtitle draws once when given",
          [c for c in calls if c["s"] == "SUB"] != [], None)
    widget.set_subtitle("")
    with testing_recording() as calls:
        paint(surface)
    check("set_subtitle(\"\") removes the subtitle",
          [c for c in calls if c["s"] == "SUB"] == [], [c["s"] for c in calls])
    widget.set_subtitle("BACK")
    with testing_recording() as calls:
        paint(surface)
    check("... and set_subtitle brings it back",
          [c for c in calls if c["s"] == "BACK"] != [], None)


def chrome_no_buttons():
    widget = Chrome("TITLE", Widget(), buttons=())
    surface = surface_for(widget, (W, H))
    buttons = [w for w in _descendants(widget) if isinstance(w, chrome_module.IconButton)]
    check("buttons=() holds no icon buttons", buttons == [], len(buttons))
    log = []
    widget.on_move = lambda: log.append("move")
    click_surface(surface, W // 2, 10)
    check("... and a press on the row still calls on_move", log == ["move"], log)


def _descendants(widget):
    yield widget
    for child in widget.children:
        yield from _descendants(child)


def chrome_disabled():
    widget = Chrome("TITLE", Widget(), buttons=())
    surface = surface_for(widget, (W, H))
    log = []
    widget.on_move = lambda: log.append("move")
    widget.on_resize = lambda: log.append("resize")
    widget.set_enabled(False)
    click_surface(surface, W // 2, 10)
    click_surface(surface, W - 5, H - 5)
    check("a disabled chrome takes no press: no callback fires", log == [], log)
    widget.set_enabled(True)
    click_surface(surface, W // 2, 10)
    check("... re-enabled, it takes presses again", log == ["move"], log)


def chrome_row_edges():
    widget = Chrome("TITLE", Widget(), buttons=())
    surface = surface_for(widget, (W, H))
    log = []
    widget.on_move = lambda: log.append("move")
    widget.on_resize = lambda: log.append("resize")
    surface_down(surface, W // 2, 0)  # the row's very top edge
    surface_up(surface, W // 2, 0)
    check("a press at the row's very top (y=0) calls on_move", log == ["move"], log)
    log.clear()
    surface_down(surface, W // 2, 31)  # just above the 1 px line
    surface_up(surface, W // 2, 31)
    check("... a press just above the line (y=31) calls on_move", log == ["move"], log)
    log.clear()
    surface_down(surface, W // 2, 34)  # in the body
    surface_up(surface, W // 2, 34)
    check("... a press in the body (y=34) calls nothing", log == [], log)
    log.clear()
    surface_down(surface, W - 1, H - 1)  # the grip's exact corner
    surface_up(surface, W - 1, H - 1)
    check("a press at the grip's exact corner (W-1, H-1) calls on_resize",
          log == ["resize"], log)
    log.clear()
    click_surface(surface, W // 2, 10)
    click_surface(surface, W // 2, 10)
    check("two presses in a row call on_move twice", log == ["move", "move"], log)


def chrome_status_states():
    widget = Chrome("TITLE", Widget(), buttons=())
    surface = surface_for(widget, (W, H))
    widget.set_status("error")
    dirty = surface.dirty
    check("set_status repaints (dirty set)", dirty is not None, dirty)
    paint(surface)
    widget.set_status("off")
    check("... and so does a change to another state", surface.dirty is not None, surface.dirty)
    paint(surface)
    widget.set_status("off")  # the same state again
    check("set_status with the same state does not repaint", surface.dirty is None,
          surface.dirty)
    widget.set_status("nope")  # an unknown state draws the DIM fallback
    image = paint(surface).ConvertToImage()
    check("an unknown status draws without raising", image is not None, None)


# 2. fit_geometry: no displays, boundary grab points, min_size beyond a display, floats ----
def fit_edges():
    one = [(0, 0, 1920, 1040)]
    size, minimum = (720, 560), (480, 360)
    got = fit_geometry(None, size, minimum, [])
    check("fit_geometry with no displays and no geometry does not crash and "
          "gives the clamped size at (0, 0)",
          isinstance(got, tuple) and got == (0, 0, 720, 560), got)
    got = fit_geometry((100, 50, 300, 200), size, minimum, [])
    check("... with a geometry it keeps the position, grows to min_size",
          got == (100, 50, 480, 360), got)
    # a grab point exactly on the display's right edge belongs to no display
    tiny = [(0, 0, 100, 100)]
    got = fit_geometry((60, 0, 80, 40), size, (40, 20), tiny)
    # grab (100, 16): dx <= 100 < dx+dw fails (100 < 100 is false) -> centred
    check("a grab point on the display's right edge (x + w / 2 == width) belongs "
          "to no display: centred on the first",
          got == (10, 30, 80, 40), got)
    # min_size larger than the display: the display wins
    got = fit_geometry(None, (90, 90), (200, 200), tiny)
    check("min_size beyond the display clamps to the display",
          got == (0, 0, 100, 100), got)
    got = fit_geometry((10, 10, 150, 150), (90, 90), (200, 200), tiny)
    check("... with a geometry too: grown then clamped", got == (0, 0, 100, 100), got)
    # float coordinates: the result is ints
    got = fit_geometry((10.4, 20.6, 300.2, 200.7), size, minimum, one)
    check("float geometry coordinates give a tuple of ints",
          all(type(v) is int for v in got) and got == (10, 21, 480, 360), got)


# 3. HudFrame: a drag with no on_geometry, no wx capture, two drags ---------------------------
def frame_drag_edges():
    frame = HudFrame("T", Widget(), on_geometry=None)  # no on_geometry
    try:
        window = frame.window
        surface = window.surface
        # a synthetic surface press: no wx capture behind it
        surface.dispatch_mouse(MouseEvent("move", 100.0, 10.0))
        surface.dispatch_mouse(MouseEvent("down", 100.0, 10.0))
        EVENTS.clear()  # the press scheduled a drag; nothing ran yet
        check("the press only schedules: nothing ran before the pending calls",
              EVENTS == [], EVENTS)
        run_pending()
        check("a drag with no on_geometry still drags and raises nothing",
              len(EVENTS) == 1 and EVENTS[0][0] == "drag" and EVENTS[0][2] == 2, EVENTS)
        check("... the wx capture was never held, nothing to release",
              not window.HasCapture(), None)
        check("... the surface holds no capture", surface.captured is None, surface.captured)
        # two drags in a row
        frame.chrome.on_move()
        frame.chrome.on_resize()
        run_pending()
        check("two drags in a row both run", len(EVENTS) == 3, EVENTS)
    finally:
        frame.Destroy()


def frame_focus_edges():
    frame = HudFrame("T", Widget())
    try:
        window = frame.window
        frame.Show(False)  # nothing focused: no crash, focus stays None
        check("Show(False) with nothing focused leaves the focus clear",
              window.surface.focused is None, window.surface.focused)
        frame.Iconize(True)
        check("Iconize(True) with nothing focused leaves the focus clear",
              window.surface.focused is None, window.surface.focused)
    finally:
        frame.Destroy()
    frame = HudFrame("T", Widget(), min_size=(300, 200), size=(720, 560))
    try:
        check("SetMinSize carries the given min_size",
              tuple(frame.GetMinSize()) == (300, 200), tuple(frame.GetMinSize()))
    finally:
        frame.Destroy()


# 4. The dialog: empty and long lines, a second answer, a parent, Escape -------------------
def dialog_lines():
    dlg = ConfirmDialog(None, "T", "a\n\nb")  # an empty line between
    try:
        window, root = _parts(dlg)
        from wxhud.widgets import Label
        labels = [w for w in _descendants(root) if isinstance(w, Label)]
        check("a message with an empty line still gives one Label per line",
              len(labels) == 3 and [w.text for w in labels] == ["a", "", "b"],
              [w.text for w in labels])
    finally:
        dlg.Destroy()

    long_line = "x" * 240
    dlg = ConfirmDialog(None, "T", long_line)
    try:
        window, root = _parts(dlg)
        window.scale = 1.0
        from wxhud.painter import measuring_painter
        from wxhud.widgets import Label
        labels = [w for w in _descendants(root) if isinstance(w, Label)]
        check("a very long line is cut in several, each Label with the room to draw its own whole",
              len(labels) > 1 and "".join(w.text for w in labels) == long_line
              and all(w.measure(measuring_painter(), 1e9)[0] <= w.rect[2] + 0.5 for w in labels),
              [(len(w.text), w.rect[2]) for w in labels])
        bmp = window.render_to_bitmap()
        image = bmp.ConvertToImage()
        sw, sh = window.surface.size
        check("... inside the dialog's own size", sw >= 240 + 16, (sw, sh))
    finally:
        dlg.Destroy()


def dialog_second_answer():
    dlg = ConfirmDialog(None, "T", "msg")
    try:
        window, root = _parts(dlg)
        ends = []
        dlg.IsModal = lambda: True
        dlg.EndModal = lambda code: ends.append(code)
        buttons = {w.text: w for w in _descendants(root) if isinstance(w, Button)}
        click(window.surface, *_centre(buttons["OK"]))
        click(window.surface, *_centre(buttons["Cancel"]))  # a second answer
        check("a second answer does not call EndModal twice", len(ends) == 1, ends)
        check("... and the result stays the first one", dlg.result is True, dlg.result)
    finally:
        dlg.Destroy()


def dialog_confirm_with_parent():
    parent = wx.Frame(None, title="parent")  # never shown
    try:
        seen = []
        saved_show = ConfirmDialog.ShowModal

        def fake_show_modal(self):
            window, root = _parts(self)
            buttons = {w.text: w for w in _descendants(root) if isinstance(w, Button)}
            self.IsModal = lambda: True
            self.EndModal = lambda code: None
            click(window.surface, *_centre(buttons["YES"]))
            return wx.ID_OK

        ConfirmDialog.ShowModal = fake_show_modal
        try:
            got = confirm(parent, "T", "msg", "YES", "NO")
        finally:
            ConfirmDialog.ShowModal = saved_show
        check("confirm() with a real parent answers True on OK", got is True, got)
        check("... the parent survived", parent is not None, None)
    finally:
        parent.Destroy()


def dialog_escape_unfocused():
    dlg = ConfirmDialog(None, "T", "msg")
    try:
        window, root = _parts(dlg)
        window.surface.focus(None)  # nothing focused
        testing.press(window.surface, "escape")
        check("Escape with nothing focused answers False: the dialog answers "
              "wherever the focus is (item 183 inverts the old expectation)",
              dlg.result is False, dlg.result)
    finally:
        dlg.Destroy()


def dialog_close_under_danger():
    dlg = ConfirmDialog(None, "T", "msg", "DELETE", "KEEP", True)
    try:
        window, root = _parts(dlg)
        ends = []
        dlg.IsModal = lambda: True
        dlg.EndModal = lambda code: ends.append(code)
        icon = next(w for w in _descendants(root)
                    if isinstance(w, chrome_module.IconButton) and w.icon == "close")
        click(window.surface, *_centre(icon))
        check("the close icon answers False even under danger", dlg.result is False, dlg.result)
        check("... and ends the modal loop once", len(ends) == 1, ends)
    finally:
        dlg.Destroy()


def _parts(top):
    from wxhud.window import SurfaceWindow
    hosts = [child for child in _wx_descendants(top) if isinstance(child, SurfaceWindow)]
    if len(hosts) != 1:
        return None, None
    return hosts[0], hosts[0].surface.root


def _wx_descendants(window):
    for child in window.GetChildren():
        yield child
        yield from _wx_descendants(child)


def _centre(widget):
    x, y, w, h = widget.rect
    return x + w / 2, y + h / 2


@contextlib.contextmanager
def testing_recording():
    """Record every Painter.text call's string."""
    from wxhud import painter as painter_module
    calls = []
    original = painter_module.Painter.text

    def text(self, x, y, s, size, color, weight=400, align="l", **kwargs):
        calls.append({"s": s})
        return original(self, x, y, s, size, color, weight, align, **kwargs)

    painter_module.Painter.text = text
    try:
        yield calls
    finally:
        painter_module.Painter.text = original



# -- items 217-220: the dialog's display, its height cap, an offscreen parent and a
# child-window parent (items 217-220, the reviewer has no test for them) -----------------

# the displays these checks model (the reviewer's layout): a wide primary and
# a secondary to its right
FAKE_AREAS = [(0, 0, 2560, 1392), (2560, 200, 1280, 984)]
_REAL_DISPLAY = wx.Display


class FakeDisplay:
    """wx.Display replaced: the code reads it at call time."""

    AREAS = []

    def __init__(self, i=0):
        self.i = i

    @staticmethod
    def GetCount():
        return len(FakeDisplay.AREAS)

    def GetClientArea(self):
        return wx.Rect(*FakeDisplay.AREAS[self.i])

    def GetGeometry(self):
        return wx.Rect(*FakeDisplay.AREAS[self.i])

    def IsPrimary(self):
        return self.i == 0


@contextlib.contextmanager
def fake_displays(areas, scale=1.0):
    """Model the displays and the scale: both are read at call time. The
    scale override goes away completely on the way out — re-assigning the
    inherited wx descriptor onto the subclass would break its binding."""
    from wxhud.window import SurfaceWindow
    had_own = "GetDPIScaleFactor" in SurfaceWindow.__dict__
    real_scale = SurfaceWindow.__dict__.get("GetDPIScaleFactor")
    FakeDisplay.AREAS = list(areas)
    wx.Display = FakeDisplay
    SurfaceWindow.GetDPIScaleFactor = lambda self: scale
    try:
        yield
    finally:
        wx.Display = _REAL_DISPLAY
        if had_own:
            SurfaceWindow.GetDPIScaleFactor = real_scale
        else:
            del SurfaceWindow.GetDPIScaleFactor


def hidden_frame_at(x, y, w, h):
    """A HudFrame at that rect, never shown, laid out."""
    frame = HudFrame("T", Widget(), size=(w, h))
    frame.SetPosition((x, y))
    frame.SetSize((w, h))
    frame.Layout()
    return frame


def inside_display(rect, area):
    ax, ay, aw, ah = area
    x, y, w, h = rect
    return x >= ax and y >= ay and x + w <= ax + aw and y + h <= ay + ah


def dialog_width_on_its_display():
    with fake_displays(FAKE_AREAS):
        frame = hidden_frame_at(2760, 300, 800, 600)  # on display 1
        try:
            dlg = ConfirmDialog(frame, "T", "W" * 400)
            try:
                dx, dy = dlg.GetPosition()
                dw, dh = dlg.GetSize()
                check("217: a wide message over a parent on the secondary display: the "
                      "dialog lies inside display 1",
                      inside_display((dx, dy, dw, dh), FAKE_AREAS[1]),
                      (dlg.GetPosition(), dlg.GetSize()))
                body = dlg._chrome.children[0]
                for btn in (body._cancel, body._ok):
                    bx, by, bw, bh = btn.rect
                    check("217: ... and so does the button",
                          inside_display((dx + bx, dy + by, bw, bh), FAKE_AREAS[1]),
                          (btn.rect, FAKE_AREAS[1]))
            finally:
                dlg.Destroy()
        finally:
            frame.Destroy()


def dialog_height_capped():
    with fake_displays([(0, 0, 1920, 1080)]):
        message = "\n".join(f"line {i}" for i in range(80))
        dlg = ConfirmDialog(None, "T", message)
        try:
            _w, h = dlg.GetSize()
            check("218: 80 message lines: the dialog is at most the display's height",
                  h <= 1080, h)
            dx, dy = dlg.GetPosition()
            check("... and lies inside it", dy >= 0 and dy + h <= 1080, (dy, h))
            body = dlg._chrome.children[0]
            last = body._lines[-1]
            check("... the last shown line ends in an ellipsis",
                  last.text.endswith("\u2026"), last.text[-4:])
            for btn in (body._cancel, body._ok):
                _bx, by, _bw, bh = btn.rect
                check("... and a button is inside the dialog", by + bh <= h, (btn.rect, h))
        finally:
            dlg.Destroy()


def dialog_offscreen_parent():
    with fake_displays(FAKE_AREAS):
        frame = hidden_frame_at(4180, 300, 800, 600)  # hangs off display 1's far edge
        try:
            dlg = ConfirmDialog(frame, "T", "msg")
            try:
                dx, dy = dlg.GetPosition()
                dw, dh = dlg.GetSize()
                check("219: a parent hanging off the far edge: the dialog lies inside "
                      "display 1, not display 0",
                      inside_display((dx, dy, dw, dh), FAKE_AREAS[1]),
                      (dlg.GetPosition(), dlg.GetSize()))
            finally:
                dlg.Destroy()
        finally:
            frame.Destroy()


def dialog_child_parent():
    with fake_displays([(0, 0, 2560, 1392)]):
        frame = hidden_frame_at(900, 300, 800, 600)
        try:
            dlg = ConfirmDialog(frame.window, "T", "msg")  # a child window as parent
            try:
                dx, dy = dlg.GetPosition()
                dw, dh = dlg.GetSize()
                cx, cy = dx + dw / 2, dy + dh / 2
                check("220: a child-window parent is placed by its screen rect: the "
                      "centre within 1 px of (1300, 600)",
                      abs(cx - 1300) <= 1 and abs(cy - 600) <= 1, (cx, cy))
            finally:
                dlg.Destroy()
        finally:
            frame.Destroy()


def dialog_latch_reset():
    dlg = ConfirmDialog(None, "T", "msg")
    try:
        dlg._answer(True)  # answered outside a loop
        check("223 (precondition): the answer latches", dlg.result is True, dlg.result)
        dlg.ShowModal()  # wx's own entry: resets the answer (the loop is stubbed)
        dlg._answer(False)  # must answer again
        check("223: a direct ShowModal() resets the answer latch",
              dlg.result is False, dlg.result)
    finally:
        dlg.Destroy()


def chrome_title_gap():
    from wxhud import painter as painter_module
    from wxhud.painter import measuring_painter
    mp = measuring_painter(T)
    long_title = "A very long title that must be fitted to its room"

    def title_draw(chrome, width):
        surface = Surface(Board((chrome, 0, 0, width, 32)))
        surface.resize(width + 60, 80)
        calls = []
        original = painter_module.Painter.text

        def text(self, x, y, s, size, color, weight=400, align="l", face=None):
            calls.append((x, y, s, size, weight))
            return original(self, x, y, s, size, color, weight=weight, align=align, face=face)

        painter_module.Painter.text = text
        try:
            paint(surface)
        finally:
            painter_module.Painter.text = original
        return next(c for c in calls if c[3] == chrome_module.TITLE_SIZE and c[4] == 700)

    for buttons in (("close",), ("minimize", "close"), ()):
        chrome = Chrome(long_title, Widget(), buttons=buttons, resizable=False)
        x, _y, s, size, weight = title_draw(chrome, 200)
        title_w = mp.text_width(s, size, weight)
        if buttons:
            # 8 px before the first button — the mockup's gap
            limit = chrome._buttons[0].rect[0] - chrome_module.GAP
        else:
            # clear of the 12 px top-right cut
            limit = 200 - 6 - chrome_module.CUT
        check(f"224: the title ends at or left of the limit with buttons {buttons}",
              x + title_w <= limit + 0.5, (x + title_w, limit))


def dialog_title_gap():
    # 240: the dialog's title keeps the chrome's 8 px gap before the close icon
    with fake_displays([(0, 0, 2560, 1392)]):
        from wxhud import painter as painter_module
        from wxhud.painter import measuring_painter
        mp = measuring_painter(T)
        title = "A very long dialog title that must be fitted to its room"
        dlg = ConfirmDialog(None, title, "msg")
        try:
            calls = []
            original = painter_module.Painter.text

            def text(self, x, y, s, size, color, weight=400, align="l", face=None):
                calls.append((x, y, s, size, weight))
                return original(self, x, y, s, size, color,
                                weight=weight, align=align, face=face)

            painter_module.Painter.text = text
            try:
                paint(dlg.window.surface)
            finally:
                painter_module.Painter.text = original
            drawn = next((c for c in calls
                          if c[3] == chrome_module.TITLE_SIZE and c[4] == 700), None)
            check("240 (precondition) the dialog's title was drawn", drawn is not None, calls)
            if drawn is not None:
                x, _y, s, size, weight = drawn
                end = x + mp.text_width(s, size, weight)
                button_x = dlg._chrome._buttons[0].rect[0]
                check("240: the dialog's title ends the chrome's 8 px gap before "
                      "the close icon", end <= button_x - chrome_module.GAP + 0.5,
                      (end, button_x))
        finally:
            dlg.Destroy()


def dialog_height_on_its_display():
    # 238: the height cap pins to the display the dialog is placed on, not
    # display 0: 80 lines over a parent on the secondary display
    with fake_displays(FAKE_AREAS):
        frame = hidden_frame_at(2760, 300, 800, 600)
        try:
            dlg = ConfirmDialog(frame, "T", "\n".join(f"line {i}" for i in range(80)))
            try:
                ax, ay, aw, ah = FAKE_AREAS[1]
                dx, dy = dlg.GetPosition()
                dw, dh = dlg.GetSize()
                check("238: 80 lines over a parent on the secondary display: the "
                      "dialog is at most that display's height", dh <= ah, dh)
                check("... and lies inside display 1",
                      inside_display((dx, dy, dw, dh), FAKE_AREAS[1]),
                      (dlg.GetPosition(), dlg.GetSize()))
                body = dlg._chrome.children[0]
                for btn in (body._cancel, body._ok):
                    bx, by, bw, bh = btn.rect
                    check("238: ... and so does the button",
                          inside_display((dx + bx, dy + by, bw, bh), FAKE_AREAS[1]),
                          (btn.rect, FAKE_AREAS[1]))
            finally:
                dlg.Destroy()
        finally:
            frame.Destroy()


def dialog_at_scale_15():
    # 238: 217 and 218 repeated at 1.5 — the caps are physical pixels there
    with fake_displays(FAKE_AREAS, scale=1.5):
        frame = hidden_frame_at(2760, 300, 800, 600)
        try:
            dlg = ConfirmDialog(frame, "T", "W" * 400)
            try:
                ax, ay, aw, ah = FAKE_AREAS[1]
                dx, dy = dlg.GetPosition()
                dw, dh = dlg.GetSize()
                check("217 at 1.5: a wide message over a parent on the secondary "
                      "display: the dialog lies inside display 1",
                      inside_display((dx, dy, dw, dh), FAKE_AREAS[1]),
                      (dlg.GetPosition(), dlg.GetSize()))
                body = dlg._chrome.children[0]
                for btn in (body._cancel, body._ok):
                    bx, by, bw, bh = btn.rect
                    check("217 at 1.5: ... and so does the button",
                          inside_display((dx + bx * 1.5, dy + by * 1.5, bw * 1.5, bh * 1.5),
                                         FAKE_AREAS[1]),
                          (btn.rect, FAKE_AREAS[1]))
            finally:
                dlg.Destroy()
        finally:
            frame.Destroy()

    with fake_displays([(0, 0, 1920, 1080)], scale=1.5):
        dlg = ConfirmDialog(None, "T", "\n".join(f"line {i}" for i in range(80)))
        try:
            _w, h = dlg.GetSize()
            check("218 at 1.5: 80 lines: the dialog is at most the display's height",
                  h <= 1080, h)
        finally:
            dlg.Destroy()


def dialog_iconic_parent():
    # 241: a child-window parent of a minimized frame sits at (-32000, -32000):
    # the dialog goes by the frame's rect, not that corner
    with fake_displays([(0, 0, 2560, 1392)]):
        frame = hidden_frame_at(900, 300, 800, 600)
        try:
            frame.window.GetScreenRect = lambda: wx.Rect(-32000, -32000, 800, 600)
            frame.IsIconized = lambda: True
            try:
                dlg = ConfirmDialog(frame.window, "T", "msg")
                try:
                    dx, dy = dlg.GetPosition()
                    dw, dh = dlg.GetSize()
                    cx, cy = dx + dw / 2, dy + dh / 2
                    check("241: a child-window parent of a minimized frame is placed "
                          "by the frame's rect: the centre within 1 px of (1300, 600)",
                          abs(cx - 1300) <= 1 and abs(cy - 600) <= 1, (cx, cy))
                finally:
                    dlg.Destroy()
            finally:
                del frame.window.GetScreenRect
                del frame.IsIconized
        finally:
            frame.Destroy()


section("the chrome away from (0, 0)", chrome_away)
section("the chrome's empty subtitle", chrome_empty_subtitle)
section("the chrome with no buttons", chrome_no_buttons)
section("the disabled chrome", chrome_disabled)
section("the chrome's row edges", chrome_row_edges)
section("the status states", chrome_status_states)
section("fit_geometry edges", fit_edges)
section("HudFrame drag edges", frame_drag_edges)
section("HudFrame focus edges", frame_focus_edges)
section("the dialog's lines", dialog_lines)
section("the dialog's second answer", dialog_second_answer)
section("confirm with a parent", dialog_confirm_with_parent)
section("Escape unfocused", dialog_escape_unfocused)
section("the close icon under danger", dialog_close_under_danger)
section("the dialog's width on its display", dialog_width_on_its_display)
section("the dialog's height cap", dialog_height_capped)
section("the dialog over an offscreen parent", dialog_offscreen_parent)
section("the dialog over a child-window parent", dialog_child_parent)
section("the answer latch reset", dialog_latch_reset)
section("the title's gap", chrome_title_gap)
section("the dialog's title gap", dialog_title_gap)
section("the dialog's height on its display", dialog_height_on_its_display)
section("the dialog at 1.5", dialog_at_scale_15)
section("the dialog over a minimized frame's child", dialog_iconic_parent)

check("nothing showed a window", SHOWN == [], SHOWN)
check("nothing called the Win32 drag calls", WIN32_CALLS == [], WIN32_CALLS)
check("no modal loop ran but item 223's deliberate call (item 237)",
      MODAL == ["ConfirmDialog"], MODAL)
check("nothing stole focus through wx.Window.SetFocus (item 239)",
      SET_FOCUS == [], SET_FOCUS)

for _cls, _name, _own in _GUARDED:
    if _own is None:
        delattr(_cls, _name)
    else:
        setattr(_cls, _name, _own)

print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
