r"""Acceptance tests for the wxhud stacks and the scroll view — plan
docs/superpowers/plans/2026-12-19-wxhud-core.md, task 3.

Written by the reviewer before the code: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong).

Rules these checks pin, beyond the plan's list:
- `align` works across the *cross* axis: horizontally in a Column (default
  "stretch": the child takes the inner width), vertically in a Row (default
  "center"). The plan's "across the main axis" is a slip.
- Widget rects stay in surface coordinates. A ScrollView lays its child out
  at `y - offset` (so hit-testing and events need no translation), relays it
  out when the offset changes, clips painting to its own rect, and lets no
  click reach the child outside its rect.
- A ScrollView's natural height is 0 (its measure returns the child's
  width and 0): give it flex, or a parent rect, and it takes that height —
  never its content's, which would swallow the whole column.
- Wheel notches are negative downwards (MouseEvent.wheel = -1 scrolls the
  content up, i.e. the offset grows by 3 x theme.row_h, or `step`).
- When the content is taller than the viewport, a 6 px thumb sits at the
  right edge of the viewport; a click in that gutter below the thumb pages
  down by one viewport; dragging the thumb scrolls proportionally.
- Every change of the offset (wheel, scroll_to, thumb, track, focus)
  invalidates the viewport: nothing is redrawn unless invalidated.
- `ensure_visible` scrolls as little as possible: a widget below the
  viewport ends at its bottom edge, one above it at its top edge, and a
  visible one does not move — so a press on a half-visible focusable widget
  scrolls it into view and still clicks it.

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_layout_scroll.py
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


from wxhud.events import MouseEvent  # noqa: E402
from wxhud.layout import Column, Row, Spacer  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, count, ensure_app, paint, wheel  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402

ensure_app()


class Box(Widget):
    """A fixed natural size; paints a 10 x 10 mark at its top-left corner."""

    def __init__(self, w, h, flex=0, focusable=False, name=""):
        super().__init__()
        self.natural = (w, h)
        self.flex = flex
        self.focusable = focusable
        self.name = name
        self.clicks = 0

    def measure(self, painter, width):
        return self.natural

    def paint(self, painter):
        x, y, w, h = self.rect
        painter.rect(x, y, min(10, w), min(10, h), fill=T.cyan)

    def on_mouse(self, event):
        if event.kind == "click":
            self.clicks += 1
        return False


def laid_out(root, size):
    surface = Surface(root)
    surface.resize(*size)
    return surface


def covers(area, rect):
    """Whether the dirty `area` (None: nothing is dirty) covers all of `rect`."""
    if area is None:
        return False
    ax, ay, aw, ah = area
    x, y, w, h = rect
    return ax <= x and ay <= y and ax + aw >= x + w and ay + ah >= y + h


# 1. Column -------------------------------------------------------------------------
a, b, c = Box(50, 20), Box(50, 20), Box(50, 20)
laid_out(Column(a, b, c, gap=8, padding=10), (200, 200))
check("a Column stacks with padding and gap", (a.rect[1], b.rect[1], c.rect[1]) == (10, 38, 66),
      (a.rect, b.rect, c.rect))
check("a Column stretches its children across the inner width by default",
      a.rect[0] == 10 and a.rect[2] == 180 and a.rect[3] == 20, a.rect)

a, b, c = Box(50, 20), Box(50, 20), Box(50, 20)
b.set_visible(False)
laid_out(Column(a, b, c, gap=8, padding=10), (200, 200))
check("a hidden child takes no space", (a.rect[1], c.rect[1]) == (10, 38), (a.rect, c.rect))

a, b, c = Box(50, 20), Box(50, 20, flex=1), Box(50, 20)
laid_out(Column(a, b, c, gap=8, padding=10), (200, 200))
check("a flex child takes the leftover height", b.rect[1] == 38 and b.rect[3] == 124 and c.rect[1] == 170,
      (b.rect, c.rect))

a, b = Box(50, 20, flex=1), Box(50, 20, flex=3)
laid_out(Column(a, b), (100, 120))
check("leftover space is shared in proportion to flex", (a.rect[3], b.rect[3]) == (40, 80), (a.rect, b.rect))

a = Box(50, 20)
laid_out(Column(a, align="center"), (200, 100))
check("align='center' centres a child across a Column", a.rect[0] == 75 and a.rect[2] == 50, a.rect)
a = Box(50, 20)
laid_out(Column(a, align="end"), (200, 100))
check("align='end' puts it at the right", a.rect[0] == 150, a.rect)

a = Box(50, 20)
laid_out(Column(a, padding=(5, 20, 0, 30)), (200, 100))
check("padding as (top, right, bottom, left)", (a.rect[0], a.rect[1], a.rect[2]) == (30, 5, 150), a.rect)

s, a = Spacer(h=15), Box(50, 20)
laid_out(Column(s, a), (200, 100))
check("a Spacer takes its height", a.rect[1] == 15, a.rect)

# 2. Row -------------------------------------------------------------------------------
a, b = Box(40, 10), Box(30, 30)
laid_out(Row(a, b, gap=5), (200, 30))
check("a Row places children side by side with the gap", (a.rect[0], b.rect[0]) == (0, 45), (a.rect, b.rect))
check("a Row centres children vertically by default", a.rect[1] == 10 and a.rect[3] == 10, a.rect)
a, b = Box(40, 10), Box(30, 30, flex=1)
laid_out(Row(a, b, align="stretch"), (200, 30))
check("a Row: flex takes the leftover width, stretch the full height",
      b.rect[2] == 160 and a.rect[3] == 30, (a.rect, b.rect))

mp = measuring_painter()
inner = Row(Box(40, 10), Box(30, 25), gap=5)
outer = Column(Box(60, 20), inner, gap=4, padding=3)
check("a Row measures the sum of widths and the tallest height",
      inner.measure(mp, 500) == (75, 25), inner.measure(mp, 500))
check("a Column measures the widest child and the sum of heights",
      outer.measure(mp, 500) == (81, 3 + 20 + 4 + 25 + 3), outer.measure(mp, 500))

# 3. ScrollView ---------------------------------------------------------------------------
rows = [Box(50, 20, name=f"row{i}") for i in range(50)]          # 1,000 px of content
scroll = ScrollView(Column(*rows))
scroll.flex = 1
footer = Spacer(h=100)
surface = laid_out(Column(scroll, footer), (200, 300))
check("the viewport is the scroll view's rect", scroll.rect == (0, 0, 200, 200), scroll.rect)
check("content_height is the child's natural height", scroll.content_height == 1000, scroll.content_height)
paint(surface)                                                    # clears the dirty region
wheel(surface, 50, 50, -1)
check("one wheel notch down scrolls by 3 rows of the theme", scroll.offset == 3 * T.row_h, scroll.offset)
check("the child is laid out at y - offset", rows[0].rect[1] == -3 * T.row_h, rows[0].rect)
check("scrolling invalidates the viewport", covers(surface.dirty, scroll.rect), surface.dirty)
wheel(surface, 50, 50, -100)
check("scrolling stops at the end", scroll.offset == 800, scroll.offset)
wheel(surface, 50, 50, +100)
check("and at the top", scroll.offset == 0, scroll.offset)
scroll.scroll_to(-50)
check("scroll_to clamps below 0", scroll.offset == 0)
scroll.scroll_to(5000)
check("scroll_to clamps past the end", scroll.offset == 800)
paint(surface)
scroll.scroll_to(300)
check("scroll_to invalidates the viewport too", covers(surface.dirty, scroll.rect), surface.dirty)
click(surface, 40, 50)
check("a click at viewport y 50 reaches the row at content y 50 + offset",
      rows[(50 + 300) // 20].clicks == 1, [r.name for r in rows if r.clicks])
check("no click reaches content outside the viewport (the footer area)",
      scroll.hit(40, 250) is None and surface.root.hit(40, 250) is footer)
bitmap = paint(surface)
check("nothing is painted outside the viewport",
      count(bitmap, (0, 200, 200, 100), T.background, tol=0) == 200 * 100)
check("a 6 px thumb is drawn at the right edge of a scrollable view",
      count(bitmap, (194, 0, 6, 200), T.background, tol=0) < 6 * 200)

short = ScrollView(Column(*[Box(50, 20) for _ in range(5)]))      # 100 px of content
short.flex = 1
short_surface = laid_out(Column(short), (200, 200))
wheel(short_surface, 50, 50, -1)
check("content shorter than the viewport does not scroll", short.offset == 0)
check("... and has no thumb",
      count(paint(short_surface), (194, 0, 6, 200), T.background, tol=0) == 6 * 200)

scroll.scroll_to(0)
click(surface, 197, 150)            # in the gutter, below the thumb (which is at the top)
check("a click on the track below the thumb pages down by one viewport", scroll.offset == 200, scroll.offset)
scroll.scroll_to(0)
surface.dispatch_mouse(MouseEvent("move", 197, 5))
surface.dispatch_mouse(MouseEvent("down", 197, 5))
surface.dispatch_mouse(MouseEvent("move", 197, 5 + 80))     # half of the free track: (200 - 40) / 2 = 80
surface.dispatch_mouse(MouseEvent("up", 197, 5 + 80))
check("dragging the thumb half the free track scrolls about half the range",
      360 <= scroll.offset <= 440, scroll.offset)

early = Box(50, 20, focusable=True, name="early")                # content y 100
near = Box(50, 20, focusable=True, name="near")                  # content y 500
target = Box(50, 20, focusable=True, name="target")              # content y 600
items = ([Box(50, 20) for _ in range(5)] + [early] + [Box(50, 20) for _ in range(19)] + [near]
         + [Box(50, 20) for _ in range(4)] + [target] + [Box(50, 20) for _ in range(19)])
focus_scroll = ScrollView(Column(*items))
focus_scroll.flex = 1
focus_surface = laid_out(Column(focus_scroll), (200, 200))
focus_surface.focus(target)
top, bottom = target.rect[1], target.rect[1] + target.rect[3]
check("focusing a widget below the viewport scrolls it into view",
      focus_scroll.offset > 0 and 0 <= top and bottom <= 200, (focus_scroll.offset, target.rect))
check("... just far enough: it ends at the viewport's bottom edge",
      focus_scroll.offset == 420 and bottom == 200, (focus_scroll.offset, target.rect))
focus_surface.focus(near)
check("focusing a widget that is already visible does not scroll", focus_scroll.offset == 420, focus_scroll.offset)
focus_scroll.scroll_to(800)
focus_surface.focus(early)
check("focusing a widget above the viewport brings it to the top edge",
      focus_scroll.offset == 100 and early.rect[1] == 0, (focus_scroll.offset, early.rect))

options = [Box(50, 20, focusable=True, name=f"option{i}") for i in range(20)]    # 400 px of content
option_scroll = ScrollView(Column(*options))
option_scroll.flex = 1
option_surface = laid_out(Column(option_scroll), (200, 200))
option_scroll.scroll_to(10)                       # option10 spans viewport y 190..210: half visible
click(option_surface, 40, 195)
check("a press on a half-visible focusable widget scrolls it into view and still clicks it",
      option_scroll.offset == 20 and options[10].clicks == 1 and option_surface.focused is options[10],
      (option_scroll.offset, [o.name for o in options if o.clicks]))

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
