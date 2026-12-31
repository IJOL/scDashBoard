r"""Acceptance tests for wxhud plan 2, task 5: the window chrome, HudFrame and
the confirm dialog (review item 132).

Written by the reviewer before the code: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong). The plan's task 5 Interfaces block is
binding: docs/superpowers/plans/2026-12-20-wxhud-input-window.md.

Rules these checks pin:
- chrome.HTCAPTION == 2 and chrome.HTBOTTOMRIGHT == 17; chrome.native_drag(
  hwnd, hit) and chrome.set_square_corners(hwnd) are functions defined in
  the chrome module; set_square_corners returns the HRESULT, 0 here.
- frame.py and dialog.py reach both through the module at call time
  (`chrome.native_drag(...)`, or a helper in chrome.py that reads the module
  global), never through a name imported from it: the test replaces them.
  The real native_drag never runs here: it is swapped out the moment
  chrome.py has run, and ctypes.windll.user32's SendMessageW / PostMessageW
  / ReleaseCapture are stubbed as well.
- fit_geometry(geometry, size, min_size, displays) is pure and returns a
  tuple of four ints. None: `size` centred on the first display. Otherwise
  the grab point (x + w / 2, y + 16) picks the display that holds it; the
  width and height are clamped to at least min_size and at most that display
  (the first when none holds it); when no display holds the point, the rect
  at its clamped remembered size is centred on the first display; otherwise
  it is shifted fully inside the display that holds it.
- Chrome(title, body, subtitle="", buttons=("minimize", "close"),
  resizable=True): a 1 px border CYAN 55 % on every edge, square at the
  top-left and bottom-right; the 12 px cut corners top-right and bottom-left
  read as background, even when the body paints its whole rect, and the
  border stays on top of the body. A 32 px title row: a status dot
  (set_status) left of the title, the title 12 px bold CYAN, the subtitle
  after it 12 px regular DIM (set_subtitle repaints it), a plain "minimize"
  IconButton then a close-kind "close" IconButton at the right; one 1 px
  line CYAN 22 % under the row; the body below that line and inside the
  border; a DIM grip in the bottom-right 12 x 12 corner when resizable, none
  otherwise. on_move, on_resize, on_minimize and on_close are attributes,
  None by default (a press with none set raises nothing). A press anywhere
  on the title row outside its buttons — the dot, the title, the subtitle,
  the empty middle — calls on_move once, at the press; a press on the grip
  calls on_resize, also over a body that covers that corner; the icon
  buttons call on_minimize / on_close on a click and never on_move.
- HudFrame(title, root, subtitle="", size=(720, 560), min_size=(480, 360),
  geometry=None, on_geometry=None, on_close=None, theme=DEFAULT_THEME,
  renderer="auto"): a wx.Frame with the wx style wx.BORDER_NONE |
  wx.MINIMIZE_BOX | wx.CLIP_CHILDREN that never shows itself; `chrome` (the
  Chrome around root) and `window` (its one SurfaceWindow, filling the
  frame, with the theme and renderer given); placed with fit_geometry over
  the displays' client areas; chrome.set_square_corners(hwnd) once at
  creation; SetMinSize(min_size).
- The native caption (found while writing this test, not in the plan's
  text): wxWidgets 3.4 gives a frame with wx.MINIMIZE_BOX a native
  WS_CAPTION, so the plan's style alone wraps the drawn chrome in a Windows
  title bar and frame (a 720 x 560 frame has a 704 x 521 client area).
  HudFrame takes WS_CAPTION out of the native style after creation
  (GetWindowLongW, SetWindowLongW without it, SetWindowPos with
  SWP_FRAMECHANGED) and keeps WS_MINIMIZEBOX so the taskbar can minimize the
  window: the client area is the whole window.
- A press on the title row (on the grip) only schedules, with wx.CallAfter;
  the scheduled call releases the wx capture, ends the surface's press with
  an "up" outside the pressed widget (no click), calls
  chrome.native_drag(hwnd, HTCAPTION (HTBOTTOMRIGHT)), then
  on_geometry(tuple(GetRect())). Minimize iconizes the frame. Close calls
  on_close() when given, and then never Close(); without it, Close() (one
  EVT_CLOSE). Neither calls native_drag; nor does a press in the body.
- ConfirmDialog(parent, title, message, ok="OK", cancel="Cancel",
  danger=False): a wx.Dialog with wx.BORDER_NONE (no caption, native or wx)
  holding one SurfaceWindow whose root is a Chrome with the close button
  alone and no grip. The message is one Label per line, top to bottom, each
  drawn whole (the dialog sizes itself to show them); below them Button(
  cancel) (normal) and Button(ok) (danger when `danger`, else primary),
  right-aligned, Cancel left of OK, inside the window. The first focus is
  set when the dialog is built: Cancel when danger, else OK. `result` is
  None until OK (True), Cancel, Escape or the close icon (False); each calls
  EndModal once when IsModal(), else only sets result. show_modal() returns
  a bool (False when nothing answered). confirm(parent, title, message,
  ok="OK", cancel="Cancel", danger=False) builds one dialog with those
  values, shows it modally, destroys it and returns its answer. A press on
  the dialog's title row records HTCAPTION as HudFrame's does.
- Nothing here shows a window: wx.Frame.Show, wx.Dialog.Show and
  wx.Dialog.ShowModal are replaced by recorders for the whole run; pending
  wx.CallAfter calls run with wx.GetApp().ProcessPendingEvents(), which
  needs no main loop.

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_frame_dialog.py
"""

import contextlib
import ctypes
import dataclasses
import importlib
import importlib.abc
import importlib.machinery
import inspect
import math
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


# -- safety nets, before wxhud is imported ---------------------------------------------------------
# Win32 calls a drag would make through ctypes.windll are recorded, never made.
WIN32_CALLS = []
_USER32 = ctypes.windll.user32
for _name in ("SendMessageW", "SendMessageA", "PostMessageW", "PostMessageA", "ReleaseCapture"):
    setattr(_USER32, _name, (lambda name: lambda *args: WIN32_CALLS.append(name) or 0)(_name))

# The test's own reader of native window styles (a separate DLL object).
_READER = ctypes.WinDLL("user32")
_READER.GetWindowLongW.restype = ctypes.c_long
_READER.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
WS_CAPTION = 0x00C00000
WS_MINIMIZEBOX = 0x00020000


def native_style(window):
    return _READER.GetWindowLongW(ctypes.c_void_p(window.GetHandle()), -16) & 0xFFFFFFFF


# wxhud.chrome.native_drag is replaced the moment chrome.py has run, before
# any other module can import it: the real one never runs in this test.
REAL = {}
EARLY_DRAGS = []


def early_drag(hwnd, hit):
    EARLY_DRAGS.append((hwnd, hit))


class _ChromeLoader(importlib.abc.Loader):
    def __init__(self, inner):
        self.inner = inner

    def create_module(self, spec):
        return self.inner.create_module(spec)

    def exec_module(self, module):
        self.inner.exec_module(module)
        REAL["native_drag"] = module.__dict__.get("native_drag")
        REAL["set_square_corners"] = module.__dict__.get("set_square_corners")
        module.native_drag = early_drag


class _ChromeFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name != "wxhud.chrome":
            return None
        spec = importlib.machinery.PathFinder.find_spec(name, path)
        if spec is not None and spec.loader is not None:
            spec.loader = _ChromeLoader(spec.loader)
        return spec


sys.meta_path.insert(0, _ChromeFinder())

import wx  # noqa: E402

# No window is ever shown: Show and ShowModal are recorders for the whole run.
SHOWN = []
_GUARDED = []


def _guard(cls, name):
    own = cls.__dict__.get(name)
    resolved = getattr(cls, name)
    _GUARDED.append((cls, name, own))

    def fake(self, *args, **kwargs):
        show = args[0] if args else kwargs.get("show", True)
        if name == "Show" and not show:
            return resolved(self, False)  # hiding a hidden window is harmless
        SHOWN.append(f"{type(self).__name__}.{name}")
        return wx.ID_CANCEL if name == "ShowModal" else False

    setattr(cls, name, fake)


for _cls, _method in ((wx.Frame, "Show"), (wx.Dialog, "Show"), (wx.Dialog, "ShowModal")):
    _guard(_cls, _method)

import wxhud  # noqa: E402
from wxhud import painter as painter_module  # noqa: E402
from wxhud import widgets as widgets_module  # noqa: E402
from wxhud.events import MouseEvent  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, count, ensure_app, paint, pixel, press  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget, contains  # noqa: E402
from wxhud.widgets import Button, Label  # noqa: E402
from wxhud.window import SurfaceWindow  # noqa: E402

ensure_app()
MP = measuring_painter()
IconButton = getattr(widgets_module, "IconButton", None)
EMPTY = inspect.Parameter.empty


def load(name):
    try:
        return importlib.import_module("wxhud." + name)
    except Exception as error:  # noqa: BLE001 - reported as a failure
        check(f"wxhud.{name} imports", False, f"{type(error).__name__}: {error}")
        return None


chrome = load("chrome")
frame_module = load("frame")
dialog_module = load("dialog")
Chrome = getattr(chrome, "Chrome", None)
HudFrame = getattr(frame_module, "HudFrame", None)
fit_geometry = getattr(frame_module, "fit_geometry", None)
ConfirmDialog = getattr(dialog_module, "ConfirmDialog", None)
confirm = getattr(dialog_module, "confirm", None)

# The stand-ins every later call must reach, through the module, at call time.
EVENTS = []  # ("drag", hwnd, hit) and ("geometry", rect), in order
SQUARED = []


def drag_recorder(hwnd, hit):
    EVENTS.append(("drag", int(hwnd), hit))


def square_recorder(hwnd):
    SQUARED.append(int(hwnd))
    real = REAL.get("set_square_corners")
    return real(hwnd) if real is not None else 0


if chrome is not None:
    chrome.native_drag = drag_recorder
    chrome.set_square_corners = square_recorder

FRAMES = []
DIALOGS = []
TITLE, SUBTITLE = "SCDASHBOARD", "v0.1.2 \u00b7 LIVE"
W, H = 400, 240
BACKGROUND = T.background


# -- helpers ---------------------------------------------------------------------------------------------
def section(title, body):
    """Run one group of checks; an exception becomes a FAIL line, not a traceback."""
    try:
        body()
    except Exception as error:  # noqa: BLE001 - reported as a failure
        where = traceback.extract_tb(error.__traceback__)[-1]
        check(f"{title}: runs to the end without raising", False,
              f"{type(error).__name__}: {error} at {Path(where.filename).name}:{where.lineno}")


def parameters(obj):
    """(name, default) of a callable's parameters; a class's __init__ without self."""
    if inspect.isclass(obj):
        return [(p.name, p.default) for p in list(inspect.signature(obj.__init__).parameters.values())[1:]]
    return [(p.name, p.default) for p in inspect.signature(obj).parameters.values()]


def descendants(widget):
    yield widget
    for child in widget.children:
        yield from descendants(child)


def wx_descendants(window):
    for child in window.GetChildren():
        yield child
        yield from wx_descendants(child)


def parts(top):
    """The one SurfaceWindow of a wx top-level window and its surface's root."""
    hosts = [child for child in wx_descendants(top) if isinstance(child, SurfaceWindow)]
    if len(hosts) != 1:
        return None, None
    return hosts[0], hosts[0].surface.root


def icon_buttons(root):
    if IconButton is None or root is None:
        return {}
    return {widget.icon: widget for widget in descendants(root) if isinstance(widget, IconButton)}


def centre(widget):
    x, y, w, h = widget.rect
    return x + w / 2, y + h / 2


def blend(colour, alpha):
    return tuple(round(colour[i] * alpha + BACKGROUND[i] * (1 - alpha)) for i in range(3))


def near(a, b, tol):
    return all(abs(a[i] - b[i]) <= tol for i in range(3))


BORDER = blend(T.cyan, 0.55)
LINE = blend(T.cyan, 0.22)


def strong(p):
    """Whether a pixel carries at least half of the border's strength (green and blue)."""
    return all(p[i] - BACKGROUND[i] >= (BORDER[i] - BACKGROUND[i]) / 2 for i in (1, 2))


def strong_ink(bmp, cx, cy):
    """Whether a pixel within 1 px of (cx, cy) carries at least half of the border's strength."""
    return any(strong(pixel(bmp, x, y)) for y in range(cy - 1, cy + 2) for x in range(cx - 1, cx + 2))


def ink_pixels(bmp, rect, min_diff=12):
    x, y, w, h = rect
    image = bmp.ConvertToImage()
    found = []
    for py in range(y, y + h):
        for px in range(x, x + w):
            rgb = (image.GetRed(px, py), image.GetGreen(px, py), image.GetBlue(px, py))
            if sum(abs(rgb[i] - BACKGROUND[i]) for i in range(3)) >= min_diff:
                found.append((px, py, rgb))
    return found


def tint(found):
    """Which of DIM, CYAN, RED the summed ink leans to, by direction (cosine)."""
    sums = [sum(rgb[i] - BACKGROUND[i] for _, _, rgb in found) for i in range(3)]
    norm = math.sqrt(sum(v * v for v in sums)) or 1.0
    best, best_score = None, -2.0
    for name, colour in (("dim", T.dim), ("cyan", T.cyan), ("red", T.red)):
        direction = [colour[i] - BACKGROUND[i] for i in range(3)]
        score = sum(sums[i] * direction[i] for i in range(3)) / (norm * math.sqrt(sum(v * v for v in direction)))
        if score > best_score:
            best, best_score = name, score
    return best


@contextlib.contextmanager
def recording_text():
    """Record every Painter.text call: string, anchor, size, colour, weight, align, face."""
    calls = []
    original = painter_module.Painter.text

    def text(self, x, y, s, size, color, weight=400, align="l", **kwargs):
        calls.append({"s": s, "x": x, "y": y, "size": size, "color": tuple(color)[:3], "weight": weight,
                      "align": align, "face": kwargs.get("face")})
        return original(self, x, y, s, size, color, weight, align, **kwargs)

    painter_module.Painter.text = text
    try:
        yield calls
    finally:
        painter_module.Painter.text = original


def text_box(call):
    """(left, right) of a recorded text call, measured in its own face."""
    kwargs = {"face": call["face"]} if call["face"] else {}
    width = MP.text_width(call["s"], call["size"], call["weight"], **kwargs)
    left = call["x"] - (width if call["align"] == "r" else width / 2 if call["align"] == "c" else 0)
    return left, left + width


def row_points(root, surface, title, subtitle):
    """Press points on a chrome's title row, found from what it draws."""
    width = surface.size[0]
    with recording_text() as calls:
        bmp = paint(surface)
    title_call = next((c for c in calls if c["s"] == title), None)
    sub_call = next((c for c in calls if subtitle and c["s"] == subtitle), None)
    points = {}
    end = width / 2 - 40
    if title_call is not None:
        left, end = text_box(title_call)
        points["title"] = (left + 3, title_call["y"] - 4)
        dot = ink_pixels(bmp, (2, 2, max(1, int(left) - 4), 28))
        if dot:
            xs, ys = [p[0] for p in dot], [p[1] for p in dot]
            points["status dot"] = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
    if sub_call is not None:
        left, end = text_box(sub_call)
        points["subtitle"] = (left + 3, sub_call["y"] - 4)
    first_button = min((b.rect[0] for b in icon_buttons(root).values()), default=width - 40)
    points["empty middle"] = ((end + first_button) / 2, 16)
    return points


def run_pending():
    """Run the pending wx.CallAfter calls; True when one of them raised."""
    before = getattr(sys, "last_value", None)
    wx.GetApp().ProcessPendingEvents()
    return getattr(sys, "last_value", None) is not before


def send_mouse(window, kind, x, y):
    event = wx.MouseEvent(kind)
    event.SetPosition(wx.Point(int(x), int(y)))
    event.SetEventObject(window)
    window.GetEventHandler().ProcessEvent(event)


def press_at(window, x, y):
    send_mouse(window, wx.wxEVT_MOTION, x, y)
    send_mouse(window, wx.wxEVT_LEFT_DOWN, x, y)


def wx_click(window, x, y):
    press_at(window, x, y)
    send_mouse(window, wx.wxEVT_LEFT_UP, x, y)


def surface_down(surface, x, y):
    surface.dispatch_mouse(MouseEvent("move", float(x), float(y)))
    surface.dispatch_mouse(MouseEvent("down", float(x), float(y)))


def surface_up(surface, x, y):
    surface.dispatch_mouse(MouseEvent("up", float(x), float(y)))


class Fill(Widget):
    """Paints its whole rect in a colour the theme never uses."""

    COLOUR = (200, 40, 120)

    def paint(self, painter):
        x, y, w, h = self.rect
        painter.rect(x, y, w, h, fill=self.COLOUR)


def chrome_on_surface(body=None, size=(W, H), **kwargs):
    widget = Chrome(TITLE, body if body is not None else Widget(), SUBTITLE, **kwargs)
    surface = Surface(widget)
    surface.resize(*size)
    return widget, surface


# 1. Interfaces ------------------------------------------------------------------------------------------
def interfaces():
    constants = (getattr(chrome, "HTCAPTION", None), getattr(chrome, "HTBOTTOMRIGHT", None))
    check("chrome.HTCAPTION == 2 and chrome.HTBOTTOMRIGHT == 17", constants == (2, 17), constants)
    for name, expected in (("native_drag", ["hwnd", "hit"]), ("set_square_corners", ["hwnd"])):
        function = REAL.get(name)
        names = list(inspect.signature(function).parameters) if callable(function) else None
        check(f"chrome.{name}({', '.join(expected)}) is a function defined in the chrome module",
              inspect.isfunction(function) and function.__module__ == "wxhud.chrome" and names == expected,
              (function, names))
    expectations = (
        ("Chrome", Chrome, [("title", EMPTY), ("body", EMPTY), ("subtitle", ""),
                            ("buttons", ("minimize", "close")), ("resizable", True)]),
        ("fit_geometry", fit_geometry, [("geometry", EMPTY), ("size", EMPTY), ("min_size", EMPTY),
                                        ("displays", EMPTY)]),
        ("HudFrame", HudFrame, [("title", EMPTY), ("root", EMPTY), ("subtitle", ""), ("size", (720, 560)),
                                ("min_size", (480, 360)), ("geometry", None), ("on_geometry", None),
                                ("on_close", None), ("theme", T), ("renderer", "auto")]),
        ("ConfirmDialog", ConfirmDialog, [("parent", EMPTY), ("title", EMPTY), ("message", EMPTY), ("ok", "OK"),
                                          ("cancel", "Cancel"), ("danger", False), ("details", None)]),
        ("confirm", confirm, [("parent", EMPTY), ("title", EMPTY), ("message", EMPTY), ("ok", "OK"),
                              ("cancel", "Cancel"), ("danger", False), ("details", None)]),
    )
    for name, obj, expected in expectations:
        got = parameters(obj) if obj is not None else None
        check(f"{name}({', '.join(n for n, _ in expected)}) in that order, with the plan's defaults",
              got == expected, got)
    exported = [getattr(wxhud, name, None) for name in ("HudFrame", "ConfirmDialog", "confirm")]
    check("wxhud exports HudFrame, ConfirmDialog and confirm",
          None not in exported and exported == [HudFrame, ConfirmDialog, confirm], exported)


section("interfaces", interfaces)


# 2. fit_geometry ----------------------------------------------------------------------------------------
def geometry_cases():
    if fit_geometry is None:
        check("frame.fit_geometry exists", False)
        return
    one = [(0, 0, 1920, 1040)]
    two = [(0, 0, 1920, 1040), (1920, 0, 1280, 984)]
    left = [(0, 0, 1920, 1040), (-1280, 200, 1280, 984)]
    size, minimum = (720, 560), (480, 360)
    cases = (
        ("no geometry: `size` centred on the first display", None, one, (600, 240, 720, 560)),
        ("no geometry with two displays: centred on the first", None, two, (600, 240, 720, 560)),
        ("a rect on the second of two displays stays where it was", (2000, 100, 800, 600), two,
         (2000, 100, 800, 600)),
        ("... also on a second display left of the first (negative x)", (-1200, 300, 800, 600), left,
         (-1200, 300, 800, 600)),
        ("a rect whose display is gone comes back centred on the first, at its own size",
         (2000, 100, 800, 600), one, (560, 220, 800, 600)),
        ("a big rect whose display is gone comes back clamped to the first display and centred",
         (3000, 0, 2400, 1300), one, (0, 0, 1920, 1040)),
        ("a rect hanging off the right edge is shifted inside", (1500, 100, 800, 600), one, (1120, 100, 800, 600)),
        ("... off the left edge", (-300, 100, 800, 600), one, (0, 100, 800, 600)),
        ("... off the bottom edge", (100, 700, 800, 600), one, (100, 440, 800, 600)),
        ("... off the top edge while its grab point (x + w / 2, y + 16) is on the display",
         (100, -10, 800, 600), one, (100, 0, 800, 600)),
        ("a rect whose grab point is above every display comes back centred on the first",
         (100, -20, 800, 600), one, (560, 220, 800, 600)),
        ("a rect hanging off the second display's right edge is shifted inside that display",
         (2700, 100, 800, 600), two, (2400, 100, 800, 600)),
        ("a rect larger than its display is clamped to it", (100, 50, 2400, 1300), one, (0, 0, 1920, 1040)),
        ("... to the smaller second display that holds it", (2000, 0, 1600, 1000), two, (1920, 0, 1280, 984)),
        ("a rect under min_size grows to it", (100, 100, 300, 200), one, (100, 100, 480, 360)),
    )
    results = []
    for name, geometry, displays, expected in cases:
        before = [tuple(d) for d in displays]
        try:
            result = fit_geometry(geometry, size, minimum, displays)
        except Exception as error:  # noqa: BLE001 - reported as a failure
            result = f"{type(error).__name__}: {error}"
        results.append(result)
        check(f"fit_geometry: {name}",
              isinstance(result, tuple) and tuple(result) == expected and displays == before, (result, expected))
    check("fit_geometry returns a tuple of four ints",
          all(isinstance(r, tuple) and len(r) == 4 and all(type(v) is int for v in r) for r in results),
          [r for r in results if not (isinstance(r, tuple) and all(type(v) is int for v in r))][:3])


section("fit_geometry", geometry_cases)


# 3. The chrome's look ---------------------------------------------------------------------------------------
def chrome_look():
    if Chrome is None:
        check("chrome.Chrome exists", False)
        return
    body = Widget()
    widget, surface = chrome_on_surface(body)
    with recording_text() as calls:
        bmp = paint(surface)
    edges = {"left": pixel(bmp, 0, H // 2), "right": pixel(bmp, W - 1, H // 2), "top": pixel(bmp, W // 2, 0),
             "bottom": pixel(bmp, W // 2, H - 1)}
    check("the border is CYAN at 55 % on all four edges", all(near(p, BORDER, 12) for p in edges.values()),
          (edges, BORDER))
    square = {"top-left": pixel(bmp, 0, 0), "bottom-right": pixel(bmp, W - 1, H - 1)}
    check("... square at the top-left and bottom-right: the border reaches those corner pixels",
          all(strong(p) for p in square.values()), square)
    corners = {"top-right": [(W - 1, 0), (W - 2, 1), (W - 4, 1), (W - 1, 3)],
               "bottom-left": [(0, H - 1), (1, H - 2), (3, H - 2), (1, H - 4)]}
    outside = {name: [pixel(bmp, x, y) for x, y in spots] for name, spots in corners.items()}
    check("outside the cut corners (top-right and bottom-left) is background",
          all(near(p, BACKGROUND, 4) for spots in outside.values() for p in spots), outside)
    check("... and the cuts' 12 px diagonals carry the border",
          strong_ink(bmp, W - 7, 6) and strong_ink(bmp, 6, H - 7),
          (pixel(bmp, W - 7, 6), pixel(bmp, 6, H - 7)))

    titles = [c for c in calls if c["s"] == TITLE]
    subs = [c for c in calls if c["s"] == SUBTITLE]
    check("the title is drawn once, 12 px bold CYAN",
          len(titles) == 1 and titles[0]["size"] == 12 and titles[0]["weight"] >= 600 and titles[0]["color"] == T.cyan,
          titles)
    check("the subtitle is drawn once, 12 px regular DIM",
          len(subs) == 1 and subs[0]["size"] == 12 and subs[0]["weight"] < 600 and subs[0]["color"] == T.dim, subs)
    if titles and subs:
        title_box, sub_box = text_box(titles[0]), text_box(subs[0])
        check("... both on the title row (baselines within its 32 px), the subtitle after the title",
              0 < titles[0]["y"] <= 33 and 0 < subs[0]["y"] <= 33 and sub_box[0] >= title_box[1],
              (titles[0]["y"], subs[0]["y"], title_box, sub_box))

    def line_rows(x):
        return [y for y in range(24, 42) if near(pixel(bmp, x, y), LINE, 10)]

    rows = [line_rows(x) for x in (W // 4, W // 2, 3 * W // 4)]
    check("one 1 px line CYAN at 22 % runs under the title row, between y 30 and 34",
          len(rows[0]) == 1 and rows[0] == rows[1] == rows[2] and 30 <= rows[0][0] <= 34, (rows, LINE))
    line_y = rows[1][0] if len(rows[1]) == 1 else 32
    bx, by, bw, bh = body.rect
    check("the body lies below that line, inside the border, and gets the rest of the window",
          bx >= 1 and by > line_y and bx + bw <= W - 1 and by + bh <= H - 1 and bw >= W / 2 and bh >= (H - 34) / 2,
          body.rect)

    buttons = icon_buttons(widget)
    minimize, close = buttons.get("minimize"), buttons.get("close")
    check("the title row holds a plain minimize and a close-kind close IconButton",
          minimize is not None and close is not None and minimize.kind == "plain" and close.kind == "close",
          {name: b.kind for name, b in buttons.items()})
    if minimize is not None and close is not None:
        check("... at the right end of the row, minimize first, both inside the row",
              minimize.rect[0] < close.rect[0] and W - 30 <= close.rect[0] + close.rect[2] <= W - 1
              and all(b.rect[1] >= 0 and b.rect[1] + b.rect[3] <= 34 for b in (minimize, close)),
              (minimize.rect, close.rect))
    alone, _ = chrome_on_surface(buttons=("close",))
    check("buttons=(\"close\",) gives the close button alone", sorted(icon_buttons(alone)) == ["close"],
          sorted(icon_buttons(alone)))

    title_left = text_box(titles[0])[0] if titles else 28
    dot_area = (1, 1, max(1, int(title_left) - 2), 31)
    set_status = getattr(widget, "set_status", None)
    check("Chrome has set_status and set_subtitle",
          callable(set_status) and callable(getattr(widget, "set_subtitle", None)))
    if callable(set_status):
        set_status("error")
        reds = count(paint(surface), dot_area, T.red, tol=30)
        set_status("ok")
        dirty = surface.dirty
        shot = paint(surface)
        greens, reds_after = count(shot, dot_area, T.green, tol=30), count(shot, dot_area, T.red, tol=30)
        check("set_status draws the status dot left of the title in the state's colour (error RED, ok GREEN)",
              reds >= 12 and greens >= 12 and reds_after == 0, (reds, greens, reds_after))
        check("... and repaints it", dirty is not None, dirty)
    if callable(getattr(widget, "set_subtitle", None)):
        paint(surface)
        widget.set_subtitle("v0.1.2 \u00b7 REPLAY")
        dirty = surface.dirty
        with recording_text() as again:
            paint(surface)
        texts = [c["s"] for c in again]
        check("set_subtitle repaints the title row and draws the new subtitle instead of the old",
              dirty is not None and dirty[1] < 33 and "v0.1.2 \u00b7 REPLAY" in texts and SUBTITLE not in texts,
              (dirty, texts))

    grip_box = (W - 14, H - 14, 13, 13)
    grip = ink_pixels(bmp, grip_box)
    check("a resizable chrome draws a DIM grip in its bottom-right 12 x 12 corner",
          len(grip) >= 6 and tint(grip) == "dim", (len(grip), grip and tint(grip)))
    _fixed, fixed_surface = chrome_on_surface(resizable=False)
    fixed = ink_pixels(paint(fixed_surface), grip_box)
    check("... and resizable=False draws none there", fixed == [], fixed[:4])

    _filled, filled_surface = chrome_on_surface(Fill())
    shot = paint(filled_surface)
    cut = [pixel(shot, x, y) for x, y in corners["bottom-left"] + corners["top-right"]]
    check("a body that paints its whole rect leaves the cut corners background and the border on top of it",
          all(near(p, BACKGROUND, 4) for p in cut) and near(pixel(shot, 0, H // 2), BORDER, 12)
          and near(pixel(shot, W // 2, H - 1), BORDER, 12) and pixel(shot, W // 2, H // 2) == Fill.COLOUR,
          (cut, pixel(shot, 0, H // 2), pixel(shot, W // 2, H - 1), pixel(shot, W // 2, H // 2)))


section("the chrome's look", chrome_look)


# 4. The chrome's input ------------------------------------------------------------------------------------
def chrome_input():
    if Chrome is None:
        return
    names = ("on_move", "on_resize", "on_minimize", "on_close")
    quiet, quiet_surface = chrome_on_surface(Fill())
    check("on_move, on_resize, on_minimize and on_close are attributes, None by default",
          all(getattr(quiet, name, "missing") is None for name in names),
          {name: getattr(quiet, name, "missing") for name in names})
    error = None
    try:
        for x, y in ((W / 2, 16), (W - 7, H - 7)):
            surface_down(quiet_surface, x, y)
            surface_up(quiet_surface, x, y)
        for button in icon_buttons(quiet).values():
            click(quiet_surface, *centre(button))
    except Exception as caught:  # noqa: BLE001 - reported as a failure
        error = f"{type(caught).__name__}: {caught}"
    check("presses on the title row, the grip and the icons raise nothing while no callback is set",
          error is None, error)

    log = []
    widget, surface = chrome_on_surface(Fill())  # the body covers the grip's corner
    widget.on_move = lambda: log.append("move")
    widget.on_resize = lambda: log.append("resize")
    widget.on_minimize = lambda: log.append("minimize")
    widget.on_close = lambda: log.append("close")
    points = row_points(widget, surface, TITLE, SUBTITLE)
    for name in ("status dot", "title", "subtitle", "empty middle"):
        if name not in points:
            check(f"a press on the title row's {name} calls on_move once, at the press", False, "not found")
            continue
        log.clear()
        surface_down(surface, *points[name])
        at_press = list(log)
        surface_up(surface, *points[name])
        check(f"a press on the title row's {name} calls on_move once, at the press",
              at_press == ["move"] and log == ["move"], (points[name], at_press, log))
    log.clear()
    surface_down(surface, W - 7, H - 7)
    at_press = list(log)
    surface_up(surface, W - 7, H - 7)
    check("a press on the grip calls on_resize once, at the press, even over a body that covers the corner",
          at_press == ["resize"] and log == ["resize"], (at_press, log))
    buttons = icon_buttons(widget)
    for icon, expected in (("minimize", ["minimize"]), ("close", ["close"])):
        log.clear()
        if icon in buttons:
            click(surface, *centre(buttons[icon]))
        check(f"a click on the {icon} icon calls on_{icon} once and never on_move", log == expected, log)
    log.clear()
    click(surface, W / 2, H / 2)
    check("a click in the body calls none of the callbacks", log == [], log)


section("the chrome's input", chrome_input)


# 5. HudFrame ---------------------------------------------------------------------------------------------
def hud_frame():
    if HudFrame is None:
        check("frame.HudFrame exists", False)
        return
    closes = []
    body = Widget()
    SQUARED.clear()
    frame = HudFrame(TITLE, body, SUBTITLE, on_geometry=lambda rect: EVENTS.append(("geometry", rect)),
                     on_close=lambda: closes.append(1))
    FRAMES.append(frame)
    close_events = []
    frame.Bind(wx.EVT_CLOSE, lambda event: close_events.append(1))
    hwnd = frame.GetHandle()
    style = frame.GetWindowStyleFlag()
    check("HudFrame is a wx.Frame that does not show itself", isinstance(frame, wx.Frame) and not frame.IsShown())
    check("its wx style is wx.BORDER_NONE | wx.MINIMIZE_BOX | wx.CLIP_CHILDREN: no caption, no resize border",
          (style & wx.BORDER_MASK) == wx.BORDER_NONE and bool(style & wx.MINIMIZE_BOX)
          and bool(style & wx.CLIP_CHILDREN) and not style & wx.CAPTION and not style & wx.RESIZE_BORDER, hex(style))
    native = native_style(frame)
    check("the native window has no caption either (wx 3.4 adds WS_CAPTION for wx.MINIMIZE_BOX): "
          "the client area is the whole window",
          not native & WS_CAPTION and tuple(frame.GetClientSize()) == tuple(frame.GetSize()),
          (hex(native), tuple(frame.GetClientSize()), tuple(frame.GetSize())))
    check("... and keeps the native minimize box (WS_MINIMIZEBOX), so the taskbar can minimize it",
          bool(native & WS_MINIMIZEBOX), hex(native))
    check("SetMinSize(min_size)", tuple(frame.GetMinSize()) == (480, 360), tuple(frame.GetMinSize()))
    check("chrome.set_square_corners(hwnd) runs once at creation", SQUARED == [hwnd], (SQUARED, hwnd))
    real_square = REAL.get("set_square_corners")
    result = real_square(hwnd) if callable(real_square) else None
    check("set_square_corners returns 0 (S_OK) on this machine", result == 0, result)

    area = tuple(wx.Display(0).GetClientArea())

    def centred(w, h):
        return (area[0] + (area[2] - w) / 2, area[1] + (area[3] - h) / 2, w, h)

    def placed(rect, expected):
        return all(abs(a - b) <= 1 for a, b in zip(rect[:2], expected[:2])) and tuple(rect[2:]) == tuple(expected[2:])

    check("with no geometry: `size` centred on the first display's client area",
          placed(tuple(frame.GetRect()), centred(720, 560)), (tuple(frame.GetRect()), centred(720, 560)))
    inside = (area[0] + 40, area[1] + 30, 640, 400)
    kept = HudFrame("KEPT", Widget(), geometry=inside)
    FRAMES.append(kept)
    check("a remembered geometry on the first display is kept", tuple(kept.GetRect()) == inside,
          (tuple(kept.GetRect()), inside))
    lost = HudFrame("LOST", Widget(), geometry=(-30000, -30000, 800, 600))
    FRAMES.append(lost)
    check("a remembered geometry on no display comes back centred on the first display's client area",
          placed(tuple(lost.GetRect()), centred(800, 600)), (tuple(lost.GetRect()), centred(800, 600)))
    custom = dataclasses.replace(T, cyan=(40, 200, 255))
    themed = HudFrame("THEMED", Widget(), theme=custom, renderer="default")
    FRAMES.append(themed)
    themed_window, _ = parts(themed)
    check("the theme and renderer given reach its SurfaceWindow",
          themed_window is not None and themed_window.surface.theme is custom and themed_window.renderer == "default",
          themed_window and (themed_window.surface.theme is custom, themed_window.renderer))

    window, root = parts(frame)
    attr_window, attr_chrome = getattr(frame, "window", None), getattr(frame, "chrome", None)
    check("`window` is its one SurfaceWindow; `chrome`, a Chrome holding the root widget, is that window's root",
          window is not None and attr_window is not None and attr_window.GetHandle() == window.GetHandle()
          and isinstance(attr_chrome, Chrome) and root is attr_chrome and any(w is body for w in descendants(root)),
          (window, attr_window, attr_chrome, root))
    if window is None or root is None:
        return
    window.scale = 1.0
    client = tuple(frame.GetClientSize())
    check("the SurfaceWindow fills the frame: at scale 1 the surface is the frame's client size",
          tuple(window.GetSize()) == client and window.surface.size == (float(client[0]), float(client[1])),
          (tuple(window.GetSize()), window.surface.size, client))
    with recording_text() as calls:
        shot = window.render_to_bitmap()
    sw, sh = shot.GetWidth(), shot.GetHeight()
    texts = [c["s"] for c in calls]
    edges = [pixel(shot, 0, sh // 2), pixel(shot, sw - 1, sh // 2), pixel(shot, sw // 2, 0), pixel(shot, sw // 2, sh - 1)]
    tips = [pixel(shot, sw - 1, 0), pixel(shot, sw - 2, 1), pixel(shot, 0, sh - 1), pixel(shot, 1, sh - 2)]
    check(f"[{window.renderer}] the frame draws its chrome: title, subtitle, the border on every edge, "
          "background outside the cut corners",
          TITLE in texts and SUBTITLE in texts and all(near(p, BORDER, 12) for p in edges)
          and all(near(p, BACKGROUND, 4) for p in tips), (texts, edges, tips))

    # a press on the title row: scheduled, then the native drag, then the geometry
    points = row_points(root, window.surface, TITLE, SUBTITLE)
    EVENTS.clear()
    press_at(window, *points["empty middle"])
    early = list(EVENTS)
    pressed = window.surface.captured
    pressed_rect = pressed.rect if pressed is not None else None
    dispatched = []
    original = window.surface.dispatch_mouse
    window.surface.dispatch_mouse = lambda event: (dispatched.append(event), original(event))[-1]
    try:
        raised = run_pending()
    finally:
        del window.surface.dispatch_mouse
    rect = tuple(frame.GetRect())
    check("a press on the title row only schedules the drag: nothing reaches native_drag inside the press",
          early == [], early)
    check("after the pending calls run: native_drag(hwnd, HTCAPTION) once, then on_geometry(the frame's rect)",
          EVENTS == [("drag", hwnd, 2), ("geometry", rect)] and all(type(v) is int for v in EVENTS[-1][1]),
          (EVENTS, hwnd, rect))
    check("... the scheduled call raised nothing", not raised, getattr(sys, "last_value", None))
    check("... the wx capture is released", not window.HasCapture())
    check("... the surface holds no capture and no widget stays pressed",
          window.surface.captured is None and not any(w.pressed for w in descendants(root)),
          (window.surface.captured, [type(w).__name__ for w in descendants(root) if w.pressed]))
    ups = [e for e in dispatched if e.kind == "up"]
    check("... the press was ended with an \"up\" outside the pressed widget (no click)",
          pressed_rect is not None and bool(ups) and all(not contains(pressed_rect, e.x, e.y) for e in ups),
          (pressed_rect, ups))

    EVENTS.clear()
    press_at(window, sw - 7, sh - 7)
    early = list(EVENTS)
    raised = run_pending()
    rect = tuple(frame.GetRect())
    check("a press on the grip schedules native_drag(hwnd, HTBOTTOMRIGHT), then on_geometry(the frame's rect)",
          early == [] and EVENTS == [("drag", hwnd, 17), ("geometry", rect)] and not raised, (early, EVENTS))
    check("... and leaves no capture and no pressed widget",
          not window.HasCapture() and window.surface.captured is None and not any(w.pressed for w in descendants(root)))

    EVENTS.clear()
    bx, by, bw, bh = body.rect
    wx_click(window, bx + bw / 2, by + bh / 2)
    run_pending()
    check("a click in the body schedules nothing", EVENTS == [], EVENTS)

    buttons = icon_buttons(root)
    EVENTS.clear()
    if "close" in buttons:
        wx_click(window, *centre(buttons["close"]))
    run_pending()
    check("a click on the close icon calls on_close once, never Close() and never native_drag",
          closes == [1] and close_events == [] and EVENTS == [] and bool(frame), (closes, close_events, EVENTS))
    EVENTS.clear()
    if "minimize" in buttons:
        wx_click(window, *centre(buttons["minimize"]))
    run_pending()
    check("a click on the minimize icon iconizes the frame (still not shown), never native_drag",
          frame.IsIconized() and not frame.IsShown() and EVENTS == [], (frame.IsIconized(), EVENTS))

    # a hidden or iconized frame drops its surface's focus, so an edited
    # field commits before the window goes to the tray (plan 2, 79e06f3)
    from wxhud.widgets import Button
    held = Button("HELD")
    holder = HudFrame("FOCUS", held)
    FRAMES.append(holder)
    holder_window, _holder_root = parts(holder)
    if holder_window is not None:
        holder_window.surface.focus(held)
        focused_before = holder_window.surface.focused is held
        holder.Show(False)
        check("Show(False) clears the surface's focus (an edited field commits)",
              focused_before and holder_window.surface.focused is None, holder_window.surface.focused)
        holder_window.surface.focus(held)
        holder.Iconize(True)
        check("Iconize(True) clears the surface's focus too",
              holder_window.surface.focused is None, holder_window.surface.focused)
    else:
        check("Show(False) clears the surface's focus (an edited field commits)", False, "no SurfaceWindow")
        check("Iconize(True) clears the surface's focus too", False, "no SurfaceWindow")

    plain = HudFrame("PLAIN", Widget())
    FRAMES.append(plain)
    plain_closes = []
    plain.Bind(wx.EVT_CLOSE, lambda event: plain_closes.append(1))
    plain_window, plain_root = parts(plain)
    EVENTS.clear()
    if plain_window is not None:
        plain_window.scale = 1.0
        plain_buttons = icon_buttons(plain_root)
        if "close" in plain_buttons:
            wx_click(plain_window, *centre(plain_buttons["close"]))
        run_pending()
    check("without on_close, the close icon calls Close(): one EVT_CLOSE, no native_drag",
          plain_closes == [1] and EVENTS == [], (plain_closes, EVENTS))


section("HudFrame", hud_frame)


# 6. ConfirmDialog and confirm -------------------------------------------------------------------------------
MESSAGE_LINES = ["Delete the capture 2026-12-20 alpha?", "Its recording goes to the recycle bin."]
MESSAGE = "\n".join(MESSAGE_LINES)


def dialog_buttons(root):
    return {widget.text: widget for widget in descendants(root) if isinstance(widget, Button)} if root else {}


def answer(dlg, how, ok="OK", cancel="Cancel"):
    window, root = parts(dlg)
    window.scale = 1.0
    surface = window.surface
    if how == "escape":
        press(surface, "escape")
        return
    target = {"ok": dialog_buttons(root).get(ok), "cancel": dialog_buttons(root).get(cancel),
              "close": icon_buttons(root).get("close")}[how]
    click(surface, *centre(target))


def confirm_dialog():
    if ConfirmDialog is None:
        check("dialog.ConfirmDialog exists", False)
        return
    dlg = ConfirmDialog(None, "DELETE CAPTURE", MESSAGE, "DELETE", "KEEP", True)
    DIALOGS.append(dlg)
    window, root = parts(dlg)
    style = dlg.GetWindowStyleFlag()
    check("ConfirmDialog is a wx.Dialog that does not show itself", isinstance(dlg, wx.Dialog) and not dlg.IsShown())
    check("... with wx.BORDER_NONE and no caption, wx or native: the client area is the whole window",
          (style & wx.BORDER_MASK) == wx.BORDER_NONE and not style & wx.CAPTION and not native_style(dlg) & WS_CAPTION
          and tuple(dlg.GetClientSize()) == tuple(dlg.GetSize()),
          (hex(style), hex(native_style(dlg)), tuple(dlg.GetClientSize()), tuple(dlg.GetSize())))
    check("... holding one SurfaceWindow whose root is a Chrome", window is not None and isinstance(root, Chrome),
          (window, root))
    if window is None or root is None:
        return
    window.scale = 1.0
    sw, sh = window.surface.size
    check("its chrome has the close button alone", sorted(icon_buttons(root)) == ["close"], sorted(icon_buttons(root)))
    check("result is None before any answer", getattr(dlg, "result", "missing") is None, getattr(dlg, "result", "missing"))
    labels = sorted((w for w in descendants(root) if isinstance(w, Label) and w.text in MESSAGE_LINES),
                    key=lambda w: w.rect[1])
    check("the message is one Label per line, top to bottom",
          [w.text for w in labels] == MESSAGE_LINES and labels[0].rect[1] + labels[0].rect[3] <= labels[1].rect[1],
          [(w.text, w.rect) for w in labels])
    with recording_text() as calls:
        window.render_to_bitmap()
    drawn = [c["s"] for c in calls]
    check("... each drawn whole, and the title too: the dialog is sized to show them",
          all(line in drawn for line in MESSAGE_LINES + ["DELETE CAPTURE"]), drawn)
    buttons = dialog_buttons(root)
    ok, cancel = buttons.get("DELETE"), buttons.get("KEEP")
    check("Button(cancel) is a normal button and Button(ok) a danger one when danger",
          ok is not None and cancel is not None and cancel.kind == "normal" and ok.kind == "danger",
          {text: b.kind for text, b in buttons.items()})
    if ok is not None and cancel is not None and labels:
        inside = all(b.rect[0] >= 0 and b.rect[0] + b.rect[2] <= sw and b.rect[1] >= 0 and b.rect[1] + b.rect[3] <= sh
                     for b in (ok, cancel))
        below = min(ok.rect[1], cancel.rect[1]) >= max(w.rect[1] + w.rect[3] for w in labels)
        right = cancel.rect[0] < ok.rect[0] and cancel.rect[0] > sw - (ok.rect[0] + ok.rect[2])
        check("... below the message, inside the window, right-aligned with Cancel left of OK",
              inside and below and right, (cancel.rect, ok.rect, (sw, sh)))
    check("danger: the first focus is Cancel, set when the dialog is built", window.surface.focused is cancel,
          window.surface.focused)

    plain = ConfirmDialog(None, "CONFIRM", "Save the settings?")
    DIALOGS.append(plain)
    plain_window, plain_root = parts(plain)
    plain_buttons = dialog_buttons(plain_root)
    check("the defaults: OK (primary) and Cancel (normal), and the first focus is OK",
          plain_window is not None and plain_buttons.get("OK") is not None and plain_buttons["OK"].kind == "primary"
          and plain_buttons.get("Cancel") is not None and plain_buttons["Cancel"].kind == "normal"
          and plain_window.surface.focused is plain_buttons["OK"],
          ({text: b.kind for text, b in plain_buttons.items()}, plain_window and plain_window.surface.focused))

    for how, label, expected in (("ok", "OK", True), ("cancel", "Cancel", False), ("escape", "Escape", False),
                                 ("close", "the close icon", False)):
        outcome = {}
        for modal in (False, True):
            dlg = ConfirmDialog(None, "CONFIRM", MESSAGE, "DELETE", "KEEP")
            DIALOGS.append(dlg)
            ends = []
            dlg.EndModal = lambda code, ends=ends: ends.append(code)
            if modal:
                dlg.IsModal = lambda: True
            try:
                answer(dlg, how, "DELETE", "KEEP")
                outcome[modal] = (getattr(dlg, "result", "missing"), len(ends))
            except Exception as error:  # noqa: BLE001 - reported as a failure
                outcome[modal] = f"{type(error).__name__}: {error}"
        check(f"{label} -> result {expected}; EndModal once while modal, never otherwise",
              outcome == {False: (expected, 0), True: (expected, 1)}, outcome)

    for clicks, expected in ((True, True), (False, False)):
        dlg = ConfirmDialog(None, "CONFIRM", MESSAGE, "DELETE", "KEEP", True)
        DIALOGS.append(dlg)

        def modal_loop(dlg=dlg, clicks=clicks):
            dlg.IsModal = lambda: True
            dlg.EndModal = lambda code: None
            if clicks:
                answer(dlg, "ok", "DELETE", "KEEP")
            return wx.ID_OK if clicks else wx.ID_CANCEL

        dlg.ShowModal = modal_loop
        got = dlg.show_modal() if callable(getattr(dlg, "show_modal", None)) else "missing"
        check(f"show_modal() returns {expected} (a bool) " + ("after OK" if clicks else "when nothing answered"),
              got is expected, got)

    if confirm is not None:
        seen, destroyed = [], []
        mode = {"how": "ok"}
        saved = {name: ConfirmDialog.__dict__.get(name) for name in ("ShowModal", "Destroy")}
        original_destroy = ConfirmDialog.Destroy

        def fake_show_modal(self):
            window, root = parts(self)
            buttons = dialog_buttons(root)
            focused = window.surface.focused if window else None
            seen.append({"buttons": {text: b.kind for text, b in buttons.items()},
                         "focus": getattr(focused, "text", None),
                         "lines": [w.text for w in descendants(root) if isinstance(w, Label)] if root else []})
            self.IsModal = lambda: True
            self.EndModal = lambda code: None
            ok_text = "DELETE" if "DELETE" in buttons else "OK"
            cancel_text = "KEEP" if "KEEP" in buttons else "Cancel"
            answer(self, mode["how"], ok_text, cancel_text)
            return wx.ID_OK

        def fake_destroy(self):
            destroyed.append(self)
            return original_destroy(self)

        ConfirmDialog.ShowModal = fake_show_modal
        ConfirmDialog.Destroy = fake_destroy
        try:
            got = confirm(None, "DELETE CAPTURE", MESSAGE, "DELETE", "KEEP", True)
            run_pending()
            check("confirm() builds one dialog with its values (Cancel focused when danger), shows it modally, "
                  "destroys it and returns True on OK",
                  got is True and len(seen) == 1 and seen[0]["buttons"] == {"KEEP": "normal", "DELETE": "danger"}
                  and seen[0]["focus"] == "KEEP" and all(line in seen[0]["lines"] for line in MESSAGE_LINES)
                  and len(destroyed) == 1, (got, seen, len(destroyed)))
            seen.clear()
            destroyed.clear()
            mode["how"] = "escape"
            got = confirm(None, "CONFIRM", "Save the settings?")
            run_pending()
            check("... and False on Escape, with the defaults OK / Cancel (OK focused)",
                  got is False and len(seen) == 1 and seen[0]["buttons"] == {"Cancel": "normal", "OK": "primary"}
                  and seen[0]["focus"] == "OK" and len(destroyed) == 1, (got, seen, len(destroyed)))
        finally:
            for name, value in saved.items():
                if value is None:
                    delattr(ConfirmDialog, name)
                else:
                    setattr(ConfirmDialog, name, value)
    else:
        check("dialog.confirm exists", False)

    dragged = ConfirmDialog(None, "CONFIRM", MESSAGE)
    DIALOGS.append(dragged)
    drag_window, drag_root = parts(dragged)
    if drag_window is None:
        return
    drag_window.scale = 1.0
    points = row_points(drag_root, drag_window.surface, "CONFIRM", None)
    EVENTS.clear()
    press_at(drag_window, *points["empty middle"])
    early = list(EVENTS)
    raised = run_pending()
    check("a press on the dialog's title row schedules native_drag(hwnd, HTCAPTION) like HudFrame's",
          early == [] and EVENTS == [("drag", dragged.GetHandle(), 2)] and not raised
          and not drag_window.HasCapture() and drag_window.surface.captured is None,
          (early, EVENTS, dragged.GetHandle(), drag_window.surface.captured))
    EVENTS.clear()
    dw, dh = drag_window.surface.size
    wx_click(drag_window, dw - 7, dh - 7)
    run_pending()
    check("the dialog has no grip: a press at its bottom-right corner starts no resize",
          not any(e[0] == "drag" and e[2] == 17 for e in EVENTS), EVENTS)


section("ConfirmDialog", confirm_dialog)


# 7. Nothing touched the desktop -------------------------------------------------------------------------------
check("frame.py and dialog.py reach native_drag through the chrome module at call time: "
      "the stand-in installed at import never ran", EARLY_DRAGS == [], EARLY_DRAGS)
check("nothing called SendMessageW / PostMessageW / ReleaseCapture through ctypes.windll", WIN32_CALLS == [],
      WIN32_CALLS)
check("nothing showed a window", SHOWN == [], SHOWN)

for _ in range(8):  # a check that failed may have left a wx capture behind
    if wx.Window.GetCapture() is None:
        break
    wx.Window.GetCapture().ReleaseMouse()
for cls, name, own in _GUARDED:
    if own is None:
        delattr(cls, name)
    else:
        setattr(cls, name, own)
for top in DIALOGS + FRAMES:
    if top:
        top.Destroy()

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
