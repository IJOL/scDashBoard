r"""Tests for wxhud's Group: a title row that opens and closes what is under it.

Rules these checks pin:
- closed, it is its title row alone, and what is under it takes no place, no click
  and no focus; open, its children come below, spaced as a Section's rows;
- a click anywhere on the title row toggles it, and so do Space and Enter while the
  group itself has the focus; a click or a key on a child never does;
- `on_toggle` runs on the player's toggle only, before the new layout, so a page can
  fill an empty group just in time;
- its natural height changes with it: the whole tree is laid out again;
- the chevron and the note say what it holds without opening it.

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_group.py
"""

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


def finish():
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


from wxhud.layout import Column  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, count, ensure_app, paint, press  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402

ensure_app()

try:
    from wxhud import Group
    from wxhud.containers import ROW_GAP
except ImportError as exc:
    check("Group imports", False, f"{type(exc).__name__}: {exc}")
    finish()

W = 300


class Spot(Widget):
    """A focusable widget, 20 px tall, that writes down its clicks and keys."""

    focusable = True

    def __init__(self):
        super().__init__()
        self.clicks, self.keys = 0, []

    def measure(self, painter, width):
        return (40.0, 20.0)

    def on_mouse(self, event):
        self.clicks += event.kind == "click"
        return False

    def on_key(self, event):
        self.keys.append(event.key)
        return False


class Tape:
    """A painter that writes down the texts and icons instead of drawing them."""

    def __init__(self):
        self.texts, self.icons, self.boxes = [], [], []
        self._real = measuring_painter()
        self.theme = T

    def text(self, x, baseline, text, size, color, weight=400, align="l", **_rest):
        self.texts.append((text, x, align))

    def icon(self, cx, cy, name, size, color):
        self.icons.append((name, cx))

    def rect(self, x, y, w, h, fill=None, stroke=None, sw=1, **_rest):
        self.boxes.append((x, y, w, h, stroke))

    def __getattr__(self, name):
        return getattr(self._real, name)

    def side(self, align):
        """The (text, x) drawn from the left ("l") or up to the right ("r")."""
        return next(((text, x) for text, x, how in self.texts if how == align), None)


def on_screen(*widgets, size=(W, 400)):
    surface = Surface(Column(*widgets))
    surface.resize(*size)
    return surface


def drawn(surface):
    tape = Tape()
    surface.paint(tape)
    return tape


def title_click(surface, group, x=None):
    left, top, width, _height = group.rect
    click(surface, left + width / 2 if x is None else x, top + T.row_h / 2)


def closed_checks():
    spot, below = Spot(), Spot()
    group = Group("Flight", spot, note="23")
    surface = on_screen(group, below)
    check("closed, it is one title row tall", group.rect[3] == T.row_h and below.rect[1] == T.row_h, (group.rect, below.rect))
    check("... and its child is not shown", not group.expanded and not spot.is_shown())
    press(surface, "tab")
    first = surface.focused
    press(surface, "tab")
    check("... nor in the way of Tab", (first, surface.focused) == (group, below), (first, surface.focused))
    tape = drawn(surface)
    check("the title is drawn in upper case with the note at the right, and the chevron points right",
          tape.side("l")[0] == "FLIGHT" and tape.side("r")[0] == "23" and W - 12 <= tape.side("r")[1] <= W
          and tape.icons and tape.icons[0][0] == "chevron-right", (tape.texts, tape.icons))


section("closed", closed_checks)


def toggle_checks():
    calls = []
    one, two, below = Spot(), Spot(), Spot()
    group = Group("Flight", one, two, on_toggle=calls.append)
    surface = on_screen(group, below)
    title_click(surface, group)
    check("a click on the title row opens it and says so once", group.expanded and calls == [True], calls)
    check("its children come below, spaced as a Section's rows, and the rest moves down",
          one.rect[1] == T.row_h and two.rect[1] == T.row_h + 20 + ROW_GAP
          and below.rect[1] == T.row_h + 40 + ROW_GAP and one.rect[2] == W, (one.rect, two.rect, below.rect))
    check("the chevron points down", drawn(surface).icons[0][0] == "chevron-down")
    click(surface, one.rect[0] + 5, one.rect[1] + 5)
    check("a click on a child is the child's", one.clicks == 1 and group.expanded and calls == [True], calls)
    click(surface, W / 2, T.row_h + 20 + ROW_GAP / 2)
    check("... and one between two children does nothing", group.expanded and calls == [True], calls)
    surface.focus(one)
    press(surface, "space")
    press(surface, "enter")
    check("a key a child does not take does not close the group", one.keys == ["space", "enter"] and group.expanded, one.keys)
    title_click(surface, group, x=group.rect[0] + 1)
    check("a click at the very left of the title closes it", not group.expanded and calls == [True, False], calls)
    check("... and the focus inside is gone with it", surface.focused is not one and below.rect[1] == T.row_h, below.rect)
    title_click(surface, group, x=group.rect[0] + group.rect[2] - 2)
    check("... and one at the very right opens it", group.expanded and calls == [True, False, True], calls)
    surface.focus(group)
    press(surface, "space")
    press(surface, "enter")
    press(surface, "right")
    check("Space and Enter on the group toggle it, other keys do not", calls[3:] == [False, True], calls)
    group.set_expanded(False)
    group.set_expanded(False)
    check("the code can close it without a word", not group.expanded and len(calls) == 5 and below.rect[1] == T.row_h, calls)


section("opening and closing", toggle_checks)


def filling_checks():
    made = []

    def fill(expanded):
        if expanded and not made:
            made.append(Spot())
            group.add(made[0])

    group, below = Group("Flight", on_toggle=fill), Spot()
    surface = on_screen(group, below)
    title_click(surface, group)
    check("what the page adds while it opens shows at once",
          made and made[0].is_shown() and made[0].rect[1] == T.row_h and below.rect[1] == T.row_h + 20,
          (made and made[0].rect, below.rect))
    group.remove(made[0])
    check("a child taken out gives its place back", below.rect[1] == T.row_h and made[0].parent is None, below.rect)
    started = Group("Open", Spot(), expanded=True)
    on_screen(started)
    check("it can start open", started.expanded and started.rect[3] == T.row_h + 20, started.rect)

    def fails(_expanded):
        raise RuntimeError("the page's bug")

    child = Spot()
    group = Group("Flight", child, on_toggle=fails)
    surface = on_screen(group)
    try:
        title_click(surface, group)
        raised = False
    except RuntimeError:
        raised = True
    check("a page that fails while it opens is heard, and the group is open all the same",
          raised and group.expanded and child.is_shown())


section("filling it", filling_checks)


def look_checks():
    group = Group("A title far longer than the room there is for it here", note="112")
    surface = on_screen(group, size=(160, 100))
    tape = drawn(surface)
    title, note = tape.side("l"), tape.side("r")
    end = title[1] + measuring_painter().text_width(title[0], T.size_label, 700)
    start = note[1] - measuring_painter().text_width(note[0], T.size_label, 400)
    check("a long title gives way to the note", title[0].endswith("\u2026") and end <= start, (title, note))
    group.set_note("7")
    check("the note changes", drawn(surface).side("r")[0] == "7")
    group.set_note("")
    check("... or goes", drawn(surface).side("r") is None)
    group = Group("Flight", Spot(), expanded=True)
    surface = on_screen(group)
    before = count(paint(surface), (0, 0, W, T.row_h), T.cyan)
    surface.focus(group)
    check("the focus shows a ring on the title row, and only that row is brought into view",
          count(paint(surface), (0, 0, W, T.row_h), T.cyan) > before + W and group.focus_rect() == (0, 0, W, T.row_h),
          group.focus_rect())
    calls = []
    group = Group("Flight", Spot(), on_toggle=calls.append)
    surface = on_screen(group)
    group.set_enabled(False)
    title_click(surface, group)
    check("disabled, it ignores the click", not group.expanded and calls == [])


section("the look", look_checks)
finish()
