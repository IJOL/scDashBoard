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

Rules added by the review of task 3 (section 4, items 81-87):
- Event coordinates are surface coordinates wherever the view sits: the
  thumb and the track work in a view below a header too (item 81).
- A widget partly above the viewport comes in at the top edge, at either
  edge only as far as needed (item 82).
- Every layout clamps the offset to the new range: content that shrank or a
  viewport that grew never leaves the view scrolled past its end (item 83).
- `align="start"` puts children at the start of the cross axis, and a child
  larger than the cross room is held to it (item 84).
- The wheel scrolls `notches x step` (zero notches do nothing); a view whose
  content fits does not take the wheel, so it reaches the parent (item 85).
- Hit-testing and painting measure nothing: the layout computes
  `content_height` and keeps it (item 86).
- The wheel step comes from the surface's theme, not from DEFAULT_THEME
  (item 87).

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_layout_scroll.py
"""

import dataclasses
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

# 4. review of task 3: a view below a header, edges, shrinking content, wheel, measuring ----------
def scrolled(count, size, header=0, focusable=False):
    """A ScrollView of `count` 20 px boxes below a `header` px spacer, filling `size`."""
    boxes = [Box(50, 20, focusable=focusable, name=f"box{i}") for i in range(count)]
    view = ScrollView(Column(*boxes))
    view.flex = 1
    surface = laid_out(Column(*([Spacer(h=header)] if header else []), view), size)
    return boxes, view, surface


boxes, view, surface = scrolled(50, (200, 300), header=100)
check("below a header, the viewport starts under it", view.rect == (0, 100, 200, 200), view.rect)
surface.dispatch_mouse(MouseEvent("move", 197, 105))
surface.dispatch_mouse(MouseEvent("down", 197, 105))           # on the thumb as drawn: y 100..140
surface.dispatch_mouse(MouseEvent("move", 197, 185))
surface.dispatch_mouse(MouseEvent("up", 197, 185))
check("below a header, dragging the thumb as drawn scrolls it (it does not page)",
      360 <= view.offset <= 440, view.offset)
view.scroll_to(400)                                              # the thumb is drawn at y 180..220
click(surface, 197, 150)                                         # the track above it
check("below a header, a click on the track above the thumb pages up", view.offset == 200, view.offset)

boxes, view, surface = scrolled(20, (200, 200), focusable=True)
view.scroll_to(110)                                              # box5 spans viewport y -10..10
click(surface, 40, 5)
check("a press on the half-visible top row brings it in at the top edge and clicks it",
      view.offset == 100 and boxes[5].clicks == 1, (view.offset, [b.name for b in boxes if b.clicks]))

boxes = [Box(50, 20) for _ in range(50)]
content = Column(*boxes)
view = ScrollView(content)
view.flex = 1
surface = laid_out(Column(view), (200, 200))
view.scroll_to(800)
for box in boxes[30:]:
    content.remove(box)                                          # 600 px of content left
surface.relayout()
check("content that shrank below the offset is clamped by the relayout (no blank view)",
      view.offset == 400 and boxes[29].rect[1] + boxes[29].rect[3] == 200, (view.offset, boxes[29].rect))
surface.resize(200, 500)
check("... and so is a viewport that grew", view.offset == 100, view.offset)

box = Box(50, 20)
laid_out(Column(box, align="start", padding=10), (200, 100))
check("align='start' puts a child at the left of a Column", box.rect == (10, 10, 50, 20), box.rect)
box = Box(40, 10)
laid_out(Row(box, align="start"), (200, 30))
check("align='start' puts a child at the top of a Row", box.rect[1] == 0, box.rect)
box = Box(300, 20)
laid_out(Column(box, align="center"), (200, 100))
check("a child wider than its column is held to the column, never past its edges",
      box.rect[0] >= 0 and box.rect[0] + box.rect[2] <= 200, box.rect)

boxes, view, surface = scrolled(50, (200, 200))
surface.dispatch_mouse(MouseEvent("wheel", 40, 40, wheel=-2))
check("one wheel event of two notches scrolls two steps", view.offset == 2 * 3 * T.row_h, view.offset)
before = view.offset
surface.dispatch_mouse(MouseEvent("wheel", 40, 40, wheel=0))
check("a wheel event of zero notches does not scroll", view.offset == before, (before, view.offset))


class WheelCatcher(Column):
    """Counts the wheel events that reach it."""

    def __init__(self, *children):
        super().__init__(*children)
        self.wheels = 0

    def on_mouse(self, event):
        if event.kind == "wheel":
            self.wheels += 1
            return True
        return False


fits = ScrollView(Column(*[Box(50, 20) for _ in range(3)]))      # 60 px: it fits
fits.flex = 1
catcher = WheelCatcher(fits)
wheel(laid_out(catcher, (200, 200)), 40, 40, -1)
check("a view whose content fits lets the wheel go on to its parent", catcher.wheels == 1, catcher.wheels)


class Counted(Box):
    measures = 0

    def measure(self, painter, width):
        Counted.measures += 1
        return super().measure(painter, width)


view = ScrollView(Column(*[Counted(50, 20) for _ in range(300)]))
view.flex = 1
surface = laid_out(Column(view), (200, 400))
Counted.measures = 0
for i in range(20):
    surface.dispatch_mouse(MouseEvent("move", 40, 10 + i))
check("pointer moves over a long list measure nothing (hit-testing uses the layout)",
      Counted.measures == 0, Counted.measures)
Counted.measures = 0
paint(surface)
check("a paint measures nothing (content_height is kept from the layout)", Counted.measures == 0, Counted.measures)

view = ScrollView(Column(*[Box(50, 20) for _ in range(50)]))
view.flex = 1
themed = Surface(Column(view), theme=dataclasses.replace(T, row_h=10))
themed.resize(200, 200)
wheel(themed, 40, 40, -1)
check("the wheel step follows the surface's theme (3 x its row_h)", view.offset == 30, view.offset)


# 5. a list inside a page that scrolls too, as the conversation in GROUPS (2026-12-25): with the
#    pointer over the list the wheel could never move the page -------------------------------------

class Pinned(Widget):
    """A scroll view with a height of its own, whatever its content."""

    def __init__(self, view, tall):
        super().__init__()
        self.view, self.tall = view, tall
        self.add(view)

    def measure(self, painter, width):
        return (0.0, self.tall)

    def layout(self, x, y, w, h):
        self.rect = (float(x), float(y), float(w), float(h))
        self.view.layout(x, y, w, h)


def notch(surface, count):
    """One event of so many notches, negative downwards, with the pointer over the list."""
    surface.dispatch_mouse(MouseEvent("wheel", 40, 40, wheel=count))


inner = ScrollView(Column(*[Box(50, 20) for _ in range(20)]), step=60)  # 400 px in 100: its end is 300
outer = ScrollView(Column(Pinned(inner, 100.0), *[Box(50, 40) for _ in range(20)]), step=30)
outer.flex = 1
surface = laid_out(Column(outer), (200, 300))
notch(surface, -1)
check("over a list half way, the wheel moves the list and not the page", (inner.offset, outer.offset) == (60, 0), (inner.offset, outer.offset))
notch(surface, -9)
check("a spin that takes it to its end ends there", (inner.offset, outer.offset) == (300, 0), (inner.offset, outer.offset))
notch(surface, -1)
check("with the list at its end, the next notch moves the page", (inner.offset, outer.offset) == (300, 30), (inner.offset, outer.offset))
notch(surface, 1)
check("up again, the list goes first", (inner.offset, outer.offset) == (240, 30), (inner.offset, outer.offset))
notch(surface, 9)
notch(surface, 1)
check("... and then the page", (inner.offset, outer.offset) == (0, 0), (inner.offset, outer.offset))
notch(surface, 1)
notch(surface, 0)
check("with nothing left to move, nothing moves", (inner.offset, outer.offset) == (0, 0), (inner.offset, outer.offset))

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
