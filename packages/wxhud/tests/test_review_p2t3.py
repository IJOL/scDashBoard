r"""Acceptance tests for the review of wxhud plan 2 task 3, the path field
and the slider (review items 149-155).

Written by the reviewer before the fixes: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong). No check opens a folder dialog (every
PathField gets a fake `choose`), shows a window or touches the clipboard;
no text width is assumed, and every position on a slider is a fraction of
its rect, never its track's geometry.

Rules these checks pin:
- Gaining or losing the focus repaints the slider: after a full paint,
  focus(slider), focus(another widget), focus(None) and Tab onto it each
  leave the slider's rect inside the surface's dirty region. A screen that
  repaints only the dirty region over the last full paint shows the focus
  ring after Tab onto the slider, and no CYAN ring pixel once the focus
  moves to another widget or to nothing (item 149).
- A callback that raises never leaves the surface half-updated. With an
  on_commit that raises, the release still ends the capture (captured is
  None) and the slider's pressed state, and a later click on a Button
  below the slider's x-span clicks the Button and leaves the slider's
  value and commits alone. Hiding the slider's parent mid-drag with that
  on_commit still clears the capture and the focus and leaves the hidden
  parent's rect dirty. An on_drag that raises still leaves the slider's
  rect dirty after the move. The exceptions may propagate: the checks
  catch them (item 150).
- A key that cannot move the value commits nothing: at 0, Left, PageDown
  and Home; at 1, Right, PageUp and End. Each is still taken (on_key
  returns True and nothing reaches the parent) (item 151).
- A key commits nothing while the slider is held: down, End (or any of the
  six keys), move, up commits exactly once, the value the move gave
  (item 152).
- Nothing repaints or calls back when the value does not change: set_value
  with the value the slider already has (or one that clamps to it) leaves
  the dirty region empty; while held, moves at the x of the last move, or
  further past an end the value already reached, call on_drag no more and
  leave the dirty region empty (item 153).
- The PathField's button compares the chooser's answer with the field's
  own committed value: after field.set_text("X"), an answer equal to the
  PathField's original text lands in the field and commits once (Enter and
  a blur afterwards commit nothing), and an answer equal to "X" changes
  nothing and commits nothing (item 154).
- An IconButton draws nothing outside its rect at any width: kinds
  "normal", "plain" and "close" laid out 8, 10 and 12 px wide, focused or
  not, on the default and the Direct2D renderers (item 155).

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t3.py
"""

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


import wxhud  # noqa: E402
from wxhud.events import KeyEvent, MouseEvent  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import ensure_app, paint, render  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Button, IconButton  # noqa: E402

ensure_app()

PathField = getattr(wxhud, "PathField", None)
Slider = getattr(wxhud, "Slider", None)


class AppBug(Exception):
    """What the test's raising callbacks raise; nothing else is caught."""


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


def key(surface, name, *mods):
    surface.dispatch_key(KeyEvent(name, frozenset(mods)))


def quiet(fn, *args):
    """Run fn(*args); an AppBug from the test's own raising callback is
    swallowed (the surface may let it propagate). True when one was."""
    try:
        fn(*args)
    except AppBug:
        return True
    return False


def centre(widget):
    x, y, w, h = widget.rect
    return (x + w / 2, y + h / 2)


def covers(dirty, rect):
    """Whether the dirty region holds all of `rect`."""
    if dirty is None:
        return False
    dx, dy, dw, dh = dirty
    x, y, w, h = rect
    return dx <= x and dy <= y and dx + dw >= x + w and dy + dh >= y + h


def close(a, b, tol=1e-9):
    try:
        return abs(float(a) - float(b)) <= tol
    except (TypeError, ValueError):
        return False


class Image:
    """Fast RGB reads of one bitmap."""

    def __init__(self, bmp):
        image = bmp.ConvertToImage()
        self.w, self.h = image.GetWidth(), image.GetHeight()
        self.data = bytes(image.GetData())

    def rgb(self, x, y):
        i = (y * self.w + x) * 3
        return (self.data[i], self.data[i + 1], self.data[i + 2])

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


def pixel_box(rect, w, h):
    """The whole pixels a repaint of `rect` covers, as the window rounds it
    (floor of the start, ceiling of the end), inside a w x h bitmap."""
    x, y, rw, rh = rect
    return (max(0, math.floor(x)), max(0, math.floor(y)),
            min(w, math.ceil(x + rw)), min(h, math.ceil(y + rh)))


def screen_after(old, new, dirty):
    """What a screen shows when only `dirty` is repainted over `old`: the
    new paint inside the dirty box, the old one everywhere else."""
    if dirty is None:
        return old.rgb
    x0, y0, x1, y1 = pixel_box(dirty, new.w, new.h)

    def rgb(x, y):
        return new.rgb(x, y) if x0 <= x < x1 and y0 <= y < y1 else old.rgb(x, y)

    return rgb


def stale_pixels(screen, fresh, rect):
    """Pixels inside `rect` where the screen differs from a fresh full paint."""
    x0, y0, x1, y1 = pixel_box(rect, fresh.w, fresh.h)
    return [(x, y) for y in range(y0, y1) for x in range(x0, x1) if screen(x, y) != fresh.rgb(x, y)]


def cyan_pixels(screen, rect, w, h):
    """Pixels inside `rect` within 24 of CYAN per channel."""
    x0, y0, x1, y1 = pixel_box(rect, w, h)
    return sum(1 for y in range(y0, y1) for x in range(x0, x1)
               if all(abs(screen(x, y)[i] - T.cyan[i]) <= 24 for i in range(3)))


# -- the slider scene -----------------------------------------------------------------------------

SX, SY, SW, SH = 20, 10, 240, int(T.row_h)
SRECT = (SX, SY, SW, SH)
MY = SY + SH / 2
OY = SY + SH + 10  # the row of the other widget, below the slider
SCENE = (SW + 2 * SX, OY + SH + 10)
OTHER = (SX + SW // 2 - 40, OY, 80, SH)  # a Button below the middle of the slider's x-span
PAGE = (4, 4, SW + 2 * SX - 8, SH + 2 * SY - 8)  # a parent wider and taller than the slider


def x_at(fraction):
    """An x on the slider: a fraction of its rect, not of its track."""
    return SX + fraction * SW


def slider_scene(value=0.5, parent=None, on_commit=None, on_drag=None, other=None):
    """A slider at SRECT (and `other` at OTHER) under a Board (or `parent`),
    with logging callbacks unless given."""
    commits, drags = [], []
    slider = Slider(value, on_commit or commits.append, on_drag or drags.append)
    spots = [(slider, *SRECT)]
    if other is not None:
        spots.append((other, *OTHER))
    root = (parent or Board)(*spots)
    surface = surface_for(root, SCENE)
    return slider, surface, commits, drags, root


# =================================================================================================
# 149. Focus repaints the slider
# =================================================================================================

def focus_dirty():
    other = Button("OTHER")
    slider, surface, _c, _d, _r = slider_scene(0.0, other=other)
    paint(surface)  # a full paint: the dirty region is clear
    surface.dirty = None
    surface.focus(slider)
    check("focus(slider) after a full paint leaves the slider's rect dirty (item 149)",
          surface.focused is slider and covers(surface.dirty, SRECT), f"dirty={surface.dirty}")
    surface.dirty = None
    surface.focus(other)
    check("focus moving from the slider to another widget leaves the slider's rect dirty (item 149)",
          surface.focused is other and covers(surface.dirty, SRECT), surface.dirty)
    surface.focus(slider)
    surface.dirty = None
    surface.focus(None)
    check("focus(None) while the slider is focused leaves its rect dirty (item 149)",
          surface.focused is None and covers(surface.dirty, SRECT), f"dirty={surface.dirty}")
    surface.dirty = None
    key(surface, "tab")
    check("Tab onto the slider leaves its rect dirty (item 149)",
          surface.focused is slider and covers(surface.dirty, SRECT),
          (type(surface.focused).__name__, surface.dirty))


def focus_partial_repaint():
    other = Button("OTHER")
    slider, surface, _c, _d, _r = slider_scene(0.0, other=other)  # at 0 no CYAN fill is drawn
    w, h = int(SCENE[0]), int(SCENE[1])

    old = Image(paint(surface))  # no focus anywhere: no ring
    key(surface, "tab")
    dirty = surface.dirty
    fresh = Image(paint(surface))
    screen = screen_after(old, fresh, dirty)
    stale = stale_pixels(screen, fresh, SRECT)
    check("the premise: a fresh paint after Tab onto the slider shows a CYAN ring",
          surface.focused is slider and cyan_pixels(fresh.rgb, SRECT, w, h) > 0)
    check("Tab onto the slider, only the dirty region repainted over the last paint: the slider shows "
          "what a full paint shows, its focus ring included (item 149)",
          stale == [], (len(stale), stale[:4], dirty))

    for label, target in (("another widget", other), ("nothing", None)):
        surface.focus(slider)
        old = Image(paint(surface))  # the ring on the screen
        surface.focus(target)
        dirty = surface.dirty
        fresh = Image(paint(surface))
        screen = screen_after(old, fresh, dirty)
        ring = cyan_pixels(screen, SRECT, w, h)
        stale = stale_pixels(screen, fresh, SRECT)
        check(f"focus moved from the slider to {label}, only the dirty region repainted over the last "
              f"paint: no CYAN ring pixel remains on the slider (item 149)",
              ring == 0 and stale == [], (ring, len(stale), dirty))


if Slider is not None:
    section("item 149: focus leaves the slider's rect dirty", focus_dirty)
    section("item 149: a partial repaint after a focus change", focus_partial_repaint)


# =================================================================================================
# 150. A callback that raises leaves nothing half-updated
# =================================================================================================

def raising_commit_on_release():
    commits, clicks = [], []

    def boom(value):
        commits.append(value)
        raise AppBug("on_commit failed")

    button = Button("OTHER", on_click=lambda: clicks.append(1))
    slider, surface, _c, _d, _r = slider_scene(0.5, on_commit=boom, other=button)
    quiet(down, surface, x_at(0.3), MY)
    quiet(move, surface, x_at(0.6), MY)
    quiet(up, surface, x_at(0.6), MY)
    check("the premise: the raising on_commit ran once, at the release", len(commits) == 1, commits)
    check("with an on_commit that raises, the release still ends the capture: captured is None (item 150)",
          surface.captured is None, type(surface.captured).__name__)
    check("... and the slider is no longer pressed (item 150)", slider.pressed is False, slider.pressed)
    check("... nor held", slider.held is False, slider.held)

    value = slider.value
    bx, by = centre(button)
    quiet(move, surface, bx, by)
    quiet(down, surface, bx, by)
    quiet(up, surface, bx, by)
    check("a later click on a Button below the slider's x-span clicks the Button once (item 150)",
          clicks == [1], f"clicks={clicks}")
    check("... and leaves the slider's value alone, with no further commit (item 150)",
          slider.value == value and len(commits) == 1, (value, slider.value, commits))


def raising_commit_on_hide():
    commits = []

    def boom(value):
        commits.append(value)
        raise AppBug("on_commit failed")

    slider = Slider(0.5, boom)
    page = Board((slider, *SRECT))
    root = Board((page, *PAGE))
    surface = surface_for(root, SCENE)
    paint(surface)
    quiet(down, surface, x_at(0.3), MY)
    quiet(move, surface, x_at(0.6), MY)
    check("the premise: the slider is held, captured and focused mid-drag",
          slider.held is True and surface.captured is slider and surface.focused is slider,
          (slider.held, type(surface.captured).__name__, type(surface.focused).__name__))
    surface.dirty = None
    quiet(page.set_visible, False)
    check("the premise: hiding its parent mid-drag ends the hold with one commit (which raises)",
          page.visible is False and slider.held is False and len(commits) == 1,
          (page.visible, slider.held, commits))
    check("hiding the parent mid-drag with a raising on_commit still clears the capture: captured is "
          "None and the slider not pressed (item 150)",
          surface.captured is None and slider.pressed is False,
          (type(surface.captured).__name__, slider.pressed))
    check("... and the focus: focused is None and the slider not focused (item 150)",
          surface.focused is None and slider.focused is False,
          (type(surface.focused).__name__, slider.focused))
    check("... and leaves the hidden parent's rect dirty (item 150)", covers(surface.dirty, PAGE),
          (surface.dirty, PAGE))


def raising_drag():
    drags = []

    def boom(value):
        drags.append(value)
        raise AppBug("on_drag failed")

    slider, surface, commits, _d, _r = slider_scene(0.5, on_drag=boom)
    quiet(down, surface, x_at(0.3), MY)
    pressed_value = slider.value
    surface.dirty = None
    quiet(move, surface, x_at(0.6), MY)
    check("the premise: the move reached the raising on_drag with a new value",
          len(drags) == 1 and slider.value != pressed_value, (drags, pressed_value, slider.value))
    check("an on_drag that raises still leaves the slider's rect dirty after the move (item 150)",
          covers(surface.dirty, SRECT), f"dirty={surface.dirty}")


if Slider is not None:
    section("item 150: a raising on_commit at the release", raising_commit_on_release)
    section("item 150: a raising on_commit when the parent is hidden", raising_commit_on_hide)
    section("item 150: a raising on_drag", raising_drag)


# =================================================================================================
# 151. Keys at the ends commit nothing
# =================================================================================================

def keys_at_the_ends():
    for start, names, mover in ((0.0, ("left", "pagedown", "home"), "right"),
                                (1.0, ("right", "pageup", "end"), "left")):
        slider, surface, commits, _d, root = slider_scene(start, parent=KeyLog)
        surface.focus(slider)
        for name in names:
            key(surface, name)
        label = ", ".join(names)
        check(f"at {start:g}, {label} add no commit (item 151)", commits == [], commits)
        check(f"... the value stays exactly {start:g}", slider.value == start, slider.value)
        check("... and the keys are still taken: none reaches the parent (item 151)", root.keys == [], root.keys)
        taken = [slider.on_key(KeyEvent(name)) for name in names]
        check("... on_key returns True for each of them (item 151)", taken == [True, True, True], taken)
        check("... still with no commit (item 151)", commits == [], commits)
        before = len(commits)
        key(surface, mover)
        check(f"... while a key that moves the value from {start:g} still commits once",
              len(commits) == before + 1 and close(commits[-1], slider.value) and slider.value != start,
              (commits, slider.value))


if Slider is not None:
    section("item 151: keys at the ends", keys_at_the_ends)


# =================================================================================================
# 152. Keys during a drag
# =================================================================================================

def keys_while_held():
    twin, surface, _c, _d, _r = slider_scene(0.5)
    down(surface, x_at(0.3), MY)
    move(surface, x_at(0.6), MY)
    moved = twin.value  # the value the move gives, whatever the track's geometry

    slider, surface, commits, _d, _r = slider_scene(0.5)
    down(surface, x_at(0.3), MY)
    key(surface, "end")
    move(surface, x_at(0.6), MY)
    up(surface, x_at(0.6), MY)
    check("down, End, move, up: exactly one commit (item 152)", len(commits) == 1, commits)
    check("... with the move's value (item 152)", len(commits) == 1 and close(commits[0], moved),
          (commits, moved))

    wrong = []
    for name in ("left", "right", "pagedown", "pageup", "home", "end"):
        slider, surface, commits, _d, _r = slider_scene(0.5)
        down(surface, x_at(0.3), MY)
        key(surface, name)
        move(surface, x_at(0.6), MY)
        up(surface, x_at(0.6), MY)
        if len(commits) != 1 or not close(commits[0], moved):
            wrong.append((name, commits))
    check("down, any of Left / Right / PageDown / PageUp / Home / End, move, up: one commit, the move's "
          "value (item 152)", wrong == [], (wrong, moved))


if Slider is not None:
    section("item 152: keys while held", keys_while_held)


# =================================================================================================
# 153. No repaint and no callback without a change
# =================================================================================================

def unchanged_set_value():
    slider, surface, commits, drags, _r = slider_scene(0.2)
    paint(surface)
    slider.set_value(0.6)
    check("the premise: set_value(0.6) from 0.2 repaints the slider's rect", covers(surface.dirty, SRECT),
          surface.dirty)
    surface.dirty = None
    slider.set_value(0.6)
    check("set_value(0.6) a second time repaints nothing: dirty stays None (item 153)",
          surface.dirty is None, surface.dirty)
    slider.set_value(1.0)
    surface.dirty = None
    slider.set_value(5)
    check("set_value(5) at 1 (it clamps to 1) repaints nothing: dirty stays None (item 153)",
          surface.dirty is None and slider.value == 1.0, (surface.dirty, slider.value))
    check("... and set_value never calls back", commits == [] and drags == [], (commits, drags))


def unchanged_moves():
    slider, surface, commits, drags, _r = slider_scene(0.5)
    down(surface, x_at(0.3), MY)
    move(surface, x_at(0.6), MY)
    first = len(drags)
    check("the premise: the first move to a new x calls on_drag", first >= 1, drags)
    surface.dirty = None
    for i in range(10):
        move(surface, x_at(0.6), MY + (i % 3) - 1)
    check("10 more moves at the same x call on_drag no more (item 153)", len(drags) == first, drags)
    check("... and repaint nothing: dirty stays None (item 153)", surface.dirty is None, surface.dirty)

    move(surface, SX + SW + 10, MY)
    reached = len(drags)
    check("the premise: a move past the right end reaches 1 and calls on_drag with 1",
          slider.value == 1.0 and drags[-1:] == [1.0], (slider.value, drags[-3:]))
    surface.dirty = None
    for i in range(10):
        move(surface, SX + SW + 11 + i, MY)
    check("10 moves further past the right end call on_drag no more (item 153)", len(drags) == reached,
          drags[-12:])
    check("... and repaint nothing: dirty stays None (item 153)", surface.dirty is None, surface.dirty)
    up(surface, SX + SW + 21, MY)
    check("... and the release commits 1 once", commits == [1.0], commits)


if Slider is not None:
    section("item 153: set_value without a change", unchanged_set_value)
    section("item 153: drag moves without a change", unchanged_moves)


# =================================================================================================
# 154. The PathField's committed value is the field's
# =================================================================================================

ORIGINAL = "C:\\Games"
SHOWN = "X:\\shown"


def pathfield_scene(choose):
    commits = []
    pf = PathField(ORIGINAL, commits.append, choose)
    surface = surface_for(Board((pf, 10, 10, 300, SH)), (320, SH + 20))
    return pf, surface, commits


def press_button(surface, pf):
    x, y = centre(pf.button)
    down(surface, x, y)
    up(surface, x, y)


def pathfield_committed():
    asked = []

    def answer_original(current):
        asked.append(current)
        return ORIGINAL

    pf, surface, commits = pathfield_scene(answer_original)
    pf.field.set_text(SHOWN)
    press_button(surface, pf)
    check("the premise: the chooser is asked with the field's text", asked == [SHOWN], asked)
    check("field.set_text(X), then a chooser answering the PathField's original text: the answer lands "
          "in the field (item 154)", pf.field.text == ORIGINAL, pf.field.text)
    check("... and commits once (item 154)", commits == [ORIGINAL], f"commits={commits}")
    surface.focus(pf.field)
    key(surface, "enter")
    surface.focus(None)
    check("... and Enter and a blur afterwards commit nothing more (item 154)", commits == [ORIGINAL],
          f"commits={commits}")

    pf, surface, commits = pathfield_scene(lambda current: SHOWN)
    pf.field.set_text(SHOWN)
    press_button(surface, pf)
    check("field.set_text(X), then a chooser answering X: X is already the field's committed value, so "
          "nothing changes and nothing commits (item 154)",
          pf.field.text == SHOWN and commits == [], (pf.field.text, commits))


if PathField is not None:
    section("item 154: the PathField's committed value", pathfield_committed)


# =================================================================================================
# 155. A narrow IconButton draws inside its rect
# =================================================================================================

def narrow_icon_buttons():
    for renderer in ("default", "direct2d"):
        for kind in ("normal", "plain", "close"):
            spills = []
            for width in (8, 10, 12):
                for focused in (False, True):
                    button = IconButton("open-folder", kind=kind)
                    surface = surface_for(Board((button, 20, 5, width, SH)), (width + 40, SH + 10))
                    if focused:
                        surface.focus(button)
                    image = Image(render(lambda p, s=surface: s.paint(p), surface.size, renderer=renderer))
                    outside = image.ink_outside((20, 5, width, SH))
                    if outside:
                        spills.append((width, "focused" if focused else "unfocused", outside))
            check(f"[{renderer}] an IconButton of kind {kind!r} laid out 8, 10 or 12 px wide draws nothing "
                  f"outside its rect (item 155)", spills == [], spills)


section("item 155: narrow icon buttons", narrow_icon_buttons)


print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
