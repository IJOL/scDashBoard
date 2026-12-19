r"""Acceptance tests for wxhud Tabs and Section — plan
docs/superpowers/plans/2026-12-19-wxhud-core.md, task 5.

Written by the reviewer before the code: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong).

Rules these checks pin, beyond the plan's list:
- The look is the approved mockups' (docs/superpowers/specs/assets/
  2026-12-19-piece2/): tab labels in upper case, 11 px bold, at least 10 px
  apart, the current one CYAN with a 2 px CYAN underline as wide as the
  label, the others DIM; a Section starts with a crisp 1 px separator in
  CYAN at 12 % across its top, then its title in upper case, 10 px bold
  DIM, and the "ADVANCED ▸" / "ADVANCED ▾" link at the right of the title
  row.
- The current page fills the Tabs below the header (same left and width,
  same bottom); pages other than the current one are hidden
  (`is_shown()` False), so hiding them drops the hover, capture and focus
  they hold.
- The header is the Tabs' own: a click on a label selects that page; a
  click in the page area reaches the page's widgets.
- Callbacks only on a change: `select(i)` of the current page, a click on
  the current label and Left/Right past the ends call nothing.
- Switching pages invalidates the page area. Expanding or collapsing a
  Section changes its natural height: the whole tree is laid out again (a
  sibling below it moves by the same amount) and both the section and the
  sibling are invalidated.
- Added by the review of task 5 (section 5, items 96, 98 and 99): a focused
  Tabs header shows a CYAN focus ring like every focusable widget; a
  Section spaces its rows (the mockup: about 5 px) and keeps some room
  below the last one, and its ADVANCED link is CYAN and bold; a Tabs is at
  least as wide as its widest page.
- The test finds the tab labels the way a user does: by their ink in the
  header (columns farther than 60 from the background, separated by blank
  runs of 6 px or more), and the ADVANCED link by the text call that draws
  it. Pages here paint nothing, so the header band is all the Tabs' ink.

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_containers.py
"""

import contextlib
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
from wxhud import containers  # noqa: E402
from wxhud import painter as painter_module  # noqa: E402
from wxhud.containers import Section, Tabs  # noqa: E402
from wxhud.layout import Column  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, count, ensure_app, paint, pixel, press  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Label, Toggle  # noqa: E402

ensure_app()
MP = measuring_painter()


class Spot(Widget):
    """A focusable 40 x 20 widget that counts its clicks and paints nothing."""

    focusable = True

    def __init__(self, name):
        super().__init__()
        self.name = name
        self.clicks = 0

    def measure(self, painter, width):
        return (40.0, 20.0)

    def on_mouse(self, event):
        if event.kind == "click":
            self.clicks += 1
        return False


class Pane(Widget):
    """A page holding one Spot 10 px in from its top-left corner."""

    def __init__(self, name):
        super().__init__()
        self.spot = Spot(name)
        self.add(self.spot)

    def measure(self, painter, width):
        return (200.0, 100.0)

    def layout(self, x, y, w, h):
        self.rect = (x, y, w, h)
        self.spot.layout(x + 10, y + 10, 40, 20)


class Box(Widget):
    """A fixed natural size; paints nothing."""

    def __init__(self, w, h):
        super().__init__()
        self.natural = (w, h)

    def measure(self, painter, width):
        return self.natural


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


def bounds(rect):
    x, y, w, h = rect
    left, top = math.floor(x), math.floor(y)
    return left, top, math.ceil(x + w) - left, math.ceil(y + h) - top


def covers(area, rect):
    if area is None:
        return False
    ax, ay, aw, ah = area
    x, y, w, h = rect
    return ax <= x and ay <= y and ax + aw >= x + w and ay + ah >= y + h


def distance(colour, other):
    return sum(abs(a - b) for a, b in zip(colour, other))


def close(colour, expected, tol=24):
    return all(abs(a - b) <= tol for a, b in zip(colour, expected))


def colour_at(image, px, py):
    return image.GetRed(px, py), image.GetGreen(px, py), image.GetBlue(px, py)


def ink_spans(bmp, band, gap=6):
    """The x spans of ink in `band`, split by blank runs of `gap` columns or more."""
    image = bmp.ConvertToImage()
    left, top, w, h = bounds(band)
    spans, start, end, blank = [], None, None, 0
    for px in range(left, left + w):
        inked = any(distance(colour_at(image, px, py), T.background) > 60 for py in range(top, top + h))
        if inked:
            if start is None:
                start = px
            end, blank = px, 0
        elif start is not None:
            blank += 1
            if blank >= gap:
                spans.append((start, end + 1))
                start = None
    if start is not None:
        spans.append((start, end + 1))
    return spans


def widest_cyan_row(bmp, span, band):
    """The largest number of CYAN pixels in one row of `band` between the span's x bounds."""
    image = bmp.ConvertToImage()
    left, top, w, h = bounds(band)
    best = 0
    for py in range(top, top + h):
        best = max(best, sum(close(colour_at(image, px, py), T.cyan) for px in range(span[0], span[1])))
    return best


def strongest(bmp, rect):
    image = bmp.ConvertToImage()
    left, top, w, h = bounds(rect)
    best, best_distance = T.background, -1
    for py in range(top, top + h):
        for px in range(left, left + w):
            colour = colour_at(image, px, py)
            if distance(colour, T.background) > best_distance:
                best, best_distance = colour, distance(colour, T.background)
    return best


@contextlib.contextmanager
def recording_text():
    """Record (string, size, weight, x, y, align) of every Painter.text call."""
    calls = []
    original = painter_module.Painter.text

    def text(self, x, y, s, size, color, weight=400, align="l"):
        calls.append((s, size, weight, x, y, align))
        return original(self, x, y, s, size, color, weight, align)

    painter_module.Painter.text = text
    try:
        yield calls
    finally:
        painter_module.Painter.text = original


def text_span(call):
    """The x span and the middle y of a recorded text call."""
    s, size, weight, x, y, align = call
    width = MP.text_width(s, size, weight)
    left = {"l": x, "c": x - width / 2, "r": x - width}[align]
    return left, left + width, y - size * 0.35


# 1. the package exports the containers ---------------------------------------------------------
missing = [name for name in ("Tabs", "Section") if getattr(wxhud, name, None) is not getattr(containers, name)]
check("the package exports Tabs and Section", missing == [], missing)

# 2. Tabs: pages, header, selection ---------------------------------------------------------------
changes = []
panes = [Pane("status"), Pane("settings"), Pane("captures")]
tabs = Tabs([("Status", panes[0]), ("Settings", panes[1]), ("Captures", panes[2])], on_change=changes.append)
surface = surface_for(Board((tabs, 10, 10, 280, 160)), (300, 180))
check("only the current page is shown", [pane.is_shown() for pane in panes] == [True, False, False],
      [pane.is_shown() for pane in panes])
check("the index can be read", tabs.index == 0)
px, py, pw, ph = panes[0].rect
check("the current page fills the Tabs below the header",
      px == tabs.rect[0] and pw == tabs.rect[2] and py > tabs.rect[1] and py + ph == tabs.rect[1] + tabs.rect[3],
      (panes[0].rect, tabs.rect))
header = (tabs.rect[0], tabs.rect[1], tabs.rect[2], py - tabs.rect[1])
with recording_text() as calls:
    bmp = paint(surface)
check("the labels are drawn in upper case at 11 px",
      [(call[0], call[1]) for call in calls] == [("STATUS", 11), ("SETTINGS", 11), ("CAPTURES", 11)],
      [(call[0], call[1]) for call in calls])
spans = ink_spans(bmp, header)
check("the header shows three labels, apart from each other", len(spans) == 3, spans)
if len(spans) == 3:
    first, second, third = spans
    check("the current label is CYAN and underlined across its width",
          widest_cyan_row(bmp, first, header) >= 0.8 * (first[1] - first[0]),
          (widest_cyan_row(bmp, first, header), first))
    check("the other labels are DIM: no CYAN, no underline",
          widest_cyan_row(bmp, second, header) == 0 and widest_cyan_row(bmp, third, header) == 0)
    check("... and DIM is what they are drawn in", close(strongest(bmp, (second[0], header[1], second[1] - second[0],
                                                                       header[3])), T.dim))
    paint(surface)
    click(surface, (second[0] + second[1]) / 2, header[1] + header[3] / 2)
    check("a click on the second label selects it and calls back with 1",
          tabs.index == 1 and changes == [1], (tabs.index, changes))
    check("... shows its page and hides the first",
          [pane.is_shown() for pane in panes] == [False, True, False], [pane.is_shown() for pane in panes])
    check("... and invalidates the page area", covers(surface.dirty, panes[1].rect), surface.dirty)
    click(surface, (second[0] + second[1]) / 2, header[1] + header[3] / 2)
    check("a click on the current label calls nothing", changes == [1], changes)
    check("the click on the header focused it", surface.focused is tabs, surface.focused)
    press(surface, "right")
    check("Right selects the next page and calls back", tabs.index == 2 and changes == [1, 2], (tabs.index, changes))
    press(surface, "right")
    check("Right from the last page stays and calls nothing", tabs.index == 2 and changes == [1, 2],
          (tabs.index, changes))
    press(surface, "left")
    check("Left selects the previous page and calls back", tabs.index == 1 and changes == [1, 2, 1],
          (tabs.index, changes))
tabs.select(0)
check("select(i) selects and calls back", tabs.index == 0 and changes[-1:] == [0], (tabs.index, changes))
before = list(changes)
tabs.select(0)
check("select() of the current page calls nothing", changes == before, changes)

spot = panes[0].spot
click(surface, spot.rect[0] + 5, spot.rect[1] + 5)
check("a click in the page area reaches the page's widget", spot.clicks == 1 and surface.focused is spot,
      (spot.clicks, surface.focused))
tabs.select(1)
check("switching pages while a widget of the old page is focused clears the focus",
      surface.focused is None and not spot.focused, surface.focused)

# 3. Section: separator, title, children ---------------------------------------------------------
toggle, port = Toggle(), Label("Port")
section = Section("Telemetry", toggle, port)
below = Box(50, 20)
surface = surface_for(Column(section, below), (300, 300))
with recording_text() as calls:
    bmp = paint(surface)
x, y, w, h = section.rect
title = [call for call in calls if call[0] == "TELEMETRY"]
check("the title is drawn once, in upper case, 10 px bold", len(title) == 1 and title[0][1:3] == (10, 700),
      [call[:3] for call in calls])
if title:
    left, right, middle = text_span(title[0])
    check("... in DIM", close(strongest(bmp, (left, middle - 6, right - left, 12)), T.dim),
          strongest(bmp, (left, middle - 6, right - left, 12)))
    check("the children sit below the title row, inside the section",
          all(child.rect[1] > title[0][4] and child.rect[0] >= x and child.rect[0] + child.rect[2] <= x + w
              for child in (toggle, port)), [toggle.rect, port.rect])
blend = tuple(round(b + 0.12 * (c - b)) for b, c in zip(T.background, T.cyan))
top_rows = [pixel(bmp, int(x + w / 2), int(y) + dy) for dy in (0, 1)]
check("a crisp 1 px separator in CYAN at 12 % runs across the top",
      any(close(colour, blend, tol=10) for colour in top_rows), (top_rows, blend))
check("no ADVANCED link without advanced children", not any(call[0].startswith("ADVANCED") for call in calls),
      [call[0] for call in calls])
check("the section does not start expanded", section.expanded is False)

# 4. Section: the ADVANCED part ------------------------------------------------------------------
advanced_toggle, advanced_label = Toggle(), Label("Address")
section = Section("Telemetry", Toggle(), advanced=(advanced_toggle, advanced_label))
below = Box(50, 20)
surface = surface_for(Column(section, below), (300, 400))
with recording_text() as calls:
    paint(surface)
links = [call for call in calls if call[0].startswith("ADVANCED")]
check("with advanced children, the link reads 'ADVANCED ▸'", [call[0] for call in links] == ["ADVANCED ▸"],
      [call[0] for call in links])
check("the advanced part starts hidden", not advanced_toggle.is_shown() and not advanced_label.is_shown()
      and section.expanded is False)
if links:
    left, right, middle = text_span(links[0])
    check("the link sits at the right of the title row", left > section.rect[0] + section.rect[2] / 2,
          (left, section.rect))
    height, below_y = section.rect[3], below.rect[1]
    grown = sum(widget.measure(MP, 1000)[1] for widget in (advanced_toggle, advanced_label))
    paint(surface)
    click(surface, (left + right) / 2, middle)
    check("a click on the link expands the section and shows the advanced part",
          section.expanded is True and advanced_toggle.is_shown() and advanced_label.is_shown())
    growth = section.rect[3] - height
    check("the section grows by at least the advanced part's height", growth >= grown, (growth, grown))
    check("the whole tree is laid out again: the sibling below moves down as much",
          below.rect[1] - below_y == growth, (below.rect[1] - below_y, growth))
    check("the section and the sibling are invalidated",
          covers(surface.dirty, section.rect) and covers(surface.dirty, below.rect), surface.dirty)
    with recording_text() as calls:
        paint(surface)
    links = [call for call in calls if call[0].startswith("ADVANCED")]
    check("expanded, the link reads 'ADVANCED ▾'", [call[0] for call in links] == ["ADVANCED ▾"],
          [call[0] for call in links])
    surface.focus(advanced_toggle)
    check("an advanced toggle can take the focus", surface.focused is advanced_toggle)
    if links:
        left, right, middle = text_span(links[0])
        click(surface, (left + right) / 2, middle)
    check("collapsing while one of its toggles is focused clears the focus",
          section.expanded is False and surface.focused is None and not advanced_toggle.focused,
          (section.expanded, surface.focused))
    check("... hides the advanced part and gives the height back",
          not advanced_toggle.is_shown() and section.rect[3] == height and below.rect[1] == below_y,
          (section.rect[3], height, below.rect[1], below_y))

# 5. review of task 5: the header's focus, the Section's spacing and link, the Tabs' width ----------
panes = [Pane("a"), Pane("b")]
tabs = Tabs([("Status", panes[0]), ("Settings", panes[1])])
surface = surface_for(Board((tabs, 10, 10, 280, 160)), (300, 180))
band = bounds((tabs.rect[0], tabs.rect[1], tabs.rect[2], panes[0].rect[1] - tabs.rect[1]))
plain = paint(surface)
surface.focus(tabs)
focused = paint(surface)
check("a focused Tabs header shows its focus with CYAN, like every focusable widget (item 96)",
      surface.focused is tabs and count(focused, band, T.cyan) > count(plain, band, T.cyan),
      (count(plain, band, T.cyan), count(focused, band, T.cyan)))

first, second = Box(50, 20), Box(50, 20)
section = Section("Telemetry", first, second)
surface = surface_for(Column(section, Box(50, 20)), (300, 300))
check("the rows of a Section are spaced, as in the mockup (item 98)",
      second.rect[1] - (first.rect[1] + first.rect[3]) >= 4, (first.rect, second.rect))
check("... and the section keeps some room below its last row (item 98)",
      section.rect[1] + section.rect[3] - (second.rect[1] + second.rect[3]) >= 4, (section.rect, second.rect))

section = Section("Telemetry", Box(50, 20), advanced=(Box(50, 20),))
surface = surface_for(Column(section), (300, 200))
with recording_text() as calls:
    bmp = paint(surface)
links = [call for call in calls if call[0].startswith("ADVANCED")]
if links:
    left, right, middle = text_span(links[0])
    shade = strongest(bmp, (left, middle - 6, right - left, 12))
    check("the ADVANCED link is CYAN and bold, as in the mockup (item 98)",
          links[0][2] >= 700 and close(shade, T.cyan), (links[0][:3], shade))
else:
    check("the ADVANCED link is CYAN and bold, as in the mockup (item 98)", False, "no link drawn")

plain_row, advanced_row = Box(50, 20), Box(50, 20)
section = Section("Telemetry", plain_row, advanced=(advanced_row,))
surface = surface_for(Column(section), (300, 200))
section_links = []
with recording_text() as calls:
    paint(surface)
section_links = [call for call in calls if call[0].startswith("ADVANCED")]
if section_links:
    left, right, middle = text_span(section_links[0])
    click(surface, (left + right) / 2, middle)
check("expanded, the first advanced row is spaced from the last plain row too (item 100)",
      section.expanded and advanced_row.rect[1] - (plain_row.rect[1] + plain_row.rect[3]) >= 4,
      (plain_row.rect, advanced_row.rect))

wide = Tabs([("A", Box(400, 50))])
check("a Tabs is at least as wide as its widest page (item 99)", wide.measure(MP, 1000)[0] >= 400,
      wide.measure(MP, 1000))

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
