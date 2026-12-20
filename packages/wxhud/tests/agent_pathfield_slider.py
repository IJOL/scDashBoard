r"""Edge cases of the wxhud PathField and Slider (plan 2, task 3, review item
130) that the reviewer's test leaves open — protocol "Before coding a task
item", step 3.

The reviewer's test pins the NaN and finite clamp, the hold / drag / release
/ commit, the capture loss, the keys and the look. These checks cover what it
leaves out: infinities and None as values, a Slider with no callbacks, a
track click with no move, a rect narrower than the natural size, and (once
the PathField exists) the PathField with no on_commit and the committed-value
tracking after set_text.

Run from the repository root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_pathfield_slider.py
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


import wxhud  # noqa: E402
from wxhud.events import KeyEvent, MouseEvent  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import ensure_app  # noqa: E402
from wxhud.widget import Widget  # noqa: E402

ensure_app()
Slider = getattr(wxhud, "Slider", None)
PathField = getattr(wxhud, "PathField", None)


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


def move(surface, x, y):
    surface.dispatch_mouse(MouseEvent("move", float(x), float(y)))


def down(surface, x, y):
    move(surface, x, y)
    surface.dispatch_mouse(MouseEvent("down", float(x), float(y)))


def up(surface, x, y):
    surface.dispatch_mouse(MouseEvent("up", float(x), float(y)))


def key(surface, name):
    surface.dispatch_key(KeyEvent(name))


def close(a, b, tol=1e-9):
    try:
        return abs(float(a) - float(b)) <= tol
    except (TypeError, ValueError):
        return False


# 1. Slider values: infinities and None (the reviewer's test pins NaN and the finite clamp)
if Slider is not None:
    check("Slider(inf) clamps to 1", Slider(float("inf")).value == 1.0, Slider(float("inf")).value)
    check("Slider(-inf) clamps to 0", Slider(float("-inf")).value == 0.0, Slider(float("-inf")).value)
    check("Slider(None) gives 0", Slider(None).value == 0.0, Slider(None).value)
    s = Slider(0.5)
    s.set_value(float("inf"))
    check("set_value(inf) clamps to 1", s.value == 1.0, s.value)
    s.set_value(None)
    check("set_value(None) gives 0", s.value == 0.0, s.value)
    s.set_value(1)
    check("set_value keeps the value a float", isinstance(s.value, float), type(s.value).__name__)

# 2. A Slider with no callbacks presses, drags and releases without crashing
if Slider is not None:
    s = Slider(0.2)  # no on_commit, no on_drag
    surface = surface_for(Board((s, 10, 10, 120, 22)), (140, 42))
    down(surface, 70, 21)
    move(surface, 90, 21)
    up(surface, 90, 21)
    check("a Slider with no callbacks handles press, drag and release",
          s.held is False and 0.0 <= s.value <= 1.0, (s.held, s.value))

# 3. A track click (press + release, no move) commits once and drags nothing
if Slider is not None:
    commits, drags = [], []
    s = Slider(0.0, commits.append, drags.append)
    surface = surface_for(Board((s, 10, 10, 120, 22)), (140, 42))
    down(surface, 70, 21)
    up(surface, 70, 21)
    check("a track click commits once", len(commits) == 1 and close(commits[0], s.value), commits)
    check("... and a click with no move calls no drag", drags == [], drags)

# 4. A rect narrower than the natural size still maps the pointer to the value
if Slider is not None:
    s = Slider(0.0)
    surface = surface_for(Board((s, 10, 10, 60, 22)), (80, 42))
    down(surface, 40, 21)  # the middle of the 60 px rect: track 12..68, (40-12)/56 = 0.5
    check("a narrow rect maps the middle press to about 0.5", close(s.value, 0.5, 0.02), s.value)
    up(surface, 40, 21)

# 5. PathField (skipped until wxhud.pathfield exists): no on_commit, and the committed-value tracking
if PathField is not None:
    class FakeChooser:
        def __init__(self, answer):
            self.answer = answer
            self.calls = []

        def __call__(self, current):
            self.calls.append(current)
            return self.answer

    chooser = FakeChooser("D:\\x")
    pf = PathField("C:\\y", None, chooser)  # on_commit=None
    surface = surface_for(Board((pf, 10, 10, 300, 22)), (320, 42))
    bx, by, bw, bh = pf.button.rect
    down(surface, bx + bw / 2, by + bh / 2)
    up(surface, bx + bw / 2, by + bh / 2)
    check("a PathField with no on_commit still chooses into the field",
          chooser.calls == ["C:\\y"] and pf.field.text == "D:\\x", (chooser.calls, pf.field.text))

    commits = []
    chooser = FakeChooser(None)
    pf = PathField("C:\\y", commits.append, chooser)
    surface = surface_for(Board((pf, 10, 10, 300, 22)), (320, 42))
    pf.set_text("E:\\z")
    surface.focus(pf.field)
    key(surface, "enter")
    check("set_text updates the committed value: Enter afterwards commits nothing",
          commits == [], commits)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
