r"""Acceptance tests for the simple wxhud widgets — plan
docs/superpowers/plans/2026-12-19-wxhud-core.md, task 4.

Written by the reviewer before the code: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong).

Rules these checks pin, beyond the plan's list:
- Sizes are yours: every widget is laid out here at its own natural size
  (`measure`) unless a check gives it a rect. The approved mockups
  (docs/superpowers/specs/assets/2026-12-19-piece2/) give the look: a 30 x 14
  toggle pill, CYAN with a dark knob on the right when on, slate with a DIM
  knob on the left when off; an 8 px status dot; a 40 x 6 bar on a dark
  track; buttons with a 1 px CYAN border and bold CYAN text (danger: RED;
  primary: filled CYAN); segments inside a CYAN border, the selected one
  tinted with CYAN text, the others DIM.
- Colours come from the painter's theme while painting (`painter.theme`):
  a theme with another CYAN draws that colour, never DEFAULT_THEME's.
- Every change of look invalidates the widget's own rect: hover, press,
  focus, value, text, state and enabled.
- A disabled widget draws its colours at half alpha (no full-strength
  colour is left), shows no hover look, is skipped by Tab and never calls
  back.
- Focused widgets draw a 1 px CYAN focus ring inside their rect: no widget
  ever draws a pixel outside its rect. Mind how wx strokes: a fill
  `rect(x, y, w, h)` covers pixels x..x+w-1, but a 1 px stroke of the same
  rect covers x..x+w (wx shifts odd-width lines by half a pixel). To keep a
  border inside [x, x+w), stroke `rect(x, y, w - 1, h - 1)` on whole
  pixels, rounding fractional edges first (natural widths come from text).
- Text too long for its room is drawn as `painter.fit(...)`: it ends in "…".
- `set_value`, `set_index`, `set_state`, `set_text`, `show` and `hide`
  never call back.
- `Toggle.value`, `Segmented.index`, `Bar.value` and `StatusDot.state` can
  be read.

Rules added by the review of task 4 (section 10, items 90-93):
- The constructors are the plan's, names and order: `Label(text, size,
  color, weight, upper, align)`, `Button(text, on_click, kind)`,
  `Toggle(value, on_change)`, `Segmented(options, index, on_change)`; a
  StatusDot starts "off" (item 90).
- The off toggle pill and the bar's empty track are slate, clearly lighter
  than the window (the mockups' #2a3a48 and #1c2a36); the Segmented has one
  border around the whole control and tints the selected segment with CYAN
  at 20 %; a primary Button has a hover look too (item 91).
- At its natural size a Segmented shows every option in full (item 92).
- A Bar given None draws empty; a disabled widget with an RGBA colour still
  paints (item 93).
- A disabled Segmented halves its tint and its border like every other
  colour (item 94).
- A Toggle or a StatusDot laid out in a rect larger than its own size keeps
  its size at the start of that rect: a Section or a stretch Column gives
  every child the row's width (section 11, item 97).

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_widgets.py
"""

import contextlib
import dataclasses
import inspect
import math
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


import wxhud  # noqa: E402
from wxhud import painter as painter_module  # noqa: E402
from wxhud import widgets  # noqa: E402
from wxhud.events import MouseEvent  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, count, differs, ensure_app, move, paint, pixel, press, render  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Bar, Button, Label, Note, Segmented, StatusDot, Toggle  # noqa: E402

ensure_app()
MP = measuring_painter()


class Board(Widget):
    """Places each (widget, x, y) at its natural size, or (widget, x, y, w, h) at that rect."""

    def __init__(self, *spots):
        super().__init__()
        self.spots = spots
        for spot in spots:
            self.add(spot[0])

    def layout(self, x, y, w, h):
        self.rect = (x, y, w, h)
        for spot in self.spots:
            widget, sx, sy = spot[:3]
            size = spot[3:] if len(spot) == 5 else widget.measure(MP, w)
            widget.layout(sx, sy, *size)


def board(*spots, size=(300, 100)):
    surface = Surface(Board(*spots))
    surface.resize(*size)
    return surface


def centre(widget):
    x, y, w, h = widget.rect
    return x + w / 2, y + h / 2


def bounds(rect):
    """The whole pixels a rect touches."""
    x, y, w, h = rect
    left, top = math.floor(x), math.floor(y)
    return left, top, math.ceil(x + w) - left, math.ceil(y + h) - top


def blank(bmp, rect):
    left, top, w, h = bounds(rect)
    return count(bmp, (left, top, w, h), T.background, tol=0) == w * h


def clean_around(bmp, rect, margin=4):
    """Whether every pixel within `margin` px outside `rect` is still background."""
    left, top, w, h = bounds(rect)
    band = [(left - margin, top - margin, w + 2 * margin, margin), (left - margin, top + h, w + 2 * margin, margin),
            (left - margin, top, margin, h), (left + w, top, margin, h)]
    return all(count(bmp, part, T.background, tol=0) == part[2] * part[3] for part in band)


def covers(area, rect):
    """Whether the dirty `area` (None: nothing is dirty) covers all of `rect`."""
    if area is None:
        return False
    ax, ay, aw, ah = area
    x, y, w, h = rect
    return ax <= x and ay <= y and ax + aw >= x + w and ay + ah >= y + h


def close(colour, expected, tol=24):
    return all(abs(a - b) <= tol for a, b in zip(colour, expected))


def strongest(bmp, rect):
    """The pixel of `rect` farthest from the background."""
    image = bmp.ConvertToImage()
    left, top, w, h = bounds(rect)
    best, best_distance = T.background, -1
    for py in range(top, top + h):
        for px in range(left, left + w):
            colour = (image.GetRed(px, py), image.GetGreen(px, py), image.GetBlue(px, py))
            distance = sum(abs(a - b) for a, b in zip(colour, T.background))
            if distance > best_distance:
                best, best_distance = colour, distance
    return best


@contextlib.contextmanager
def recording_text():
    """Record (string, size, weight) of every Painter.text call."""
    calls = []
    original = painter_module.Painter.text

    def text(self, x, y, s, size, color, weight=400, align="l"):
        calls.append((s, size, weight))
        return original(self, x, y, s, size, color, weight, align)

    painter_module.Painter.text = text
    try:
        yield calls
    finally:
        painter_module.Painter.text = original


# 1. the package exports the widgets ----------------------------------------------------------
names = ("Label", "Note", "StatusDot", "Bar", "Button", "Toggle", "Segmented")
missing = [name for name in names if getattr(wxhud, name, None) is not getattr(widgets, name)]
check("the package exports the seven widgets", missing == [], missing)

# 2. natural sizes -----------------------------------------------------------------------------
pairs = {
    "Label": (Label("OK"), Label("A much longer label")),
    "Note": (Note("OK"), Note("Saved and applied at once")),
    "Button": (Button("OK"), Button("Delete this capture")),
    "Segmented": (Segmented(["A", "B"]), Segmented(["ALPHA", "BRAVO"])),
}
for name, (short, longer) in pairs.items():
    small, large = short.measure(MP, 1000), longer.measure(MP, 1000)
    check(f"{name}: the natural width grows with its text, the height does not",
          large[0] > small[0] > 0 and large[1] == small[1] > 0, (small, large))
for widget in (StatusDot("ok"), Bar(0.5), Toggle()):
    size = widget.measure(MP, 1000)
    check(f"{type(widget).__name__} has a natural size", size[0] > 0 and size[1] > 0, size)

# 3. Label ---------------------------------------------------------------------------------------
label = Label("A label far too long for fifty pixels")
surface = board((label, 20, 20, 50, 20), size=(200, 60))
with recording_text() as calls:
    bmp = paint(surface)
check("a Label too long for its rect draws painter.fit(...): the text ends in an ellipsis",
      len(calls) == 1 and calls[0][0].endswith("…") and MP.text_width(*calls[0]) <= 50, calls)
check("... and draws nothing outside its rect", clean_around(bmp, label.rect))

plain, amber = Label("TEST", weight=700), Label("TEST", weight=700, color=T.amber)
surface = board((plain, 20, 10), (amber, 20, 40), size=(200, 70))
bmp = paint(surface)
check("a Label draws in TEXT by default", close(strongest(bmp, plain.rect), T.text), strongest(bmp, plain.rect))
check("... or in the colour it is given", close(strongest(bmp, amber.rect), T.amber), strongest(bmp, amber.rect))

upper, right = Label("status", upper=True), Label("OK", align="r")
surface = board((upper, 20, 10), (right, 20, 40, 160, 20), size=(200, 70))
with recording_text() as calls:
    bmp = paint(surface)
check("upper=True draws the text in upper case", "STATUS" in [call[0] for call in calls], calls)
x, y, w, h = right.rect
check("align='r' draws the text in the right half of its rect",
      blank(bmp, (x, y, w / 2, h)) and not blank(bmp, (x + w / 2, y, w / 2, h)))

label = Label("ONE")
surface = board((label, 20, 10, 100, 20), size=(200, 40))
paint(surface)
label.set_text("TWO")
check("set_text invalidates the label", covers(surface.dirty, label.rect), surface.dirty)
with recording_text() as calls:
    paint(surface)
check("... and the next paint draws the new text", [call[0] for call in calls] == ["TWO"], calls)

# 4. Note ------------------------------------------------------------------------------------------
note = Note()
surface = board((note, 20, 10, 150, 16), size=(200, 40))
check("an empty Note draws nothing", blank(paint(surface), note.rect))
note.show("TEST SAVED")
check("show() invalidates the note", covers(surface.dirty, note.rect), surface.dirty)
bmp = paint(surface)
check("a shown Note draws GREEN text", close(strongest(bmp, note.rect), T.green, tol=48), strongest(bmp, note.rect))
note.hide()
check("hide() invalidates the note", covers(surface.dirty, note.rect), surface.dirty)
check("a hidden Note draws nothing", blank(paint(surface), note.rect))

# 5. StatusDot --------------------------------------------------------------------------------------
colours = {"ok": T.green, "warn": T.amber, "error": T.red, "busy": T.cyan, "off": T.dim}
dots = [StatusDot(state) for state in colours]
surface = board(*[(dot, 20 + 30 * i, 20) for i, dot in enumerate(dots)], size=(200, 50))
bmp = paint(surface)
for dot, (state, colour) in zip(dots, colours.items()):
    cx, cy = centre(dot)
    check(f"StatusDot('{state}') is drawn in its colour", close(pixel(bmp, int(cx), int(cy)), colour),
          pixel(bmp, int(cx), int(cy)))
dot = dots[0]
dot.set_state("error")
check("set_state invalidates the dot", covers(surface.dirty, dot.rect), surface.dirty)
bmp = paint(surface)
cx, cy = centre(dot)
check("... and it is redrawn in the new colour", close(pixel(bmp, int(cx), int(cy)), T.red))
check("the state can be read", dot.state == "error")

# 6. Bar ---------------------------------------------------------------------------------------------
bars = [Bar(0.5), Bar(float("nan")), Bar(2.0), Bar(-1.0), Bar(0.5, color=T.red)]
surface = board(*[(bar, 20, 10 + 12 * i, 100, 6) for i, bar in enumerate(bars)], size=(200, 80))
bmp = paint(surface)


def filled(image, bar, colour=T.cyan):
    return count(image, bounds(bar.rect), colour)


check("a Bar at 0.5 fills about half of its 100 x 6 px with CYAN", 240 <= filled(bmp, bars[0]) <= 360,
      filled(bmp, bars[0]))
check("a NaN value draws an empty bar", filled(bmp, bars[1]) == 0, filled(bmp, bars[1]))
check("values are clamped: 2.0 fills it, -1.0 leaves it empty",
      filled(bmp, bars[2]) >= 540 and filled(bmp, bars[3]) == 0, (filled(bmp, bars[2]), filled(bmp, bars[3])))
check("a Bar draws in the colour it is given",
      240 <= filled(bmp, bars[4], T.red) <= 360 and filled(bmp, bars[4]) == 0, filled(bmp, bars[4], T.red))
check("the value can be read, clamped", bars[2].value == 1.0 and bars[1].value == 0.0, (bars[2].value, bars[1].value))
bars[0].set_value(0.25)
check("set_value invalidates the bar", covers(surface.dirty, bars[0].rect), surface.dirty)
bmp = paint(surface)
check("... and the new value is drawn", 90 <= filled(bmp, bars[0]) <= 210, filled(bmp, bars[0]))

# 7. Toggle ------------------------------------------------------------------------------------------
changes = []
toggle, other = Toggle(on_change=changes.append), Toggle()
surface = board((toggle, 20, 20), (other, 120, 20), size=(200, 60))
bmp = paint(surface)
check("a Toggle that is off draws no CYAN", count(bmp, bounds(toggle.rect), T.cyan) == 0)
toggle.set_value(True)
check("set_value does not call back", changes == [])
check("changing a Toggle invalidates only its own rect", surface.dirty == toggle.rect, (surface.dirty, toggle.rect))
bmp = paint(surface)
area = toggle.rect[2] * toggle.rect[3]
check("a Toggle that is on draws a CYAN area", count(bmp, bounds(toggle.rect), T.cyan) >= 0.25 * area,
      count(bmp, bounds(toggle.rect), T.cyan))
check("the value can be read", toggle.value is True)
toggle.set_value(False)
click(surface, *centre(toggle))
check("a click flips it and calls back once with the new value", toggle.value is True and changes == [True],
      (toggle.value, changes))
check("... and focuses it", surface.focused is toggle)
press(surface, "space")
check("Space flips the focused toggle and calls back", toggle.value is False and changes == [True, False],
      (toggle.value, changes))

surface.focus(None)
bmp = paint(surface)
check("an unfocused Toggle that is off has no CYAN", count(bmp, bounds(toggle.rect), T.cyan) == 0)
surface.focus(toggle)
check("taking the focus invalidates the toggle", covers(surface.dirty, toggle.rect), surface.dirty)
bmp = paint(surface)
check("a focused Toggle draws a CYAN focus ring", count(bmp, bounds(toggle.rect), T.cyan) > 0)
check("... inside its rect", clean_around(bmp, toggle.rect))

magenta = dataclasses.replace(T, cyan=(255, 0, 255))
on = Toggle(True)
surface = board((on, 20, 20), size=(100, 50))
bmp = render(lambda p: surface.paint(p), (100, 50), theme=magenta)
check("a Toggle draws with the painter's theme: another CYAN shows up as that colour",
      count(bmp, bounds(on.rect), (255, 0, 255)) > 0 and count(bmp, bounds(on.rect), T.cyan) == 0)

changes = []
toggle = Toggle(True, on_change=changes.append)
surface = board((toggle, 20, 20), size=(100, 50))
paint(surface)
toggle.set_enabled(False)
check("disabling a Toggle invalidates it", covers(surface.dirty, toggle.rect), surface.dirty)
bmp = paint(surface)
check("a disabled Toggle is drawn at half alpha: no full CYAN left, but still drawn",
      count(bmp, bounds(toggle.rect), T.cyan) == 0 and not blank(bmp, toggle.rect))
click(surface, *centre(toggle))
check("... and a click neither flips it nor calls back", toggle.value is True and changes == [])

# 8. Button --------------------------------------------------------------------------------------------
clicks = []
button, other = Button("APPLY", on_click=lambda: clicks.append("apply")), Button("OTHER")
surface = board((button, 20, 20), (other, 20, 60), size=(200, 100))
before = paint(surface)
move(surface, *centre(button))
check("hovering a Button invalidates it", covers(surface.dirty, button.rect), surface.dirty)
hovered = paint(surface)
check("hovering a Button changes its pixels", differs(before, hovered, bounds(button.rect)))
check("... inside its rect", clean_around(hovered, button.rect))
click(surface, *centre(button))
check("a click calls back once", clicks == ["apply"], clicks)
press(surface, "enter")
check("Enter on the focused button calls back", clicks == ["apply"] * 2, clicks)
press(surface, "space")
check("Space on the focused button calls back", clicks == ["apply"] * 3, clicks)
x, y, w, h = button.rect
surface.dispatch_mouse(MouseEvent("move", x + 5, y + 5))
surface.dispatch_mouse(MouseEvent("down", x + 5, y + 5))
surface.dispatch_mouse(MouseEvent("move", x + w + 30, y + 5))
surface.dispatch_mouse(MouseEvent("up", x + w + 30, y + 5))
check("press, drag out and release outside: no call", clicks == ["apply"] * 3, clicks)

button.set_enabled(False)
check("disabling a Button invalidates it", covers(surface.dirty, button.rect), surface.dirty)
move(surface, 190, 95)
disabled = paint(surface)
check("a disabled Button is drawn at half alpha: no full CYAN left, but still drawn",
      count(disabled, bounds(button.rect), T.cyan) == 0 and not blank(disabled, button.rect))
move(surface, *centre(button))
check("... shows no hover look", not differs(disabled, paint(surface), bounds(button.rect)))
click(surface, *centre(button))
check("... never calls back", clicks == ["apply"] * 3, clicks)
surface.focus(None)
press(surface, "tab")
check("... and Tab skips it", surface.focused is other, getattr(surface.focused, "text", surface.focused))

normal, primary, danger = Button("TEST"), Button("TEST", kind="primary"), Button("TEST", kind="danger")
surface = board((normal, 20, 20), (primary, 100, 20), (danger, 180, 20), size=(260, 60))
bmp = paint(surface)
check("a primary Button is filled with CYAN",
      count(bmp, bounds(primary.rect), T.cyan) >= 0.5 * primary.rect[2] * primary.rect[3])
check("a normal Button is CYAN text in a border, not filled",
      0 < count(bmp, bounds(normal.rect), T.cyan) < 0.5 * normal.rect[2] * normal.rect[3])
check("a danger Button draws RED and no CYAN",
      count(bmp, bounds(danger.rect), T.red) > 0 and count(bmp, bounds(danger.rect), T.cyan) == 0)

long_button = Button("A caption far too long for this button")
surface = board((long_button, 20, 20, 80, 20), size=(200, 60))
with recording_text() as calls:
    bmp = paint(surface)
check("a caption too long for its button is drawn fitted, ending in an ellipsis",
      len(calls) == 1 and calls[0][0].endswith("…") and MP.text_width(*calls[0]) <= 80, calls)
check("... and nothing is drawn outside the button", clean_around(bmp, long_button.rect))

first, second = Button("ONE"), Button("TWO")
surface = board((first, 20, 20), (second, 100, 20), size=(200, 60))
plain = paint(surface)
press(surface, "tab")
check("Tab focuses the first button and invalidates it",
      surface.focused is first and covers(surface.dirty, first.rect), surface.dirty)
focused = paint(surface)
check("a focused Button looks different (its focus ring)", differs(plain, focused, bounds(first.rect)))
check("... inside its rect", clean_around(focused, first.rect))
press(surface, "tab")
check("moving the focus invalidates both buttons",
      surface.focused is second and covers(surface.dirty, first.rect) and covers(surface.dirty, second.rect),
      surface.dirty)

# 9. Segmented ------------------------------------------------------------------------------------------
picks = []
segmented = Segmented(["AAA", "BBB", "CCC"], on_change=picks.append)
surface = board((segmented, 20, 20), size=(200, 60))
bmp = paint(surface)
x, y, w, h = segmented.rect
check("the selected option is drawn CYAN, the others are not",
      count(bmp, bounds((x, y, w / 3, h)), T.cyan) > 0 and count(bmp, bounds((x + 2 * w / 3, y, w / 3, h)), T.cyan) == 0)
click(surface, x + w - 3, y + h / 2)
check("a click on the third option selects it and calls back with 2", segmented.index == 2 and picks == [2],
      (segmented.index, picks))
click(surface, x + w - 3, y + h / 2)
check("a click on the selected option does not call back", picks == [2], picks)
press(surface, "right")
check("Right from the last option stays and does not call back", segmented.index == 2 and picks == [2],
      (segmented.index, picks))
press(surface, "left")
check("Left selects the previous option and calls back", segmented.index == 1 and picks == [2, 1],
      (segmented.index, picks))
paint(surface)
segmented.set_index(0)
check("set_index does not call back", segmented.index == 0 and picks == [2, 1], (segmented.index, picks))
check("... and invalidates the control", covers(surface.dirty, segmented.rect), surface.dirty)
click(surface, x + w / 2, y + h / 2)
check("a click on the middle option calls back with 1", picks == [2, 1, 1], picks)
segmented.set_enabled(False)
click(surface, x + 3, y + h / 2)
check("a disabled Segmented ignores clicks", segmented.index == 1 and picks == [2, 1, 1], (segmented.index, picks))

# 10. review of task 4: the plan's constructors, the mockups' look, room, odd values -------------
def params(function):
    return [name for name in inspect.signature(function).parameters if name != "self"]


def distance(colour, other):
    return sum(abs(a - b) for a, b in zip(colour, other))


check("Label(text, size, color, weight, upper, align), as the plan has it",
      params(Label.__init__) == ["text", "size", "color", "weight", "upper", "align"], params(Label.__init__))
check("Button(text, on_click, kind, small, deliberate)",
      params(Button.__init__) == ["text", "on_click", "kind", "small", "deliberate"], params(Button.__init__))
check("Toggle(value, on_change)", params(Toggle.__init__) == ["value", "on_change"], params(Toggle.__init__))
check("Segmented(options, index, on_change)",
      params(Segmented.__init__) == ["options", "index", "on_change"], params(Segmented.__init__))
check("a StatusDot starts 'off' (DIM until its part reports)", StatusDot().state == "off", StatusDot().state)
try:
    section = Label("SECTION", 10).measure(MP, 1000)[0]
    body = Label("SECTION").measure(MP, 1000)[0]
    sized = section < body
except TypeError as exc:
    sized = False
check("Label's size draws smaller text (a 10 px section title)", sized)
calls = []
positional = Button("APPLY", lambda: calls.append(1))
surface = board((positional, 20, 20), size=(200, 60))
click(surface, *centre(positional))
check("a callback passed by position is the Button's on_click", calls == [1], calls)

off, empty = Toggle(), Bar(0.0)
surface = board((off, 20, 20), (empty, 20, 50, 100, 6), size=(200, 70))
bmp = paint(surface)
pill, track = pixel(bmp, 40, 27), pixel(bmp, 60, 52)
check("the off pill is slate, clearly lighter than the window",
      distance(pill, T.background) >= 40 and sum(pill) > sum(T.background), pill)
check("the empty bar track is slate, clearly lighter than the window",
      distance(track, T.background) >= 30 and sum(track) > sum(T.background), track)

segmented = Segmented(["AAA", "BBB", "CCC"])
surface = board((segmented, 20, 20), size=(200, 60))
bmp = paint(surface)
x, y, w, h = segmented.rect
inside = pixel(bmp, int(x + 3), int(y + 3))
check("the selected segment is tinted with CYAN (20 % in the mockup)",
      distance(inside, T.background) >= 20 and inside[2] > inside[0], inside)
between = (int(x + 2 * w / 3) - 1, int(y + 4), 3, int(h) - 8)
check("one border around the whole control: no line between two unselected segments",
      count(bmp, between, T.background, tol=0) == between[2] * between[3], between)

primary = Button("GO", kind="primary")
surface = board((primary, 20, 20), size=(200, 60))
before = paint(surface)
move(surface, *centre(primary))
check("a primary Button has a hover look too", differs(before, paint(surface), bounds(primary.rect)))

channels = Segmented(["OFF", "TECH-PREVIEW"])
surface = board((channels, 20, 20), size=(300, 60))
with recording_text() as calls:
    paint(surface)
check("at its natural size a Segmented shows every option in full",
      sorted(call[0] for call in calls) == ["OFF", "TECH-PREVIEW"], calls)
x, y, w, h = channels.rect
click(surface, x + w - 3, y + h / 2)
check("... a click inside the long option selects it", channels.index == 1, channels.index)
click(surface, x + 3, y + h / 2)
check("... and one inside the short option selects that", channels.index == 0, channels.index)

try:
    none_ok = Bar(None).value == 0.0
except Exception:  # noqa: BLE001
    none_ok = False
check("a Bar given None draws empty instead of raising", none_ok)
rgba = Label("TEST", color=(255, 0, 0, 200))
surface = board((rgba, 20, 20), size=(200, 60))
rgba.set_enabled(False)
try:
    paint(surface)
    rgba_ok = True
except Exception:  # noqa: BLE001
    rgba_ok = False
check("a disabled widget with an RGBA colour still paints", rgba_ok)

lit, dull = Segmented(["AAA", "BBB"]), Segmented(["AAA", "BBB"])
surface = board((lit, 20, 20), (dull, 20, 60), size=(200, 100))
dull.set_enabled(False)
bmp = paint(surface)
lit_tint = pixel(bmp, int(lit.rect[0] + 3), int(lit.rect[1] + 3))
dull_tint = pixel(bmp, int(dull.rect[0] + 3), int(dull.rect[1] + 3))
check("a disabled Segmented halves its tint too (item 94)",
      0 < distance(dull_tint, T.background) < 0.75 * distance(lit_tint, T.background), (lit_tint, dull_tint))

# 11. review of task 5: fixed-size widgets in a wider rect ---------------------------------------
toggle, dot = Toggle(True), StatusDot("ok")
surface = board((toggle, 20, 20, 200, 14), (dot, 20, 50, 100, 8), size=(240, 70))
bmp = paint(surface)
check("a Toggle in a rect wider than its own keeps its pill at the start (item 97)",
      count(bmp, (52, 20, 168, 14), T.cyan) == 0 and count(bmp, (20, 20, 32, 14), T.cyan) > 0,
      count(bmp, (52, 20, 168, 14), T.cyan))
check("a StatusDot in a wider rect sits at its start (item 97)",
      close(pixel(bmp, 24, 54), T.green) and blank(bmp, (30, 50, 90, 8)), (pixel(bmp, 24, 54), pixel(bmp, 70, 54)))

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
