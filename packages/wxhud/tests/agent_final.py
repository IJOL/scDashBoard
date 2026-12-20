r"""Edge cases of the wxhud core final review the reviewer left without a
test of his own — protocol "Before coding a task item", step 3, for the
minors 114 to 124 (their probes live in
`_archive/work/final-review-plan1/`). My own checks, in the same style.

Run from the repository root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_final.py
"""

import dataclasses
import subprocess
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

import wxhud.testing as testing  # noqa: E402
from wxhud.events import MouseEvent  # noqa: E402
from wxhud.layout import Column, Row  # noqa: E402
from wxhud.painter import Painter, measuring_painter  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T, Theme, with_alpha  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Button, Label, Note, Toggle  # noqa: E402

ensure_app = testing.ensure_app
ensure_app()
MP = measuring_painter()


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


def window_for(root, size=(300, 200)):
    from wxhud.window import SurfaceWindow
    frame = wx.Frame(None)
    FRAMES.append(frame)
    window = SurfaceWindow(frame, root)
    window.SetSize(size)
    return window


FRAMES = []


class CountBox(Widget):
    """Counts every measure call made on it."""

    measures = 0

    def __init__(self, w, h):
        super().__init__()
        self.natural = (float(w), float(h))

    def measure(self, painter, width):
        CountBox.measures += 1
        return self.natural


# 114. the cost of a scroll step and of fit ----------------------------------
for rows in (50, 200):
    view = ScrollView(Column(*[CountBox(50, 20) for _ in range(rows)]))
    view.flex = 1
    surface = Surface(Board((view, 0, 0, 200, 200)))
    surface.resize(200, 200)
    CountBox.measures = 0  # the initial layout measures once, by design
    for _ in range(3):
        surface.dispatch_mouse(MouseEvent("wheel", 50, 50, wheel=-1))
    check(f"scrolling {rows} rows measures nothing per step", CountBox.measures == 0,
          CountBox.measures)

original_width = Painter.text_width
width_calls = []


def counted_width(self, s, size, weight=400):
    width_calls.append(s)
    return original_width(self, s, size, weight)


Painter.text_width = counted_width
try:
    MP.fit("A" * 2000, 12, 40)
finally:
    Painter.text_width = original_width
check("fit of a long string measures about log2 of its length",
      len(width_calls) <= 64, len(width_calls))

# 115. a paint that raises inside the path code exits cleanly ------------------
# the exception must stay uncaught: the crash at exit needs the traceback
# (sys.last_traceback) to keep a live GraphicsPath; a clean interpreter
# exits 1 on the uncaught exception, the old code exits 139/0xC0000005
keeper = (
    f"import sys; sys.path.insert(0, {str(ROOT / 'src')!r})\n"
    "from wxhud.testing import ensure_app, render\n"
    "app = ensure_app()\n"
    "render(lambda p: p.poly([(0, 0), (5,)], fill=(1, 2, 3)), (20, 20))\n"
)
exit_code = subprocess.run([sys.executable, "-B", "-c", keeper],
                           capture_output=True).returncode
check("a paint that raises inside the path code exits cleanly", exit_code == 1, exit_code)

# 116. a pressed button dragged outside changes its look ----------------------
# compare the pressed-inside look with the dragged-outside one: with the
# defect both are hot and nothing differs (the focus ring alone must not
# mask the difference, so both renders share the focus)
clicks = []
button = Button("GO", on_click=lambda: clicks.append(1))
surface = Surface(Board((button, 40, 60, 40, 20)))
surface.resize(200, 100)
surface.dispatch_mouse(MouseEvent("move", 60, 70))
surface.dispatch_mouse(MouseEvent("down", 60, 70))
inside = testing.render(lambda p: surface.paint(p), (200, 100))
surface.dispatch_mouse(MouseEvent("move", 160, 90))
outside = testing.render(lambda p: surface.paint(p), (200, 100))
check("a pressed button dragged outside changes its look",
      testing.differs(inside, outside, (40, 60, 40, 20)))
surface.dispatch_mouse(MouseEvent("up", 160, 90))

# 117. the disabled look reaches the containers and the thumb ----------------
def ink(surface, rect):
    bmp = testing.render(lambda p: surface.paint(p), (300, 200))
    return testing.count(bmp, rect, T.cyan, tol=24)


from wxhud.containers import Section, Tabs  # noqa: E402

panes = [Label("a"), Label("b")]
tabs = Tabs([("Status", panes[0]), ("Settings", panes[1])])
surface = Surface(Board((tabs, 0, 0, 300, 200)))
surface.resize(300, 200)
enabled = testing.render(lambda p: surface.paint(p), (300, 200))
tabs.set_enabled(False)
disabled = testing.render(lambda p: surface.paint(p), (300, 200))
check("a disabled Tabs header dims", testing.differs(enabled, disabled, (0, 0, 300, 24)))

section = Section("Telemetry", Label("Port"), advanced=(Toggle(),))
surface = Surface(Board((section, 0, 0, 300, 200)))
surface.resize(300, 200)
enabled = testing.render(lambda p: surface.paint(p), (300, 200))
section.set_enabled(False)
disabled = testing.render(lambda p: surface.paint(p), (300, 200))
check("a disabled Section title row dims",
      testing.differs(enabled, disabled, (0, 0, 300, 20)))

view = ScrollView(Column(*[Label(f"row {i}") for i in range(50)]))
view.flex = 1
surface = Surface(Board((view, 0, 0, 200, 200)))
surface.resize(200, 200)
surface.dispatch_mouse(MouseEvent("wheel", 50, 50, wheel=-1))
enabled = testing.render(lambda p: surface.paint(p), (200, 200))
view.set_enabled(False)
disabled = testing.render(lambda p: surface.paint(p), (200, 200))
check("a disabled scroll thumb dims", testing.differs(enabled, disabled, (194, 0, 6, 200)))

# 118. hiding a view mid thumb-drag leaves no grab ---------------------------
# press ON the thumb (after one notch it spans y 12..48), hide mid-drag, show
# again: a plain move over the gutter must not scroll
view = ScrollView(Column(*[Label(f"row {i}") for i in range(50)]))
view.flex = 1
surface = Surface(Board((view, 0, 0, 200, 200)))
surface.resize(200, 200)
surface.dispatch_mouse(MouseEvent("wheel", 50, 50, wheel=-1))
surface.dispatch_mouse(MouseEvent("move", 197, 30))
surface.dispatch_mouse(MouseEvent("down", 197, 30))
view.set_visible(False)
view.set_visible(True)
surface.dispatch_mouse(MouseEvent("move", 197, 30))
check("after hide and show a plain move does not scroll",
      view.offset == 3 * T.row_h, view.offset)

# 119. updating after the window is destroyed raises nothing -----------------
label = Label("x")
window = window_for(Board((label, 0, 0, 100, 20)))
window.Destroy()
try:
    label.set_text("y")
    raised = None
except Exception as exc:  # noqa: BLE001
    raised = exc
check("set_text after Destroy raises nothing", raised is None, raised)

# 120. a late row gets its place; a hidden row gives it back -----------------
section = Section("Telemetry", Label("Port"))
surface = Surface(Column(section, Label("Below")))
surface.resize(300, 200)
late = Label("Late")
section.add(late)
surface.relayout()
check("a row added late gets its place", late.rect[2] > 0 and late.rect[3] > 0, late.rect)
first_y = section.children[0].rect[1]
section.children[0].set_visible(False)
surface.relayout()
check("a hidden row gives its place back",
      section.children[1].rect[1] == first_y, (section.children[1].rect, first_y))

# 121. the interfaces as the plan fixes them ---------------------------------


def tolerant(name, probe):
    """check(name, probe()) that turns an exception into a failure."""
    try:
        check(name, probe())
    except Exception as exc:  # noqa: BLE001
        check(name, False, f"{type(exc).__name__}: {exc}")


tolerant("Theme's positional order puts background first",
         lambda: Theme((1, 2, 3)).background == (1, 2, 3))
tolerant("with_alpha takes color as keyword",
         lambda: with_alpha(color=(53, 224, 255), alpha=0.5) == (53, 224, 255, 128))
bmp = testing.render(lambda p: None, (10, 10))
tolerant("pixel takes bmp as keyword", lambda: testing.pixel(bmp=bmp, x=1, y=1) == T.background)
tolerant("count takes bmp and color as keywords",
         lambda: testing.count(bmp=bmp, rect=(0, 0, 10, 10), color=T.background) == 100)
tolerant("differs takes a and b as keywords",
         lambda: testing.differs(a=bmp, b=bmp, rect=(0, 0, 4, 4)) is False)

# 122. testing.paint paints the surface's theme ------------------------------
magenta = dataclasses.replace(T, cyan=(255, 0, 255))
surface = Surface(Board((Button("M"), 10, 10, 40, 20)))
surface.theme = magenta
surface.resize(100, 40)
bmp = testing.paint(surface)
check("testing.paint paints the surface's theme",
      testing.count(bmp, (0, 0, 100, 40), (255, 0, 255), tol=24) > 0)

# 123. whole sizes (fractional pixel sizes are impossible in wx) -------------
check("the theme moves to whole sizes", float(T.size_name).is_integer(), T.size_name)

# 124. a child painted directly after a partial paint is drawn ---------------
class Swatch(Widget):
    def paint(self, painter):
        x, y, w, h = self.rect
        painter.rect(x, y, w, h, fill=painter.theme.cyan)


swatch = Swatch()
surface = Surface(Board((swatch, 10, 10, 20, 20)))
surface.resize(40, 40)
partial = testing.render(lambda p: surface.paint(p, region=(0, 0, 5, 5)), (40, 40))
check("a partial paint skips the swatch",
      testing.count(partial, (10, 10, 20, 20), T.cyan, tol=0) == 0)
direct = wx.Bitmap(40, 40, 32)
dc = wx.MemoryDC(direct)
from wxhud.painter import context_for  # noqa: E402
gc = context_for(dc, "default")
painter = Painter(gc, T)
swatch.paint(painter)  # painted directly, after the partial paint
painter.release()
dc.SelectObject(wx.NullBitmap)
check("a child painted directly after a partial paint is drawn",
      testing.pixel(direct, 15, 15) == T.cyan)

for frame in FRAMES:
    frame.Destroy()

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
