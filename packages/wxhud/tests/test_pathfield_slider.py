r"""Acceptance tests for wxhud plan 2, task 3: PathField and Slider
(review item 130).

Written by the reviewer before the code: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong). The plan's task 3 Interfaces block is
binding: docs/superpowers/plans/2026-12-20-wxhud-input-window.md. No check
ever opens a folder dialog: every PathField here gets a fake `choose`.

Rules these checks pin:
- PathField(text, on_commit, choose, title="Choose a folder",
  placeholder=""), exported from wxhud and defined in wxhud.pathfield: a
  Row of a TextField (flex, the `field` attribute) and an
  IconButton("open-folder", kind="normal") at its right end (the `button`
  attribute); set_text(text) is silent. The button calls
  choose(current_text) with the field's text as it is at that moment; a
  non-empty answer goes into the field and commits it (one on_commit, and
  only when it differs: the answer becomes the field's committed value, so
  Enter afterwards commits nothing); None and "" change nothing. Typing
  and Enter commit through the field's own rules; the placeholder reaches
  the field.
- Slider(value=0.0, on_commit=None, on_drag=None, step=0.01), exported
  from wxhud and defined in wxhud.slider: focusable, natural size
  (120, row_h), `value` a float in 0..1 (NaN gives 0, anything else is
  clamped, in the constructor and in set_value), `held` False at rest.
- A press anywhere on it holds it and moves the value to the pointer (a
  track click) with no commit; moves while held follow the pointer, past
  either end too (clamped), and call on_drag(value); the release calls
  on_commit(value) once, with the value the last press or move gave: the
  release's own position does not move it (the real window turns a lost
  OS capture into an "up" at (-1, -1)). A capture the surface drops while
  held (the slider hidden with its tab, disabled, removed) ends the hold
  and commits once; a later stray "up" commits nothing. While held,
  set_value changes nothing; after the release it works again. set_value
  never calls back. A move without a press changes nothing.
- Keys while focused: Left / Right -/+ step, PageDown / PageUp -/+ 0.1,
  Home 0, End 1; each commits the new value at once, is taken (on_key
  says True, so it stops bubbling to the parents) and clamps at 0 and 1.
  A disabled slider takes no press and no key; set_value still moves it
  (the app resets the time bar while it is disabled).
- Look (the mockup's `.track`): a 4 px track in the Bar's track colour
  (DIM at a quarter over the background) across the inner width, the CYAN
  fill from the track's start up to the value, a crisp 3 x 12 TEXT marker
  (on whole pixels, so all 36 of its pixels are TEXT) at the value's x,
  straddling the track, a 1 px CYAN focus ring inside the rect
  only while focused; nothing is drawn outside the rect (a repaint of the
  slider's own rect must cover all it draws), the marker at 0 and at 1
  included. set_value repaints the slider's rect.

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_pathfield_slider.py
"""

import contextlib
import importlib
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


def section(title, body):
    """Run one group of checks; an exception is one FAIL line, never a crash."""
    try:
        body()
    except Exception as error:  # noqa: BLE001 - reported as a failure
        frames = [frame for frame in traceback.extract_tb(error.__traceback__)]
        here = [frame.lineno for frame in frames if Path(frame.filename).name == Path(__file__).name]
        where = f"test line {here[-1]}" if here else ""
        last = frames[-1] if frames else None
        origin = f"{Path(last.filename).name}:{last.lineno}" if last is not None else ""
        check(f"{title}: runs without raising", False,
              f"{type(error).__name__}: {error} ({where}, raised at {origin})")


import wxhud  # noqa: E402
from wxhud import painter as painter_module  # noqa: E402
from wxhud.events import KeyEvent, MouseEvent  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import ensure_app, paint  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402

ensure_app()
MP = measuring_painter()

PathField = getattr(wxhud, "PathField", None)
Slider = getattr(wxhud, "Slider", None)
TextField = getattr(wxhud, "TextField", None)
IconButton = getattr(wxhud, "IconButton", None)

SLATE = tuple(round(T.dim[i] * 0.25 + T.background[i] * 0.75) for i in range(3))  # the Bar's track


# -- scaffolding ----------------------------------------------------------------------------------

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


class KeyLog(Board):
    """A Board that logs every key reaching it (a parent such as Tabs)."""

    def __init__(self, *spots):
        super().__init__(*spots)
        self.keys = []

    def on_key(self, event):
        self.keys.append(event.key)
        return False


def surface_for(root, size):
    surface = Surface(root)
    surface.resize(*size)
    return surface


def move(surface, x, y):
    surface.dispatch_mouse(MouseEvent("move", float(x), float(y)))


def down(surface, x, y):
    move(surface, x, y)
    surface.dispatch_mouse(MouseEvent("down", float(x), float(y)))


def up(surface, x, y):
    surface.dispatch_mouse(MouseEvent("up", float(x), float(y)))


def click(surface, x, y):
    down(surface, x, y)
    up(surface, x, y)


def key(surface, name, *mods):
    surface.dispatch_key(KeyEvent(name, frozenset(mods)))


def type_chars(surface, text):
    for char in text:
        surface.dispatch_key(KeyEvent("char", char=char))


def centre(widget):
    x, y, w, h = widget.rect
    return (x + w / 2, y + h / 2)


class Image:
    """Fast RGB reads of one bitmap."""

    def __init__(self, bmp):
        image = bmp.ConvertToImage()
        self.w, self.h = image.GetWidth(), image.GetHeight()
        self.data = bytes(image.GetData())

    def rgb(self, x, y):
        i = (y * self.w + x) * 3
        return (self.data[i], self.data[i + 1], self.data[i + 2])

    def near(self, x, y, colour, tol):
        rgb = self.rgb(x, y)
        return all(abs(rgb[i] - colour[i]) <= tol for i in range(3))

    def ink_outside(self, rect):
        """Pixels outside `rect` that are not the theme background."""
        x0, y0, w, h = (int(v) for v in rect)
        total = 0
        for y in range(self.h):
            for x in range(self.w):
                if x0 <= x < x0 + w and y0 <= y < y0 + h:
                    continue
                if self.rgb(x, y) != T.background:
                    total += 1
        return total


@contextlib.contextmanager
def recording_text():
    """Record the string of every Painter.text call."""
    calls = []
    original = painter_module.Painter.text

    def text(self, x, y, s, *args, **kwargs):
        calls.append(s)
        return original(self, x, y, s, *args, **kwargs)

    painter_module.Painter.text = text
    try:
        yield calls
    finally:
        painter_module.Painter.text = original


def close(a, b, tol=1e-9):
    try:
        return abs(float(a) - float(b)) <= tol
    except (TypeError, ValueError):
        return False


# =================================================================================================
# 1. Exports and interfaces
# =================================================================================================

def interfaces():
    for name, cls, module in (("PathField", PathField, "wxhud.pathfield"), ("Slider", Slider, "wxhud.slider")):
        check(f"wxhud exports {name}", cls is not None)
        try:
            defined = getattr(importlib.import_module(module), name, None)
        except ImportError as error:
            defined = None
            check(f"{module} exists", False, error)
        check(f"... defined in {module}", cls is not None and defined is cls)
    if PathField is not None:
        parameters = inspect.signature(PathField).parameters
        names = list(parameters)
        check("PathField(text, on_commit, choose, title, placeholder)",
              names[:5] == ["text", "on_commit", "choose", "title", "placeholder"], names)
        defaults = [parameters[n].default for n in names[:5]]
        check("... with the defaults '', None, None, 'Choose a folder', ''",
              defaults == ["", None, None, "Choose a folder", ""], defaults)
    if Slider is not None:
        parameters = inspect.signature(Slider).parameters
        names = list(parameters)
        check("Slider(value, on_commit, on_drag, step)", names[:4] == ["value", "on_commit", "on_drag", "step"], names)
        defaults = [parameters[n].default for n in names[:4]]
        check("... with the defaults 0.0, None, None, 0.01", defaults == [0.0, None, None, 0.01], defaults)


section("interfaces", interfaces)


# =================================================================================================
# 2. PathField
# =================================================================================================

class FakeChooser:
    """Records each `choose(current)` call and returns the scripted answer."""

    def __init__(self, answer=None):
        self.answer = answer
        self.calls = []

    def __call__(self, current):
        self.calls.append(current)
        return self.answer


def path_scene(text="", answer=None, placeholder=""):
    commits = []
    chooser = FakeChooser(answer)
    field = PathField(text, commits.append, chooser, "Pick the captures folder", placeholder)
    surface = surface_for(Board((field, 10, 10, 300, T.row_h)), (320, 42))
    return field, surface, chooser, commits


def pathfield_structure():
    pf = PathField("C:\\Games", None, FakeChooser())
    PathField()  # the default chooser is never run here: built, never clicked
    field, button = getattr(pf, "field", None), getattr(pf, "button", None)
    check("PathField has `field` and `button` attributes", field is not None and button is not None)
    if field is None or button is None:
        return
    check("... the field is a TextField holding the text",
          TextField is not None and isinstance(field, TextField) and getattr(field, "text", None) == "C:\\Games",
          (type(field).__name__, getattr(field, "text", None)))
    check("... the button is IconButton('open-folder', kind='normal')",
          IconButton is not None and isinstance(button, IconButton)
          and getattr(button, "icon", None) == "open-folder" and getattr(button, "kind", None) == "normal",
          (type(button).__name__, getattr(button, "icon", None), getattr(button, "kind", None)))
    check("... and the field is flexible", getattr(field, "flex", 0) > 0, getattr(field, "flex", None))
    check("... both live under the PathField",
          field.parent is not None and button.parent is not None
          and _under(field, pf) and _under(button, pf))
    check("its natural height is row_h", pf.measure(MP, 1e9)[1] == T.row_h, pf.measure(MP, 1e9))
    surface_for(Board((pf, 10, 10, 300, T.row_h)), (320, 42))
    fx, _fy, fw, _fh = field.rect
    bx, _by, bw, _bh = button.rect
    check("laid out at 300 px: the field starts at its left edge and takes the rest",
          abs(fx - 10) <= 1 and fw > 300 - bw - 20 and fx + fw <= bx, (field.rect, button.rect))
    check("... and the button sits at its right end", abs(bx + bw - 310) <= 1, button.rect)


def _under(widget, ancestor):
    node = widget.parent
    while node is not None:
        if node is ancestor:
            return True
        node = node.parent
    return False


def pathfield_choose():
    pf, surface, chooser, commits = path_scene("C:\\Games", "D:\\Captures")
    pf.set_text("E:\\Old")
    check("set_text puts the text in the field silently", pf.field.text == "E:\\Old" and commits == [],
          (pf.field.text, commits))
    click(surface, *centre(pf.button))
    check("the button calls choose(current_text) once", chooser.calls == ["E:\\Old"], chooser.calls)
    check("a returned path lands in the field", pf.field.text == "D:\\Captures", pf.field.text)
    check("... and commits once", commits == ["D:\\Captures"], commits)
    surface.focus(pf.field)
    key(surface, "enter")
    surface.focus(None)
    check("the chosen path is the field's committed value: Enter and a blur afterwards commit nothing",
          commits == ["D:\\Captures"], commits)

    key_calls = len(chooser.calls)
    surface.focus(pf.button)
    key(surface, "space")
    check("Space on the focused button asks too", len(chooser.calls) == key_calls + 1, chooser.calls)
    check("... and the same path again commits nothing", commits == ["D:\\Captures"] and pf.field.text == "D:\\Captures",
          (commits, pf.field.text))

    for answer in (None, ""):
        pf, surface, chooser, commits = path_scene("C:\\Games", answer)
        click(surface, *centre(pf.button))
        check(f"choose returning {answer!r} changes nothing",
              chooser.calls == ["C:\\Games"] and pf.field.text == "C:\\Games" and commits == [],
              (chooser.calls, pf.field.text, commits))

    pf, surface, chooser, commits = path_scene("C:\\Games", "C:\\Games")
    click(surface, *centre(pf.button))
    check("choose returning the current path commits nothing",
          pf.field.text == "C:\\Games" and commits == [], (pf.field.text, commits))

    pf, surface, chooser, commits = path_scene("", None)
    click(surface, *centre(pf.field))
    type_chars(surface, "F:\\x")
    click(surface, *centre(pf.button))
    check("the button passes the text as typed (the field commits it as it loses the focus)",
          chooser.calls == ["F:\\x"] and commits == ["F:\\x"] and pf.field.text == "F:\\x",
          (chooser.calls, commits, pf.field.text))

    pf, surface, chooser, commits = path_scene("", "Z:\\never")
    click(surface, *centre(pf.field))
    check("a click on the field never calls choose", chooser.calls == [], chooser.calls)


def pathfield_typing():
    pf, surface, chooser, commits = path_scene("", None)
    click(surface, *centre(pf.field))
    type_chars(surface, "E:\\caps")
    check("typing goes into the field", pf.field.text == "E:\\caps", pf.field.text)
    check("... with no commit yet", commits == [], commits)
    key(surface, "enter")
    check("Enter commits the typed path once", commits == ["E:\\caps"], commits)
    surface.focus(None)
    check("... and the blur after it does not commit again", commits == ["E:\\caps"], commits)
    check("typing never calls choose", chooser.calls == [], chooser.calls)

    pf, surface, chooser, commits = path_scene("", None, placeholder="Not installed")
    with recording_text() as drawn:
        paint(surface)
    check("the placeholder reaches the field: drawn while empty and unfocused", "Not installed" in drawn, drawn)


if PathField is not None:
    section("PathField structure", pathfield_structure)
    section("PathField choose", pathfield_choose)
    section("PathField typing", pathfield_typing)


# =================================================================================================
# 3. Slider: values and interfaces
# =================================================================================================

SX, SY, SW, SH = 20, 10, 240, T.row_h
SCENE = (SW + 2 * SX, SH + 2 * SY)


def slider_scene(value=0.0, step=None, parent=None):
    commits, drags = [], []
    kwargs = {} if step is None else {"step": step}
    slider = Slider(value, commits.append, drags.append, **kwargs)
    root = (parent or Board)((slider, SX, SY, SW, SH))
    surface = surface_for(root, SCENE)
    return slider, surface, commits, drags, root


def slider_values():
    s = Slider()
    check("a Slider is focusable", getattr(Slider, "focusable", False) is True)
    check("its natural size is (120, row_h)", tuple(s.measure(MP, 1e9)) == (120, T.row_h), s.measure(MP, 1e9))
    check("held is False at rest", getattr(s, "held", None) is False, getattr(s, "held", None))
    check("value starts at the given value, a float", isinstance(Slider(0.3).value, float) and close(Slider(0.3).value, 0.3),
          Slider(0.3).value)
    check("NaN gives 0", Slider(float("nan")).value == 0.0, Slider(float("nan")).value)
    check("the constructor clamps to 0..1", (Slider(1.7).value, Slider(-0.2).value) == (1.0, 0.0),
          (Slider(1.7).value, Slider(-0.2).value))
    commits, drags = [], []
    s = Slider(0.5, commits.append, drags.append)
    s.set_value(0.25)
    check("set_value at rest moves it", close(s.value, 0.25), s.value)
    s.set_value(float("nan"))
    check("set_value(NaN) gives 0", s.value == 0.0, s.value)
    s.set_value(3)
    high = s.value
    s.set_value(-1)
    check("set_value clamps to 0..1", (high, s.value) == (1.0, 0.0), (high, s.value))
    check("set_value never calls back", commits == [] and drags == [], (commits, drags))

    slider, surface, _commits, _drags, _root = slider_scene(0.2)
    paint(surface)
    surface.dirty = None
    slider.set_value(0.8)
    dirty = surface.dirty
    check("set_value repaints the slider's rect",
          dirty is not None and dirty[0] <= SX and dirty[1] <= SY
          and dirty[0] + dirty[2] >= SX + SW and dirty[1] + dirty[3] >= SY + SH, dirty)


if Slider is not None:
    section("Slider values", slider_values)


# =================================================================================================
# 4. Slider look: the track, the fill, the marker, the ring
# =================================================================================================

TRACK = None  # (left, span, row): found on the drawing, used by the mouse checks


def find_track():
    """The track on a value-0.5 drawing: its rows are the ones holding the
    slate colour; its left end is the first CYAN pixel of the middle track
    row, its right end the last slate one."""
    slider, surface, _c, _d, _r = slider_scene(0.5)
    image = Image(paint(surface))
    rows = [y for y in range(SY, SY + SH)
            if sum(image.near(x, y, SLATE, 8) for x in range(SX, SX + SW)) >= 20]
    if not rows:
        return None
    row = rows[len(rows) // 2]
    cyan = [x for x in range(SX, SX + SW) if image.near(x, row, T.cyan, 24)]
    slate = [x for x in range(SX, SX + SW) if image.near(x, row, SLATE, 8)]
    if not cyan or not slate:
        return None
    return (cyan[0], slate[-1] + 1 - cyan[0], row)


def marker_box(image):
    """The bounding box (x0, y0, x1, y1), inclusive, of TEXT pixels in the rect."""
    points = [(x, y) for y in range(SY, SY + SH) for x in range(SX, SX + SW) if image.near(x, y, T.text, 24)]
    if not points:
        return None
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return (min(xs), min(ys), max(xs), max(ys))


def slider_look():
    global TRACK
    TRACK = find_track()
    check("the track is drawn: slate rows with a CYAN fill from the left", TRACK is not None)
    if TRACK is None:
        return
    left, span, row = TRACK
    check("the track lies inside the rect across its inner width (at least 85 % of it)",
          left >= SX and left + span <= SX + SW and span >= 0.85 * SW, (left, span, SX, SW))

    for value in (0.0, 0.3, 0.5, 1.0):
        slider, surface, _c, _d, _r = slider_scene(value)
        image = Image(paint(surface))
        vx = left + value * span
        tag = f"at {value}"
        box = marker_box(image)
        check(f"[{tag}] a TEXT marker is drawn", box is not None)
        if box is None:
            continue
        x0, y0, x1, y1 = box
        solid = sum(image.near(x, y, T.text, 24) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1))
        check(f"[{tag}] the marker is a crisp 3 x 12 block of TEXT (whole pixels)",
              (x1 - x0 + 1, y1 - y0 + 1, solid) == (3, 12, 36), (x1 - x0 + 1, y1 - y0 + 1, solid))
        check(f"[{tag}] the marker sits at the value's x", abs((x0 + x1 + 1) / 2 - vx) <= 2.5,
              ((x0 + x1 + 1) / 2, vx))
        check(f"[{tag}] the marker straddles the track", y0 < row < y1, (y0, y1, row))
        lo, hi = int(vx) - 5, int(vx) + 6
        filled = [x for x in range(left, left + span) if not lo <= x < hi]
        before = [x for x in filled if x < vx]
        after = [x for x in filled if x > vx]
        check(f"[{tag}] the track row is CYAN up to the value",
              all(image.near(x, row, T.cyan, 24) for x in before), [x for x in before if not image.near(x, row, T.cyan, 24)][:5])
        check(f"[{tag}] ... and slate after it",
              all(image.near(x, row, SLATE, 8) for x in after), [x for x in after if not image.near(x, row, SLATE, 8)][:5])
        check(f"[{tag}] nothing is drawn outside the rect", image.ink_outside((SX, SY, SW, SH)) == 0,
              image.ink_outside((SX, SY, SW, SH)))

    slider, surface, _c, _d, _r = slider_scene(0.2)
    image = Image(paint(surface))
    column = int(left + 0.7 * span)
    tall = [y for y in range(SY, SY + SH) if image.near(column, y, SLATE, 8)]
    check("the track is 4 px tall", len(tall) == 4 and tall[-1] - tall[0] == 3, tall)

    middle = SX + SW // 2
    for focused in (False, True):
        slider, surface, _c, _d, _r = slider_scene(0.0)
        if focused:
            surface.focus(slider)
        image = Image(paint(surface))
        rows = [y for y in range(SY, SY + SH) if image.near(middle, y, T.cyan, 24)]
        side_row = SY + 3
        left_side = [x for x in range(SX, SX + 3) if image.near(x, side_row, T.cyan, 24)]
        right_side = [x for x in range(SX + SW - 3, SX + SW) if image.near(x, side_row, T.cyan, 24)]
        if focused:
            check("focused: a 1 px CYAN ring, its top and bottom lines inside the rect's outer 3 px",
                  len(rows) == 2 and rows[0] < SY + 3 and rows[1] >= SY + SH - 3, rows)
            check("... and its sides too", len(left_side) == 1 and len(right_side) == 1, (left_side, right_side))
            check("... with nothing outside the rect", image.ink_outside((SX, SY, SW, SH)) == 0,
                  image.ink_outside((SX, SY, SW, SH)))
        else:
            check("unfocused: no CYAN ring", rows == [] and left_side == [] and right_side == [],
                  (rows, left_side, right_side))


if Slider is not None:
    section("Slider look", slider_look)


# =================================================================================================
# 5. Slider mouse: hold, drag, release, capture loss, set_value while held
# =================================================================================================

def at(value):
    left, span, _row = TRACK
    return left + value * span


def slider_mouse():
    if TRACK is None:
        check("the mouse checks need the drawn track", False)
        return
    _left, span, _row = TRACK
    tol = 2.0 / span  # two pixels
    my = SY + SH / 2

    slider, surface, commits, drags, _root = slider_scene(0.9)
    move(surface, at(0.1), my)
    move(surface, at(0.6), my)
    check("moves without a press change nothing", close(slider.value, 0.9) and drags == [] and commits == [],
          (slider.value, drags, commits))

    down(surface, at(0.25), my)
    check("a press at 25 % of the track moves the value there", close(slider.value, 0.25, tol), slider.value)
    check("... holds it", slider.held is True)
    check("... focuses it", surface.focused is slider)
    check("... and commits nothing yet", commits == [], commits)
    before = len(drags)
    move(surface, at(0.5), my)
    move(surface, at(0.75), my)
    check("moves while held follow the pointer", close(slider.value, 0.75, tol), slider.value)
    check("... and call on_drag with the value", len(drags) >= before + 1 and close(drags[-1], 0.75, tol)
          and close(drags[-1], slider.value), drags)
    check("... without committing", commits == [], commits)
    up(surface, at(0.75), my)
    check("the release commits the value once", len(commits) == 1 and close(commits[0], 0.75, tol), commits)
    check("... and ends the hold", slider.held is False)
    move(surface, at(0.2), my)
    check("a move after the release changes nothing", close(slider.value, commits[0]) and len(commits) == 1,
          (slider.value, commits))

    slider, surface, commits, drags, _root = slider_scene(0.9)
    click(surface, at(0.4), my)
    check("a track click commits the clicked value once", len(commits) == 1 and close(commits[0], 0.4, tol), commits)

    slider, surface, commits, drags, _root = slider_scene(0.5)
    down(surface, at(0.5), my)
    move(surface, SX + SW + 40, SY + SH + 30)
    check("a drag past the right end and below gives exactly 1", slider.value == 1.0 and drags and drags[-1] == 1.0,
          (slider.value, drags[-1:]))
    up(surface, SX + SW + 40, SY + SH + 30)
    check("... and the release outside commits 1 once", commits == [1.0], commits)
    down(surface, at(0.5), my)
    move(surface, SX - 15, SY - 8)
    up(surface, SX - 15, SY - 8)
    check("a drag past the left end commits exactly 0", commits == [1.0, 0.0], commits)

    slider, surface, commits, drags, _root = slider_scene(0.9)
    down(surface, at(0.3), my)
    move(surface, at(0.6), my)
    up(surface, -1, -1)  # what SurfaceWindow sends when the OS takes the capture away
    check("an 'up' at (-1, -1) commits where the slider was held, not where the 'up' is",
          len(commits) == 1 and close(commits[0], 0.6, tol) and close(slider.value, 0.6, tol), (commits, slider.value))


def slider_held_set_value():
    if TRACK is None:
        return
    _left, span, _row = TRACK
    tol = 2.0 / span
    my = SY + SH / 2
    slider, surface, commits, drags, _root = slider_scene(0.9)
    down(surface, at(0.25), my)
    slider.set_value(0.1)
    check("set_value while held changes nothing", close(slider.value, 0.25, tol) and slider.held is True,
          (slider.value, slider.held))
    move(surface, at(0.5), my)
    slider.set_value(0.9)
    check("... a move still follows the pointer and a second set_value is ignored too",
          close(slider.value, 0.5, tol), slider.value)
    image = Image(paint(surface))
    box = marker_box(image)
    check("... and the marker stays under the pointer",
          box is not None and abs((box[0] + box[2] + 1) / 2 - at(0.5)) <= 2.5, (box, at(0.5)))
    up(surface, at(0.5), my)
    check("the release commits the held value, not a set_value one", len(commits) == 1 and close(commits[0], 0.5, tol),
          commits)
    slider.set_value(0.1)
    check("after the release set_value works again", close(slider.value, 0.1), slider.value)
    check("... silently", len(commits) == 1, commits)


def slider_capture_lost():
    if TRACK is None:
        return
    _left, span, _row = TRACK
    tol = 2.0 / span
    my = SY + SH / 2

    commits, drags = [], []
    slider = Slider(0.9, commits.append, drags.append)
    holder = Board((slider, SX, SY, SW, SH))
    surface = surface_for(Board((holder, 0, 0, SCENE[0], SCENE[1])), SCENE)
    down(surface, at(0.4), my)
    move(surface, at(0.6), my)
    holder.set_visible(False)  # a tab switch hides it mid-drag
    check("a capture lost while held (its page hidden) ends the hold", slider.held is False and surface.captured is None,
          (slider.held, surface.captured))
    check("... and commits the held value once", len(commits) == 1 and close(commits[0], 0.6, tol), commits)
    holder.set_visible(True)
    up(surface, at(0.6), my)
    check("... and a stray 'up' afterwards commits nothing", len(commits) == 1, commits)

    slider, surface, commits, drags, _root = slider_scene(0.9)
    down(surface, at(0.3), my)
    move(surface, at(0.45), my)
    slider.set_enabled(False)
    check("disabling it while held ends the hold and commits once",
          slider.held is False and len(commits) == 1 and close(commits[0], 0.45, tol), (slider.held, commits))
    slider.set_enabled(True)
    up(surface, at(0.45), my)
    move(surface, at(0.7), my)
    check("... and the 'up' over it afterwards commits nothing, a move moves nothing",
          len(commits) == 1 and close(slider.value, 0.45, tol), (commits, slider.value))

    slider, surface, commits, drags, root = slider_scene(0.9)
    down(surface, at(0.2), my)
    root.remove(slider)
    check("removing it while held ends the hold and commits once",
          slider.held is False and len(commits) == 1 and close(commits[0], 0.2, tol), (slider.held, commits))


if Slider is not None:
    section("Slider mouse", slider_mouse)
    section("Slider set_value while held", slider_held_set_value)
    section("Slider capture lost", slider_capture_lost)


# =================================================================================================
# 6. Slider keys and the disabled slider
# =================================================================================================

def slider_keys():
    slider, surface, commits, drags, root = slider_scene(0.5, parent=KeyLog)
    surface.focus(slider)
    check("the slider takes the focus", surface.focused is slider)
    expected = []
    for name, value in (("right", 0.51), ("left", 0.50), ("pageup", 0.60), ("pagedown", 0.50),
                        ("end", 1.0), ("home", 0.0)):
        key(surface, name)
        expected.append(value)
        check(f"{name}: the value becomes {value}", close(slider.value, value), slider.value)
    check("each key commits its new value at once",
          len(commits) == len(expected) and all(close(a, b) for a, b in zip(commits, expected)), commits)
    check("the keys are taken: none bubbles to the parent", root.keys == [], root.keys)

    key(surface, "left")
    key(surface, "pagedown")
    check("Left and PageDown at 0 stay at exactly 0", slider.value == 0.0, slider.value)
    key(surface, "end")
    key(surface, "right")
    key(surface, "pageup")
    check("Right and PageUp at 1 stay at exactly 1", slider.value == 1.0, slider.value)

    slider, surface, commits, drags, root = slider_scene(0.05)
    surface.focus(slider)
    key(surface, "pagedown")
    check("PageDown from 0.05 clamps to 0 and commits 0", slider.value == 0.0 and commits == [0.0], (slider.value, commits))
    slider.set_value(0.95)
    key(surface, "pageup")
    check("PageUp from 0.95 clamps to 1 and commits 1", slider.value == 1.0 and commits == [0.0, 1.0],
          (slider.value, commits))

    slider, surface, commits, drags, root = slider_scene(0.5, step=0.05)
    surface.focus(slider)
    key(surface, "right")
    key(surface, "right")
    key(surface, "left")
    check("Left / Right move by the given step", close(slider.value, 0.55) and len(commits) == 3, (slider.value, commits))


def slider_disabled():
    if TRACK is None:
        return
    my = SY + SH / 2
    slider, surface, commits, drags, root = slider_scene(0.5, parent=KeyLog)
    surface.focus(slider)
    slider.set_enabled(False)
    click(surface, at(0.2), my)
    down(surface, at(0.8), my)
    move(surface, at(0.9), my)
    up(surface, at(0.9), my)
    for name in ("right", "left", "pageup", "pagedown", "home", "end"):
        key(surface, name)
    check("a disabled slider takes no press, no drag and no key",
          close(slider.value, 0.5) and slider.held is False and commits == [] and drags == [],
          (slider.value, slider.held, commits, drags))
    slider.set_value(0.7)
    check("... while set_value still moves it", close(slider.value, 0.7), slider.value)
    slider.set_enabled(True)
    surface.focus(slider)
    key(surface, "home")
    check("enabled again it takes keys", slider.value == 0.0 and commits == [0.0], (slider.value, commits))


if Slider is not None:
    section("Slider keys", slider_keys)
    section("Slider disabled", slider_disabled)


print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
