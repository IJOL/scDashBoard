r"""Tests for wxhud's deliberate buttons: a click counts only when it was meant for them.

Rules these checks pin:
- a Button(deliberate=True) takes no second half of a double click: an impatient hand
  does the thing once; clicks apart from each other all count;
- nor a click on it when a layout or a scroll of the program slid it under a pointer
  that rests: the player aimed at what was there before. It counts again once the
  pointer moves to another place (4 px: a hand that shakes has not moved) or the wheel
  turns, since both say the player sees what is there now;
- a widget that stays under the pointer through a layout is still the one aimed at;
- the other buttons are as they were.

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_deliberate.py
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


import inspect  # noqa: E402

from wxhud import Button, Group, Label  # noqa: E402
from wxhud.events import MouseEvent  # noqa: E402
from wxhud.layout import Column, Row  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, ensure_app, move, press, wheel  # noqa: E402

ensure_app()

try:
    from wxhud.testing import double_click
except ImportError as exc:
    check("wxhud.testing has double_click", False, f"{type(exc).__name__}: {exc}")
    finish()
if "deliberate" not in inspect.signature(Button).parameters:
    check("Button takes deliberate", False, str(inspect.signature(Button)))
    finish()


def middle(widget):
    x, y, w, h = widget.rect
    return x + w / 2, y + h / 2


def down_up(surface, x, y, double=False):
    """A press and a release where the pointer already is: no move before them."""
    surface.dispatch_mouse(MouseEvent("down", float(x), float(y), double=double))
    surface.dispatch_mouse(MouseEvent("up", float(x), float(y)))


# 1. A double click ------------------------------------------------------------------------------

def double_checks():
    said = []
    once = Button("PRESS", on_click=lambda: said.append("once"), deliberate=True)
    each = Button("NEXT", on_click=lambda: said.append("each"))
    surface = Surface(Row(once, each, gap=20))
    surface.resize(300, 60)
    check("an event is no double click unless it says so", MouseEvent("down", 1.0, 1.0).double is False)
    double_click(surface, *middle(once))
    check("a double click on a deliberate button does its thing once", said == ["once"], said)
    for _ in range(3):
        click(surface, *middle(once))
    check("clicks apart from each other all count", said == ["once"] * 4, said)
    double_click(surface, *middle(once))
    down_up(surface, *middle(once))
    check("a third quick click is a new one", said == ["once"] * 6, said)
    said.clear()
    double_click(surface, *middle(each))
    check("an ordinary button takes both, as before", said == ["each", "each"], said)
    said.clear()
    surface.focus(once)
    press(surface, "enter")
    press(surface, "space")
    check("the keyboard is not the mouse's business", said == ["once", "once"], said)


section("a double click", double_checks)


# 2. What slides under the pointer --------------------------------------------------------------------

class World:
    """A group over a column of deliberate buttons, or under it, in a list that scrolls."""

    def __init__(self, deliberate=True, size=(200, 240), under=False):
        self.said = []
        self.group = Group("Group", *(Label(f"row {i}") for i in range(4)), expanded=True)
        self.buttons = [Button(f"B{i}", on_click=lambda i=i: self.said.append(i), deliberate=deliberate) for i in range(12)]
        self.list = ScrollView(Column(*self.buttons, self.group) if under else Column(self.group, *self.buttons))
        self.surface = Surface(self.list)
        self.surface.resize(*size)

    def under(self, x, y):
        return self.surface.root.hit(x, y)


def slide_checks():
    world = World()
    x, y = 30, middle(world.group)[1] - world.group.rect[3] / 2 + 10  # on its title
    click(world.surface, x, y)
    world.group.set_expanded(True)
    spot = (30, world.buttons[0].rect[1] + 10)
    move(world.surface, *spot)
    world.group.set_expanded(False)  # the rows below come up under the pointer
    slid = world.under(*spot)
    check("(precondition) another button is under the resting pointer", slid in world.buttons and slid is not world.buttons[0], slid)
    down_up(world.surface, *spot)
    down_up(world.surface, *spot)
    check("a click there does nothing: it was not aimed at", world.said == [], world.said)
    move(world.surface, spot[0] + 3, spot[1] + 2)
    down_up(world.surface, spot[0] + 3, spot[1] + 2)
    check("... nor after the hand shakes", world.said == [], world.said)
    move(world.surface, spot[0] + 9, spot[1])
    down_up(world.surface, spot[0] + 9, spot[1])
    check("once the pointer moves it counts", world.said == [world.buttons.index(slid)], world.said)

    world = World(deliberate=False)
    move(world.surface, *spot)
    world.group.set_expanded(False)
    down_up(world.surface, *spot)
    check("an ordinary button takes it, as before", len(world.said) == 1, world.said)

    world = World()
    move(world.surface, *spot)
    world.group.set_note("4")
    world.surface.relayout()
    world.surface.resize(200, 250)
    down_up(world.surface, *spot)
    check("a layout that leaves the same button under the pointer changes nothing", world.said == [0], world.said)


section("what slides under the pointer", slide_checks)


def scroll_checks():
    world = World()
    spot = (30, world.buttons[0].rect[1] + 10)
    move(world.surface, *spot)
    world.list.scroll_to(22)
    slid = world.under(*spot)
    check("(precondition) a scroll of the program brings another one", slid in world.buttons and slid is not world.buttons[0], slid)
    down_up(world.surface, *spot)
    check("a click on it does nothing", world.said == [], world.said)
    wheel(world.surface, *spot, -1)
    here = world.under(*spot)
    down_up(world.surface, *spot)
    check("after the wheel turns, what is there is what the player sees", world.said == [world.buttons.index(here)], world.said)

    for double in (False, True):  # at the end of the list, a group that closes brings the rest of it down
        world = World(under=True)
        world.list.scroll_to(1000)
        title = (30, world.group.rect[1] + 10)
        click(world.surface, *title)
        check("(precondition) its title is gone from under the pointer", not world.group.expanded
              and world.under(*title) in world.buttons, world.under(*title))
        down_up(world.surface, *title, double=double)
        check(f"a second click on the title of a group that closed presses nothing (double: {double})", world.said == [], world.said)

    world = World()
    move(world.surface, *spot)
    move(world.surface, -1.0, -1.0)  # the pointer leaves the window
    world.group.set_expanded(False)
    move(world.surface, *spot)
    down_up(world.surface, *spot)
    check("a pointer that comes from outside sees what is there", len(world.said) == 1, world.said)


section("a list that scrolls", scroll_checks)
finish()
