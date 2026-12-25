r"""Acceptance tests for the review of wxhud plan 2 task 5, the window chrome,
HudFrame and the confirm dialog (review items 179-187).

Written by the reviewer before the fixes: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong). No window is ever shown: every wx entry
point that could show, restore, maximize, raise or run a top-level window
modally is a recorder for the whole run (wx.TopLevelWindow, wx.Frame and
wx.Dialog: Show, ShowModal, ShowWindowModal, ShowFullScreen,
ShowWithoutActivating, ShowWithEffect, Restore, Maximize, Raise,
RequestUserAttention, Iconize), wxhud.chrome.native_drag is a recorder, and
ctypes.windll.user32's SendMessage / PostMessage / ReleaseCapture /
SetForegroundWindow / ShowWindow (and friends) are stubs; SetWindowPos and
SetWindowLongW pass through with any request to show taken out. The last
checks assert that no frame or dialog built here is shown, natively or for
wx. No check touches the clipboard, the tray or an OS dialog; no text width
is assumed (texts are measured with the measuring painter), colours are
RGB. SurfaceWindow.GetDPIScaleFactor is replaced for the whole run: 1.0,
and 1.5 while item 181's frame and dialog are built.

Rules these checks pin:
- Hiding a HudFrame commits an edited field exactly once and raises nothing
  (item 179). A HudFrame holding a focused TextField edited from "a" to
  "ab": a wx.ShowEvent with IsShown() True leaves the focus alone; one with
  IsShown() False (processed by the frame's event handler) raises nothing
  (nothing reaches stderr or sys.last_value), clears the surface's focus and
  calls on_commit("ab") once, and a Show(False) after it commits nothing
  more. wxPython 4.4's ShowEvent has IsShown(), not GetShow(). Hide()
  clears the focus and commits once too (wx's own Hide never reaches a
  Python Show override) and returns a bool; Show(False) returns a bool, as
  wx.Frame.Show does, and clears the focus.
- The title row fits its texts before the icon buttons (item 180). On a
  200 px Chrome with a long title and subtitle, and on one with a short
  title and a long subtitle, every non-empty text drawn on the title row
  (baseline within the 32 px row) ends at or left of the first
  IconButton's x (0.5 px of measuring slack); the title is drawn
  whole or as a non-empty prefix of itself ending in the ellipsis
  "\u2026"; a subtitle, when drawn, is whole or such a prefix too and starts
  after the title ends. A 480 px chrome still draws the short title and
  subtitle whole. ConfirmDialog sizes itself for its title too:
  ConfirmDialog(None, "DELETE THE CAPTURE FROM 20 DECEMBER", "Sure?")
  rendered with its own renderer draws that title whole, ending left of the
  close icon, and the close icon's rect holds DIM glyph ink (its summed ink
  leans DIM, not CYAN: no title ink over it).
- Logical sizes become physical pixels at the surface's scale (item 181):
  the scale is the SurfaceWindow's (window.scale, from its
  GetDPIScaleFactor), the one the surface is painted with. A ConfirmDialog
  built while that factor is 1.5: every message Label is at least as wide
  as Label.measure gives, the buttons' top is at or below the last message
  line's bottom, the buttons lie inside the surface, and the dialog's
  physical size is 1.5 times the size the same dialog has at 1.0 (within
  3 px). A HudFrame built at 1.5 with size=(720, 560) and no geometry is
  1080 x 840 physical pixels (or the first display's client area when that
  is smaller) with a min size of 720 x 540; a remembered geometry is a
  GetRect, physical already, and is kept as given.
- ConfirmDialog places itself (item 182): built over a HudFrame placed at
  (900, 300, 800, 600), its centre is within 1 px of the frame's centre
  (when that rect fits a display's client area) and its rect lies inside a
  display's client area; with no parent it is centred on the first display's
  client area (within 1 px); a dialog wider than its parent, over a parent at
  the first display's top-left corner, is shifted fully inside that client
  area.
- Escape answers False whatever holds the dialog's focus (item 183): with
  the close icon focused (focused directly, or reached by one Tab from OK)
  and with nothing focused (after surface.focus(None)), Escape delivered
  through the dialog's surface (surface.dispatch_key, the path the window's
  key events take) sets result False and, IsModal() stubbed True, calls
  EndModal(wx.ID_CANCEL) once. The surface's own rule stays: with nothing
  focused a key reaches no widget (test_surface.py pins "... and Space
  reaches nothing"), so handing such a key to the root breaks that test.
  agent_frame_dialog.py's check "Escape with no button focused reaches
  nothing: result stays None" pins the opposite of this item and has to
  change with it.
- show_modal() starts with no answer (item 184): after Enter on OK outside a
  modal loop (result True), a show_modal() whose loop (ShowModal stubbed,
  IsModal() True) clicks Cancel calls EndModal(wx.ID_CANCEL) once and returns
  False, result False; a second answer inside that same loop calls EndModal
  no more.
- The dialog's size is bounded (item 185): a 400-character message (wider
  than the first display) gives a dialog no wider than the first display's
  client area, its message is drawn whole, cut in several lines (since
  2026-12-25; before, one line ending in "\u2026"), and both buttons lie
  inside the dialog.
- The title row's padding is the mockup's 12 px inside the 1 px border
  (item 186): the status dot's leftmost strong ink is at x 13 +- 1.
- set_status and set_subtitle repaint the title row only (item 187): after
  either, surface.dirty is no taller than 33 px and still covers what
  changed (the dot's ink; the old and the new subtitle's boxes).

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t5.py
"""

import contextlib
import ctypes
import io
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


def section(title, body):
    """Run one group of checks; an exception is one FAIL line, never a crash."""
    try:
        body()
    except Exception as error:  # noqa: BLE001 - reported as a failure
        frames = list(traceback.extract_tb(error.__traceback__))
        here = [frame.lineno for frame in frames if Path(frame.filename).name == Path(__file__).name]
        where = f"test line {here[-1]}" if here else ""
        last = frames[-1] if frames else None
        origin = f"{Path(last.filename).name}:{last.lineno}" if last is not None else ""
        check(f"{title}: runs without raising", False,
              f"{type(error).__name__}: {error} ({where}, raised at {origin})")


# -- safety nets, before wx and wxhud are imported ---------------------------------------------------
# Win32 calls that could show, raise, activate or drag a window are recorded, never made.
WIN32_CALLS = []
_USER32 = ctypes.windll.user32
for _name in ("SendMessageW", "SendMessageA", "PostMessageW", "PostMessageA", "ReleaseCapture",
              "SetForegroundWindow", "ShowWindow", "ShowWindowAsync", "BringWindowToTop",
              "SetActiveWindow", "AnimateWindow", "FlashWindow", "FlashWindowEx"):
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

# The test's own reader of native window state (a separate DLL object).
_READER = ctypes.WinDLL("user32")
_READER.GetWindowLongW.restype = ctypes.c_long
_READER.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
_READER.IsWindowVisible.argtypes = [ctypes.c_void_p]


def native_style(window):
    return _READER.GetWindowLongW(ctypes.c_void_p(window.GetHandle()), GWL_STYLE) & 0xFFFFFFFF


def native_visible(window):
    return bool(native_style(window) & WS_VISIBLE) or bool(_READER.IsWindowVisible(
        ctypes.c_void_p(window.GetHandle())))


import wx  # noqa: E402

# No top-level window is ever shown, restored, maximized, raised or run modally.
SHOWN = []
ICONIZED = []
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
        SHOWN.append(f"{type(self).__name__}.{name}")
        return wx.ID_CANCEL if name == "ShowModal" else False

    setattr(cls, name, fake)


for _cls in (wx.TopLevelWindow, wx.Frame, wx.Dialog):
    for _method in _GUARD_NAMES:
        _guard(_cls, _method)

import wxhud  # noqa: E402
from wxhud import chrome as chrome_module  # noqa: E402

DRAGS = []
chrome_module.native_drag = lambda hwnd, hit: DRAGS.append((int(hwnd), hit))  # never the real one

from wxhud import painter as painter_module  # noqa: E402
from wxhud.events import KeyEvent  # noqa: E402
from wxhud.layout import Column  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, ensure_app, paint, press, type_text  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Button, IconButton, Label  # noqa: E402
from wxhud.window import SurfaceWindow  # noqa: E402

# The DPI factor every SurfaceWindow starts from: 1.0, and 1.5 while item 181 builds.
SCALE = {"value": 1.0}
SurfaceWindow.GetDPIScaleFactor = lambda self: SCALE["value"]

ensure_app()

Chrome = getattr(chrome_module, "Chrome", None)
HudFrame = getattr(wxhud, "HudFrame", None)
ConfirmDialog = getattr(wxhud, "ConfirmDialog", None)
TextField = getattr(wxhud, "TextField", None)
MP = measuring_painter()
ROW = 32.0
ELLIPSIS = "\u2026"
TITLE, SUBTITLE = "SCDASHBOARD", "v0.1.2 \u00b7 LIVE"
BACKGROUND = T.background
TOPS = []  # every frame and dialog built here


# -- helpers -----------------------------------------------------------------------------------------
def keep(top):
    TOPS.append(top)
    return top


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
    return {widget.icon: widget for widget in descendants(root) if isinstance(widget, IconButton)}


def dialog_buttons(root):
    return {widget.text: widget for widget in descendants(root) if isinstance(widget, Button)}


def centre(widget):
    x, y, w, h = widget.rect
    return x + w / 2, y + h / 2


def display_areas():
    return [tuple(wx.Display(i).GetClientArea()) for i in range(wx.Display.GetCount())]


def inside(rect, area):
    rx, ry, rw, rh = rect
    ax, ay, aw, ah = area
    return rx >= ax and ry >= ay and rx + rw <= ax + aw and ry + rh <= ay + ah


def covers(outer, inner):
    ox, oy, ow, oh = outer
    ix, iy, iw, ih = inner
    return ox <= ix and oy <= iy and ox + ow >= ix + iw and oy + oh >= iy + ih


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


def ink_pixels(bmp, rect, min_diff=40):
    x, y, w, h = (int(v) for v in rect)
    image = bmp.ConvertToImage()
    found = []
    for py in range(max(0, y), min(image.GetHeight(), y + h)):
        for px in range(max(0, x), min(image.GetWidth(), x + w)):
            rgb = (image.GetRed(px, py), image.GetGreen(px, py), image.GetBlue(px, py))
            if sum(abs(rgb[i] - BACKGROUND[i]) for i in range(3)) >= min_diff:
                found.append((px, py, rgb))
    return found


def lean(found, palette):
    """Which colour of `palette` ({name: RGB}) the summed ink leans to, by direction (cosine)."""
    sums = [sum(rgb[i] - BACKGROUND[i] for _, _, rgb in found) for i in range(3)]
    norm = math.sqrt(sum(v * v for v in sums)) or 1.0
    best, best_score = None, -2.0
    for name, colour in palette.items():
        direction = [colour[i] - BACKGROUND[i] for i in range(3)]
        score = sum(sums[i] * direction[i] for i in range(3)) / (norm * math.sqrt(sum(v * v for v in direction)))
        if score > best_score:
            best, best_score = name, score
    return best


def tint(found):
    """Which of DIM, CYAN, RED the summed ink leans to."""
    return lean(found, {"dim": T.dim, "cyan": T.cyan, "red": T.red})


def dot_ink(bmp, colour):
    """(x, y) of the strong ink of the status dot in `colour`, left of the title (x 1..24, y 4..28):
    at least half of the colour's strength on its strongest channel, leaning to it rather than to
    CYAN or DIM."""
    image = bmp.ConvertToImage()
    strongest = max(range(3), key=lambda i: colour[i] - BACKGROUND[i])
    palette = {"dot": colour, "cyan": T.cyan, "dim": T.dim}
    found = []
    for py in range(4, 29):
        for px in range(1, 25):
            rgb = (image.GetRed(px, py), image.GetGreen(px, py), image.GetBlue(px, py))
            diff = rgb[strongest] - BACKGROUND[strongest]
            if diff >= (colour[strongest] - BACKGROUND[strongest]) / 2 and lean([(px, py, rgb)], palette) == "dot":
                found.append((px, py))
    return found


def deliver(window, event):
    """Process a wx event on the window's handler; (the last stderr line, whether a handler raised)."""
    event.SetEventObject(window)
    before = getattr(sys, "last_value", None)
    saved, buffer = sys.stderr, io.StringIO()
    sys.stderr = buffer
    try:
        window.GetEventHandler().ProcessEvent(event)
    finally:
        sys.stderr = saved
    text = buffer.getvalue()
    lines = [line for line in text.splitlines() if line.strip()]
    raised = getattr(sys, "last_value", None) is not before or "Traceback" in text
    return (lines[-1] if lines else ""), raised


def ready(top, scale=1.0):
    """The top's SurfaceWindow laid out again at `scale` (as a resize would) and its root."""
    window, root = parts(top)
    if window is not None:
        window.scale = scale
    return window, root


def chrome_on_surface(title, subtitle, size):
    widget = Chrome(title, Widget(), subtitle)
    surface = Surface(widget)
    surface.resize(*size)
    return widget, surface


# 179. Hiding a HudFrame commits once and raises nothing ------------------------------------------------
def show_and_hide():
    commits = []
    field = TextField("a", on_commit=commits.append)
    frame = keep(HudFrame("SHOW", Column(field)))
    window, _root = parts(frame)
    surface = window.surface

    def edit():
        surface.focus(field)
        field.set_text("a")
        type_text(surface, "b")
        commits.clear()
        return surface.focused is field and field.text == "ab"

    check("(precondition) a TextField in a HudFrame is focused and edited to \"ab\"", edit(),
          (type(surface.focused).__name__, field.text))
    line, raised = deliver(frame, wx.ShowEvent(frame.GetId(), True))
    check("a wx.ShowEvent with IsShown() True raises nothing and leaves the focus on the field (item 179)",
          not raised and surface.focused is field and commits == [], (line, type(surface.focused).__name__, commits))
    line, raised = deliver(frame, wx.ShowEvent(frame.GetId(), False))
    check("a wx.ShowEvent with IsShown() False raises nothing (item 179)", not raised, line)
    check("... clears the surface's focus (item 179)", surface.focused is None, type(surface.focused).__name__)
    check("... and commits the edit exactly once (item 179)", commits == ["ab"], commits)
    after_event = list(commits)
    frame.Show(False)
    check("... a Show(False) after it commits nothing more (item 179)", commits == after_event == ["ab"],
          (after_event, commits))

    check("(precondition) the field is focused and edited again", edit(), (type(surface.focused).__name__, field.text))
    result = frame.Hide()
    check("Hide() clears the focus and commits the edit exactly once (item 179)",
          surface.focused is None and commits == ["ab"], (type(surface.focused).__name__, commits))
    check("... and returns a bool (item 179)", isinstance(result, bool), repr(result))

    check("(precondition) the field is focused and edited once more", edit(),
          (type(surface.focused).__name__, field.text))
    result = frame.Show(False)
    check("Show(False) returns a bool, as wx.Frame.Show does (item 179)", isinstance(result, bool), repr(result))
    check("... and clears the focus, committing once (item 179)",
          surface.focused is None and commits == ["ab"], (type(surface.focused).__name__, commits))
    check("... and the frame is still not shown", not frame.IsShown())


# 180. The title row fits its texts ------------------------------------------------------------------------
LONG_TITLE = "SCDASHBOARD CAPTURE REPLAY VIEWER"
LONG_SUB = "v0.1.2 \u00b7 LIVE \u00b7 telemetry 19 fps \u00b7 group 3 online"


def whole_or_cut(shown, full):
    if shown == full:
        return True
    return (shown.endswith(ELLIPSIS) and len(shown) > 1 and full.startswith(shown[:-1].rstrip())
            and bool(shown[:-1].rstrip()))


def title_row_fits():
    for label, title_text in (("a long title and subtitle", LONG_TITLE), ("a short title and a long subtitle", TITLE)):
        widget, surface = chrome_on_surface(title_text, LONG_SUB, (200, 120))
        with recording_text() as calls:
            paint(surface)
        row = [c for c in calls if c["s"] and c["y"] <= ROW]
        buttons = icon_buttons(widget)
        if not row or not buttons:
            check(f"(precondition) a 200 px chrome with {label} draws title-row text and has icon buttons", False,
                  ([c["s"] for c in row], sorted(buttons)))
            continue
        first = min(b.rect[0] for b in buttons.values())
        boxes = [(c["s"], tuple(round(v, 1) for v in text_box(c))) for c in row]
        check(f"on a 200 px chrome with {label}, every title-row text ends at or left of the first icon button "
              "(item 180)", all(box[1] <= first + 0.5 for _s, box in boxes), (first, boxes))
        title = next((c for c in row if c["weight"] >= 600 and c["color"] == T.cyan), None)
        check("... the title is drawn whole or as a non-empty prefix of itself ending in the ellipsis (item 180)",
              title is not None and whole_or_cut(title["s"], title_text), title and title["s"])
        others = [c for c in row if c is not title]
        if title is not None:
            title_end = text_box(title)[1]
            check("... a subtitle drawn there is whole or such a prefix, and starts after the title ends "
                  "(item 180)",
                  all(whole_or_cut(c["s"], LONG_SUB) and text_box(c)[0] >= title_end - 0.5 for c in others),
                  (round(title_end, 1), [(c["s"], tuple(round(v, 1) for v in text_box(c))) for c in others]))

    _wide, wide_surface = chrome_on_surface(TITLE, SUBTITLE, (480, 120))
    with recording_text() as wide_calls:
        paint(wide_surface)
    texts = [c["s"] for c in wide_calls if c["s"] and c["y"] <= ROW]
    check("a 480 px chrome still draws the short title and subtitle whole (item 180)",
          TITLE in texts and SUBTITLE in texts, texts)


def dialog_title():
    title = "DELETE THE CAPTURE FROM 20 DECEMBER"
    dlg = keep(ConfirmDialog(None, title, "Sure?"))
    window, root = ready(dlg)
    close = icon_buttons(root).get("close")
    if window is None or close is None:
        check("(precondition) the dialog has one SurfaceWindow and a close icon", False, (window, close))
        return
    with recording_text() as calls:
        bmp = window.render_to_bitmap()
    row = [c for c in calls if c["s"] and c["y"] <= ROW]
    drawn = next((c for c in row if c["s"] == title), None)
    check("ConfirmDialog(None, \"DELETE THE CAPTURE FROM 20 DECEMBER\", \"Sure?\") draws its title whole "
          "(item 180)", drawn is not None, [c["s"] for c in row])
    if drawn is not None:
        check("... ending left of the close icon (item 180)", text_box(drawn)[1] <= close.rect[0] + 0.5,
              (tuple(round(v, 1) for v in text_box(drawn)), close.rect, window.surface.size))
    glyph = ink_pixels(bmp, close.rect)
    check("... and the close icon's rect holds its DIM glyph with no title ink over it (item 180)",
          len(glyph) >= 8 and tint(glyph) == "dim", (len(glyph), glyph and tint(glyph), close.rect))


# 181. Logical sizes in physical pixels at the surface's scale ------------------------------------------------
SCALED_LINES = ["Delete the capture 2026-12-20_15-49?", "It cannot be undone."]


def build_scaled(scale, factory):
    SCALE["value"] = scale
    try:
        return keep(factory())
    finally:
        SCALE["value"] = 1.0


def dialog_scaled():
    def make():
        return ConfirmDialog(None, "Delete", "\n".join(SCALED_LINES), ok="Delete", danger=True)

    plain = build_scaled(1.0, make)
    dlg = build_scaled(1.5, make)
    window, root = parts(dlg)
    check("(precondition) the dialog built at 1.5 paints at 1.5", window is not None and window.scale == 1.5,
          window and window.scale)
    if window is None:
        return
    window.scale = 1.5  # laid out again at its client size, as a resize would
    labels = sorted((w for w in descendants(root) if isinstance(w, Label) and w.text in SCALED_LINES),
                    key=lambda w: w.rect[1])
    widths = [(w.text[:12], w.rect[2], w.measure(MP, 1e9)[0]) for w in labels]
    check("at scale 1.5 every message Label is at least as wide as its measured width (item 181)",
          len(labels) == 2 and all(have >= need for _t, have, need in widths), (widths, window.surface.size))
    buttons = list(dialog_buttons(root).values())
    if labels and buttons:
        top = min(b.rect[1] for b in buttons)
        bottom = max(w.rect[1] + w.rect[3] for w in labels)
        check("... the buttons' top is at or below the last message line's bottom (item 181)",
              top >= bottom - 1e-6, (top, bottom))
        sw, sh = window.surface.size
        check("... and the buttons lie inside the surface (item 181)",
              all(b.rect[0] >= 0 and b.rect[0] + b.rect[2] <= sw + 1e-6 and b.rect[1] + b.rect[3] <= sh + 1e-6
                  for b in buttons), ([b.rect for b in buttons], (sw, sh)))
    small, big = tuple(plain.GetSize()), tuple(dlg.GetSize())
    check("... and its physical size is 1.5 times the size the same dialog has at 1.0, within 3 px (item 181)",
          all(abs(big[i] - 1.5 * small[i]) <= 3 for i in range(2)), (small, big))


def frame_scaled():
    frame = build_scaled(1.5, lambda: HudFrame("SCALED", Widget(), size=(720, 560)))
    check("(precondition) the frame built at 1.5 paints at 1.5", frame.window.scale == 1.5, frame.window.scale)
    area = display_areas()[0]
    expected = (min(1080, area[2]), min(840, area[3]))
    check("a HudFrame built at 1.5 with size=(720, 560) and no geometry is 1080 x 840 physical pixels "
          "(or the first display's client area when smaller) (item 181)",
          tuple(frame.GetSize()) == expected, (tuple(frame.GetSize()), expected))
    check("... with a min size of 720 x 540 physical pixels (item 181)", tuple(frame.GetMinSize()) == (720, 540),
          tuple(frame.GetMinSize()))
    ax, ay, aw, ah = area
    geometry = (ax + 40, ay + 30, min(900, aw - 80), min(700, ah - 60))
    if geometry[2] < 720 or geometry[3] < 540:
        check("(precondition) the first display holds a 720 x 540 remembered geometry", False, area)
        return
    kept = build_scaled(1.5, lambda: HudFrame("KEPT", Widget(), geometry=geometry))
    check("... and a remembered geometry, a GetRect already in physical pixels, is kept as given at 1.5 "
          "(item 181)", tuple(kept.GetRect()) == geometry, (tuple(kept.GetRect()), geometry))


# 182. The dialog places itself ------------------------------------------------------------------------------------
def dialog_placement():
    areas = display_areas()
    frame = keep(HudFrame("PARENT", Widget(), geometry=(900, 300, 800, 600)))
    fx, fy, fw, fh = tuple(frame.GetRect())
    dlg = keep(ConfirmDialog(frame, "Delete", "Delete it?"))
    dx, dy, dw, dh = tuple(dlg.GetRect())
    middle = (fx + fw / 2, fy + fh / 2)
    ideal = (round(middle[0] - dw / 2), round(middle[1] - dh / 2), dw, dh)
    if any(inside(ideal, area) for area in areas):
        check("a dialog built over a HudFrame placed at (900, 300, 800, 600) is centred on it, within 1 px "
              "(item 182)", abs(dx + dw / 2 - middle[0]) <= 1 and abs(dy + dh / 2 - middle[1]) <= 1,
              ((dx, dy, dw, dh), (fx, fy, fw, fh)))
    check("... and lies inside a display's client area (item 182)", any(inside((dx, dy, dw, dh), a) for a in areas),
          ((dx, dy, dw, dh), areas))

    lone = keep(ConfirmDialog(None, "Delete", "Delete it?"))
    lx, ly, lw, lh = tuple(lone.GetRect())
    ax, ay, aw, ah = areas[0]
    check("with no parent the dialog is centred on the first display's client area, within 1 px (item 182)",
          abs(lx + lw / 2 - (ax + aw / 2)) <= 1 and abs(ly + lh / 2 - (ay + ah / 2)) <= 1,
          ((lx, ly, lw, lh), areas[0]))

    corner = keep(HudFrame("CORNER", Widget(), geometry=(ax, ay, 480, 360)))
    wide = keep(ConfirmDialog(corner, "Delete", "Delete " + "W" * 120 + "?"))
    rect = tuple(wide.GetRect())
    check("(precondition) the wide dialog is wider than its parent at the first display's top-left corner",
          rect[2] > corner.GetSize()[0] and tuple(corner.GetPosition()) == (ax, ay),
          (rect, tuple(corner.GetRect())))
    check("... and is shifted fully inside that display's client area (item 182)", inside(rect, areas[0]),
          (rect, areas[0]))


# 183. Escape answers whatever holds the focus ----------------------------------------------------------------------
def escape_anywhere():
    for how in ("the close icon focused", "the close icon reached by one Tab from OK", "nothing focused"):
        dlg = keep(ConfirmDialog(None, "Delete", "Delete it?"))
        window, root = ready(dlg)
        surface = window.surface
        close = icon_buttons(root).get("close")
        ends = []
        dlg.IsModal = lambda: True
        dlg.EndModal = lambda code, ends=ends: ends.append(code)
        if how == "the close icon focused":
            surface.focus(close)
            expected_focus = close
        elif how.startswith("the close icon reached"):
            press(surface, "tab")
            expected_focus = close
        else:
            surface.focus(None)
            expected_focus = None
        check(f"(precondition) {how}", surface.focused is expected_focus, type(surface.focused).__name__)
        surface.dispatch_key(KeyEvent("escape"))
        check(f"Escape with {how} answers False and calls EndModal(wx.ID_CANCEL) once (item 183)",
              dlg.result is False and ends == [wx.ID_CANCEL], (dlg.result, ends))


# 184. show_modal() starts with no answer -----------------------------------------------------------------------------
def latch():
    dlg = keep(ConfirmDialog(None, "Delete", "Delete it?"))
    window, root = ready(dlg)
    surface = window.surface
    press(surface, "enter")
    check("(precondition) Enter on the focused OK answers True outside a modal loop", dlg.result is True, dlg.result)
    cancel, ok = dialog_buttons(root).get("Cancel"), dialog_buttons(root).get("OK")
    ends, later = [], []

    def modal_loop():
        dlg.IsModal = lambda: True
        dlg.EndModal = lambda code: ends.append(code)
        click(surface, *centre(cancel))
        later.extend(ends)
        click(surface, *centre(ok))  # a second answer inside the same loop
        return wx.ID_CANCEL

    dlg.ShowModal = modal_loop
    got = dlg.show_modal()
    check("after an answer outside the modal loop, Cancel inside show_modal() calls EndModal(wx.ID_CANCEL) once "
          "(item 184)", later == [wx.ID_CANCEL], later)
    check("... show_modal() returns False and result is False (item 184)", got is False and dlg.result is False,
          (got, dlg.result))
    check("... and a second answer inside that loop calls EndModal no more (item 184)", ends == later,
          (later, ends))


# 185. The dialog's size is bounded -------------------------------------------------------------------------------------
def size_bound():
    area = display_areas()[0]
    message = "W" * 400
    while MP.text_width(message, T.size_body, 400) <= area[2]:
        message += message
    dlg = keep(ConfirmDialog(None, "Delete", message))
    width = dlg.GetSize()[0]
    check(f"a {len(message)}-character message (wider than the first display) gives a dialog no wider than "
          "that display's client area (item 185)", width <= area[2], (width, area))
    window, root = ready(dlg)
    with recording_text() as calls:
        window.render_to_bitmap()
    drawn = [c["s"] for c in calls if c["s"] and c["s"][:1] == "W"]
    check("... its message is drawn whole, cut in several lines (item 185; one line with an ellipsis until 2026-12-25)",
          len(drawn) > 1 and "".join(drawn) == message, [s[:6] + "..." + s[-3:] for s in drawn])
    sw, sh = window.surface.size
    buttons = list(dialog_buttons(root).values())
    check("... and both buttons lie inside the dialog (item 185)",
          len(buttons) == 2 and all(b.rect[0] >= 0 and b.rect[0] + b.rect[2] <= sw + 1e-6 for b in buttons),
          ([b.rect for b in buttons], (sw, sh)))


# 186. The title row's padding --------------------------------------------------------------------------------------------
def dot_padding():
    widget, surface = chrome_on_surface(TITLE, SUBTITLE, (480, 120))
    widget.set_status("ok")
    found = dot_ink(paint(surface), T.green)
    if not found:
        check("(precondition) the ok status dot draws GREEN ink left of the title", False)
        return
    left = min(x for x, _y in found)
    check("the status dot's leftmost ink is at x 13 +- 1: the 1 px border and the mockup's 12 px padding "
          "(item 186)", abs(left - 13) <= 1, (left, min(y for _x, y in found), max(x for x, _y in found)))


# 187. set_status and set_subtitle repaint the title row ----------------------------------------------------------------
def row_repaint():
    widget, surface = chrome_on_surface(TITLE, SUBTITLE, (480, 300))
    paint(surface)
    widget.set_status("error")
    dirty = surface.dirty
    found = dot_ink(paint(surface), T.red)
    dot = ((min(x for x, _y in found), min(y for _x, y in found),
            max(x for x, _y in found) - min(x for x, _y in found) + 1,
            max(y for _x, y in found) - min(y for _x, y in found) + 1) if found else None)
    check("set_status repaints no more than the title row: surface.dirty no taller than 33 px (item 187)",
          dirty is not None and dirty[3] <= 33, dirty)
    check("... and it covers the status dot (item 187)", dirty is not None and dot is not None and covers(dirty, dot),
          (dirty, dot))

    with recording_text() as before:
        paint(surface)
    widget.set_subtitle("v0.1.2 \u00b7 REPLAY")
    dirty = surface.dirty
    with recording_text() as after:
        paint(surface)
    old = next((c for c in before if c["s"] == SUBTITLE), None)
    new = next((c for c in after if c["s"] == "v0.1.2 \u00b7 REPLAY"), None)
    check("set_subtitle repaints no more than the title row: surface.dirty no taller than 33 px (item 187)",
          dirty is not None and dirty[3] <= 33, dirty)
    if old is not None and new is not None:
        left = min(text_box(old)[0], text_box(new)[0])
        right = max(text_box(old)[1], text_box(new)[1])
        check("... and it covers the old and the new subtitle (item 187)",
              dirty is not None and covers(dirty, (math.floor(left), 8, math.ceil(right) - math.floor(left), 18)),
              (dirty, (round(left, 1), round(right, 1))))
    else:
        check("(precondition) the old and the new subtitle are drawn", False, (old, new))


# Nothing was shown -------------------------------------------------------------------------------------------------------------
def nothing_shown():
    tops = [top for top in TOPS if top]
    handles = {top.GetHandle() for top in tops}
    tops += [top for top in wx.GetTopLevelWindows() if top and top.GetHandle() not in handles]
    shown = [top.GetTitle() or type(top).__name__ for top in tops if top.IsShown()]
    native = [top.GetTitle() or type(top).__name__ for top in tops if native_visible(top)]
    check(f"no frame or dialog built here is shown: IsShown() is False for all {len(tops)}", shown == [], shown)
    check("... and none is natively visible (WS_VISIBLE clear)", native == [], native)
    check("nothing called a wx show, restore, maximize, raise or modal entry point", SHOWN == [], SHOWN)
    check("nothing called a Win32 show, activate, message or capture function through ctypes.windll",
          WIN32_CALLS == [], WIN32_CALLS)
    check("no native drag ran", DRAGS == [], DRAGS)


if None in (Chrome, HudFrame, ConfirmDialog, TextField):
    check("(precondition) wxhud has Chrome, HudFrame, ConfirmDialog and TextField", False,
          (Chrome, HudFrame, ConfirmDialog, TextField))
else:
    section("179 hiding commits once", show_and_hide)
    section("180 title row fits", title_row_fits)
    section("180 dialog title", dialog_title)
    section("181 dialog at 1.5", dialog_scaled)
    section("181 frame at 1.5", frame_scaled)
    section("182 dialog placement", dialog_placement)
    section("183 Escape anywhere", escape_anywhere)
    section("184 answer latch", latch)
    section("185 size bound", size_bound)
    section("186 title padding", dot_padding)
    section("187 row repaint", row_repaint)
section("nothing shown", nothing_shown)

for _ in range(8):  # a check that failed may have left a wx capture behind
    if wx.Window.GetCapture() is None:
        break
    wx.Window.GetCapture().ReleaseMouse()
for top in reversed(TOPS):  # the dialogs before the frames they were built over
    if top:
        top.Destroy()
for cls, name, own in reversed(_GUARDED):
    if own is None:
        delattr(cls, name)
    else:
        setattr(cls, name, own)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
