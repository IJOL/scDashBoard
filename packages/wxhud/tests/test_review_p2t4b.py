r"""Acceptance tests for the review of commit f9704a3, the fixes to the wxhud
table (plan 2 task 4, second round).

Written by the reviewer before the fixes: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong). No check shows a window, touches the
clipboard, the tray or an OS dialog; no text width is assumed (the header's
height comes from the table's own natural height, a row is 20 px as the
plan says), colours are RGB, and no check reads a private attribute or an
exact scroll amount.

The screen these checks look at is the one the window shows: a full paint
once, then after every step only the dirty box (rounded outward to whole
pixels, as SurfaceWindow does at scale 1) is repainted with that region and
pasted over the pixels already there. A missed invalidation shows as pixels
that differ from a fresh full paint of the same state.

Rules these checks pin:
- A set_rows during a rename repaints every row it moves. Renaming k1 on
  a 30-row table of max_rows=5, wheeled three notches so k1 is out of view,
  a set_rows that changes one cell of a row in view leaves every row drawn
  where it was (the scroll is unchanged), the screen equals a full paint,
  the changed cell is drawn and the rename stays open on k1. A set_rows
  that swaps the renamed k1 with k29 mid-rename leaves the screen equal to
  a full paint, the rename open on k1 with its field focused, inside the
  rows' viewport and on k1's row (k1's own Size cell drawn on the field's
  row). Wheeled two notches, renaming the row in slot 1 with the pointer
  resting on slot 3, a set_rows that swaps the renamed row with the one
  below it leaves the screen equal to a full paint, and so does the next
  move one slot up; the rename stays open on the renamed row.
- A focus with no selection still brings the table into an enclosing
  ScrollView. A 5-row table below a 150 px ScrollView's fold: Tab into it,
  or surface.focus(table), focuses it and leaves part of it inside the
  view; with k3 selected, Tab brings k3's row into the view. Tab into an
  unselected table whose rows are wheeled two notches moves no row.
- A press still moves no row (item 165): a click on a row of an unselected
  12-row table whose header is scrolled above a ScrollView's top selects
  the row drawn under the pointer, leaves the view's offset alone and moves
  no row; a click on a wheeled, unfocused 30-row table of max_rows=5 whose
  selected k20 is below its rows' viewport selects and activates the row
  drawn under the pointer and moves no row.
- The hover follows every scroll of the rows, not only a wheel or a
  layout. The pointer resting on slot 2 of the table wheeled five notches:
  after Up from the top slot's selected row, after Home, after Escape ends
  a rename whose row three more notches took out of view while a row far
  above is selected (item 255: a renamed row still on screen does not
  move), and after start_rename of a row above the viewport, each of which
  scrolls the rows, a move one slot down leaves the screen equal to a full
  paint.

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t4b.py
"""

import contextlib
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
        frames = list(traceback.extract_tb(error.__traceback__))
        here = [frame.lineno for frame in frames if Path(frame.filename).name == Path(__file__).name]
        where = f"test line {here[-1]}" if here else ""
        last = frames[-1] if frames else None
        origin = f"{Path(last.filename).name}:{last.lineno}" if last is not None else ""
        check(f"{title}: runs without raising", False,
              f"{type(error).__name__}: {error} ({where}, raised at {origin})")


import wx  # noqa: E402

import wxhud  # noqa: E402
from wxhud import painter as painter_module  # noqa: E402
from wxhud.events import KeyEvent, MouseEvent  # noqa: E402
from wxhud.layout import Column  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.table import Table, TableColumn  # noqa: E402
from wxhud.testing import ensure_app, paint, render  # noqa: E402
from wxhud.widget import Widget  # noqa: E402

ensure_app()

TextField = getattr(wxhud, "TextField", None)
MP = measuring_painter()
ROW = 20

# Name spans 220 px of a 400 px table at x = 10: x = 170 is blank in every
# row (the names are short) and far from the actions at the right end.
SAMPLE_X = 170


# -- scaffolding ----------------------------------------------------------------------------------

class Board(Widget):
    """Places each (widget, x, y, w, h) of `spots` at that rect."""

    def __init__(self, *spots):
        super().__init__()
        self.spots = spots
        for spot in spots:
            self.add(spot[0])

    def layout(self, x, y, w, h):
        self.rect = (x, y, w, h)
        for widget, sx, sy, sw, sh in self.spots:
            widget.layout(sx, sy, sw, sh)


class Focusable(Widget):
    """Another focusable widget, somewhere else on the surface."""

    focusable = True


class Spacer(Widget):
    """Fixed-height room in a Column."""

    def __init__(self, height):
        super().__init__()
        self.height = height

    def measure(self, painter, width):
        return (float(width), float(self.height))


def surface_for(root, size):
    surface = Surface(root)
    surface.resize(*size)
    return surface


def move(surface, x, y):
    surface.dispatch_mouse(MouseEvent("move", float(x), float(y)))


def click(surface, x, y):
    move(surface, x, y)
    surface.dispatch_mouse(MouseEvent("down", float(x), float(y)))
    surface.dispatch_mouse(MouseEvent("up", float(x), float(y)))


def wheel(surface, x, y, notches):
    """One wheel event per notch, negative downwards."""
    for _ in range(abs(int(notches))):
        surface.dispatch_mouse(MouseEvent("wheel", float(x), float(y), wheel=1 if notches > 0 else -1))


def press(surface, key, *mods):
    surface.dispatch_key(KeyEvent(key, mods=frozenset(mods)))


def type_text(surface, text):
    for char in text:
        surface.dispatch_key(KeyEvent("char", char=char))


def intersects(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def inside(rect, outer, tol=1.0):
    x, y, w, h = rect
    ox, oy, ow, oh = outer
    return x >= ox - tol and y >= oy - tol and x + w <= ox + ow + tol and y + h <= oy + oh + tol


@contextlib.contextmanager
def recording():
    """Record every Painter.text call as {s, x, y}, whatever the parameters
    are called."""
    texts = []
    original = painter_module.Painter.text
    names = list(inspect.signature(original).parameters)[1:]

    def text(self, *args, **kwargs):
        bound = inspect.signature(original).bind(self, *args, **kwargs)
        bound.apply_defaults()
        values = [bound.arguments.get(name) for name in names] + [None] * 3
        texts.append(dict(x=values[0], y=values[1], s=values[2]))
        return original(self, *args, **kwargs)

    painter_module.Painter.text = text
    try:
        yield texts
    finally:
        painter_module.Painter.text = original


def snapshot(surface):
    """A full paint of the surface, recording its text calls; the dirty
    region pending before it is put back, so a Screen still sees it."""
    pending = surface.dirty
    with recording() as texts:
        bmp = paint(surface)
    surface.dirty = pending
    return bmp.ConvertToImage(), texts


class Screen:
    """What the window shows: a full paint once, then for every flush only
    the dirty box (rounded outward, as SurfaceWindow does at scale 1) is
    repainted with that region and pasted over the old pixels."""

    def __init__(self, surface):
        self.surface = surface
        self.image = paint(surface).ConvertToImage()

    def flush(self):
        region = self.surface.dirty
        if region is None:
            return None
        w, h = (int(v) for v in self.surface.size)
        x0 = max(0, math.floor(region[0]))
        y0 = max(0, math.floor(region[1]))
        x1 = min(w, math.ceil(region[0] + region[2]))
        y1 = min(h, math.ceil(region[1] + region[3]))
        if x1 <= x0 or y1 <= y0:
            self.surface.dirty = None
            return None
        box = (x0, y0, x1 - x0, y1 - y0)
        bmp = render(lambda p: self.surface.paint(p, region=box), self.surface.size, theme=self.surface.theme)
        self.image.Paste(bmp.ConvertToImage().GetSubImage(wx.Rect(*box)), x0, y0)
        return box

    def stale(self):
        """(count, bbox) of the screen pixels that differ from a fresh full
        paint; the dirty region pending before it is put back."""
        pending = self.surface.dirty
        fresh = paint(self.surface).ConvertToImage()
        self.surface.dirty = pending
        a = bytes(self.image.GetData())
        b = bytes(fresh.GetData())
        if a == b:
            return 0, None
        w = int(self.surface.size[0])
        n = 0
        x0 = y0 = 10 ** 9
        x1 = y1 = -1
        for i in range(0, len(a), 3):
            if a[i:i + 3] != b[i:i + 3]:
                n += 1
                x, y = (i // 3) % w, (i // 3) // w
                x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x), max(y1, y)
        return n, (x0, y0, x1 - x0 + 1, y1 - y0 + 1)


def header_height(columns, width, **kwargs):
    """The header's height: a one-row table's natural height less one row."""
    return Table(columns, [("probe", ["x"] * len(columns))], **kwargs).measure(MP, width)[1] - ROW


def name_cols():
    return [TableColumn("Name", flex=2), TableColumn("Size", width=70, align="r"), TableColumn("State", flex=1)]


def name_rows(n):
    return [(f"k{i}", [f"row {i:02d}", f"{i} MB", "idle"]) for i in range(n)]


def key_of(row_text):
    return None if row_text is None else "k" + str(int(row_text[4:]))


def row_texts(texts):
    """{row text: baseline} of every "row NN" text drawn."""
    return {c["s"]: c["y"] for c in texts if isinstance(c["s"], str) and c["s"].startswith("row ")}


def row_in_band(texts, top):
    """The one "row NN" text drawn with its baseline in (top, top + ROW], or None."""
    found = [c["s"] for c in texts if isinstance(c["s"], str) and c["s"].startswith("row ")
             and top < c["y"] <= top + ROW]
    return found[0] if len(found) == 1 else None


class Scrolled:
    """A 30-row table of max_rows=5 at (10, 10), 400 wide, on a surface
    with another focusable widget below it."""

    def __init__(self, rows=30):
        self.log = {"select": [], "activate": [], "rename": []}
        self.table = Table(name_cols(), name_rows(rows), on_select=self.log["select"].append,
                           on_activate=self.log["activate"].append,
                           on_rename=lambda key, text: self.log["rename"].append((key, text)), max_rows=5)
        self.header = header_height(name_cols(), 400, max_rows=5)
        self.height = self.table.measure(MP, 400)[1]
        self.other = Focusable()
        self.board = Board((self.table, 10, 10, 400, self.height),
                           (self.other, 10, 10 + self.height + 40, 60, 20))
        self.surface = surface_for(self.board, (420, self.height + 100))
        self.view_top = 10 + self.header
        self.view_bottom = 10 + self.height

    def slot_top(self, i):
        return self.view_top + i * ROW

    def slot_mid(self, i):
        return self.slot_top(i) + ROW / 2

    def drawn_rows(self, texts):
        """{row text: baseline} of the rows drawn with their baseline inside
        the rows' viewport."""
        return {s: y for s, y in row_texts(texts).items() if self.view_top < y <= self.view_bottom}

    def row_in_slot(self, texts, i):
        return row_in_band(texts, self.slot_top(i))


def stale_detail(screen):
    n, bbox = screen.stale()
    return n, f"{n} stale px, bbox {bbox}"


# 1. A set_rows during a rename repaints every row it moves ---------------------------------------------

def rename_update_keeps_rows():
    s = Scrolled()
    screen = Screen(s.surface)
    s.table.start_rename("k1")
    screen.flush()
    wheel(s.surface, SAMPLE_X, s.slot_mid(3), -3)
    screen.flush()
    _image, texts = snapshot(s.surface)
    before = s.drawn_rows(texts)
    target = s.row_in_slot(texts, 2)
    check("(precondition) renaming k1 and wheeling three notches takes k1 out of view, a row in slot 2",
          s.table.renaming == "k1" and "row 01" not in before and "row 00" not in before and target is not None,
          (s.table.renaming, sorted(before), target))
    if target is None:
        return
    index = int(target[4:])
    rows = name_rows(30)
    rows[index] = (f"k{index}", [target, "999 MB", "idle"])
    s.table.set_rows(rows)
    screen.flush()
    _image, texts = snapshot(s.surface)
    after = s.drawn_rows(texts)
    check("a set_rows changing one cell of a row in view mid-rename leaves every row drawn where it was "
          "(the scroll is unchanged)", after == before, (sorted(before.items())[:2], sorted(after.items())[:2]))
    n, detail = stale_detail(screen)
    check("... and the screen repainted region by region equals a full paint", n == 0, detail)
    check("... and the changed cell is drawn", any(c["s"] == "999 MB" for c in texts))
    check("... and the rename stays open on k1", s.table.renaming == "k1", s.table.renaming)


def rename_swap():
    s = Scrolled()
    screen = Screen(s.surface)
    s.table.start_rename("k1")
    screen.flush()
    field = s.surface.focused
    type_text(s.surface, "Draft")
    screen.flush()
    check("(precondition) start_rename focuses a TextField",
          TextField is not None and isinstance(field, TextField) and s.table.renaming == "k1",
          (type(field).__name__, s.table.renaming))
    rows = name_rows(30)
    rows[1], rows[29] = rows[29], rows[1]
    s.table.set_rows(rows)
    screen.flush()
    n, detail = stale_detail(screen)
    check("a set_rows swapping the renamed k1 with k29 mid-rename: the screen repainted region by region "
          "equals a full paint", n == 0, detail)
    check("... and the rename stays open on k1, its field focused",
          s.table.renaming == "k1" and field is not None and s.surface.focused is field,
          (s.table.renaming, type(s.surface.focused).__name__))
    viewport = (10, s.view_top, 400, s.view_bottom - s.view_top)
    _image, texts = snapshot(s.surface)
    fy, fh = field.rect[1], field.rect[3]
    own = [c["y"] for c in texts if c["s"] == "1 MB"]  # k1's own Size cell
    check("... and its field is inside the rows' viewport, on k1's row (k1's Size cell drawn on the field's row)",
          inside(field.rect, viewport) and any(fy < y <= fy + fh for y in own), (field.rect, viewport, own))

    # the renamed row and the one below it swap under a resting pointer:
    # whatever the rows do, the next move must repaint the hover it leaves
    s = Scrolled()
    screen = Screen(s.surface)
    wheel(s.surface, SAMPLE_X, s.slot_mid(3), -2)
    screen.flush()
    _image, texts = snapshot(s.surface)
    target = s.row_in_slot(texts, 1)
    check("(precondition) two wheel notches leave a row in slot 1", target is not None, target)
    if target is None:
        return
    index = int(target[4:])
    s.table.start_rename(key_of(target))
    move(s.surface, SAMPLE_X, s.slot_mid(3))
    screen.flush()
    rows = name_rows(30)
    rows[index], rows[index + 1] = rows[index + 1], rows[index]
    s.table.set_rows(rows)
    screen.flush()
    n, detail = stale_detail(screen)
    check("a set_rows swapping the renamed row with the one below it, the pointer resting over the table: the "
          "screen equals a full paint", n == 0, detail)
    move(s.surface, SAMPLE_X, s.slot_mid(2))
    screen.flush()
    n, detail = stale_detail(screen)
    check("... and after the pointer moves one slot up, the screen still equals a full paint", n == 0, detail)
    check("... and the rename stays open on the renamed row", s.table.renaming == key_of(target),
          (s.table.renaming, key_of(target)))


# 2. A focus with no selection brings the table into an enclosing ScrollView --------------------------------

def fold_scene(select=None):
    """A 5-row table below a 150 px ScrollView's fold, a focusable above it."""
    table = Table(name_cols(), name_rows(5))
    first = Focusable()
    view = ScrollView(Column(Spacer(20), first, Spacer(300), table))
    surface = surface_for(Board((view, 10, 10, 400, 150)), (420, 200))
    if select is not None:
        table.select(select)
    return table, first, view, surface


def focus_into_view():
    table, first, view, surface = fold_scene()
    check("(precondition) the table lies entirely below the view's fold", not intersects(table.rect, view.rect),
          (table.rect, view.rect))
    surface.focus(first)
    press(surface, "tab")
    check("(precondition) Tab from the widget above focuses the table", surface.focused is table,
          type(surface.focused).__name__)
    check("Tab into an unselected table below a ScrollView's fold brings the table into the view",
          intersects(table.rect, view.rect), (table.rect, view.rect, view.offset))

    table, first, view, surface = fold_scene()
    surface.focus(table)
    check("surface.focus(table) with no selection brings the table into the view",
          surface.focused is table and intersects(table.rect, view.rect),
          (surface.focused is table, table.rect, view.rect, view.offset))

    table, first, view, surface = fold_scene(select="k3")
    surface.focus(first)
    press(surface, "tab")
    _image, texts = snapshot(surface)
    where = row_texts(texts).get("row 03")
    top, bottom = view.rect[1], view.rect[1] + view.rect[3]
    check("Tab into a table whose k3 is selected still brings k3's row into the view",
          surface.focused is table and where is not None and top + ROW / 2 < where <= bottom,
          (where, (top, bottom), view.offset))

    s = Scrolled()
    wheel(s.surface, SAMPLE_X, s.slot_mid(3), -2)
    _image, texts = snapshot(s.surface)
    before = s.drawn_rows(texts)
    s.surface.focus(s.other)
    press(s.surface, "tab")
    _image, texts = snapshot(s.surface)
    check("(precondition) Tab focuses the wheeled, unselected table", s.surface.focused is s.table,
          type(s.surface.focused).__name__)
    check("Tab into an unselected table whose rows are wheeled moves no row", s.drawn_rows(texts) == before,
          (sorted(before.items())[:2], sorted(s.drawn_rows(texts).items())[:2]))


def press_moves_nothing():
    selects = []
    table = Table(name_cols(), name_rows(12), on_select=selects.append)
    view = ScrollView(Column(Spacer(200), table))
    surface = surface_for(Board((view, 10, 10, 400, 150)), (420, 200))
    view.scroll_to(view.max_offset())
    header = header_height(name_cols(), 400)
    rows_top = table.rect[1] + header
    view_mid = view.rect[1] + view.rect[3] / 2
    slot = int((view_mid - rows_top) // ROW)
    band = rows_top + slot * ROW
    _image, texts = snapshot(surface)
    under = row_in_band(texts, band)
    before = row_texts(texts)
    offset = view.offset
    check("(precondition) the unselected table's header is above the view, a row drawn mid-view",
          table.rect[1] + header <= view.rect[1] and under is not None and table.selected is None
          and surface.focused is not table, (table.rect, view.rect, under))
    if under is None:
        return
    click(surface, SAMPLE_X, band + ROW / 2)
    _image, texts = snapshot(surface)
    check("a click on a row of an unselected table whose header is above a ScrollView's top selects the row "
          "drawn under the pointer (item 165)", selects == [key_of(under)] and table.selected == key_of(under),
          (key_of(under), selects))
    check("... and leaves the view's offset alone (item 165)", view.offset == offset, (offset, view.offset))
    check("... and moves no row (item 165)", row_texts(texts) == before,
          (sorted(before.items())[:2], sorted(row_texts(texts).items())[:2]))

    s = Scrolled()
    s.table.select("k20")
    wheel(s.surface, SAMPLE_X, s.slot_mid(3), -2)
    _image, texts = snapshot(s.surface)
    under = s.row_in_slot(texts, 2)
    before = s.drawn_rows(texts)
    check("(precondition) the wheeled, unfocused table has k20 selected below its rows' viewport",
          s.table.selected == "k20" and "row 20" not in before and under is not None
          and s.surface.focused is not s.table, (s.table.selected, sorted(before), under))
    if under is None:
        return
    click(s.surface, SAMPLE_X, s.slot_mid(2))
    _image, texts = snapshot(s.surface)
    key = key_of(under)
    check("with k20 selected below the rows' viewport, a click selects and activates the row drawn under "
          "the pointer (item 165)",
          s.log["select"] == [key] and s.log["activate"] == [key] and s.table.selected == key,
          (key, s.log["select"], s.log["activate"]))
    check("... and moves no row (item 165)", s.drawn_rows(texts) == before,
          (sorted(before.items())[:2], sorted(s.drawn_rows(texts).items())[:2]))


# 3. The hover follows every scroll of the rows ------------------------------------------------------------

def wheeled_with_pointer():
    """A Scrolled table, the pointer resting on slot 2, wheeled five notches;
    returns (scene, screen, texts of a full paint)."""
    s = Scrolled()
    screen = Screen(s.surface)
    move(s.surface, SAMPLE_X, s.slot_mid(2))
    screen.flush()
    wheel(s.surface, SAMPLE_X, s.slot_mid(2), -5)
    screen.flush()
    _image, texts = snapshot(s.surface)
    return s, screen, texts


def move_after(s, screen, before, what):
    """The rows must have moved since `before`; then a move one slot down
    must leave the screen equal to a full paint."""
    _image, texts = snapshot(s.surface)
    check(f"(precondition) {what} scrolls the rows", s.drawn_rows(texts) != before,
          sorted(s.drawn_rows(texts))[:2])
    move(s.surface, SAMPLE_X, s.slot_mid(3))
    screen.flush()
    n, detail = stale_detail(screen)
    check(f"after {what} scrolls the rows under a still pointer, a move one slot down leaves the screen equal "
          "to a full paint", n == 0, detail)


def hover_after_scrolls():
    s, screen, texts = wheeled_with_pointer()
    before = s.drawn_rows(texts)
    s.surface.focus(s.table)
    screen.flush()
    top = key_of(s.row_in_slot(texts, 0))
    s.table.select(top)
    screen.flush()
    press(s.surface, "up")
    screen.flush()
    move_after(s, screen, before, "Up from the top slot's selected row")

    s, screen, texts = wheeled_with_pointer()
    before = s.drawn_rows(texts)
    s.surface.focus(s.table)
    s.table.select(key_of(s.row_in_slot(texts, 4)))
    screen.flush()
    press(s.surface, "home")
    screen.flush()
    move_after(s, screen, before, "Home")

    s, screen, texts = wheeled_with_pointer()
    s.table.select("k2")
    screen.flush()
    target = key_of(s.row_in_slot(texts, 3))
    s.table.start_rename(target)
    screen.flush()
    check("(precondition) a rename of a row in view opens and moves no row",
          s.table.renaming == target and s.drawn_rows(snapshot(s.surface)[1]).keys() <= s.drawn_rows(texts).keys(),
          (s.table.renaming, target))
    # item 255: Escape leaves a renamed row that is on screen where it is, so
    # three more notches first take the renamed row out of view: the Escape
    # that brings it back is what scrolls the rows here
    wheel(s.surface, SAMPLE_X, s.slot_mid(2), -3)
    screen.flush()
    _image, texts = snapshot(s.surface)
    before = s.drawn_rows(texts)
    check("(precondition) three more wheel notches take the renamed row out of view, the rename still open",
          s.table.renaming == target and f"row {int(target[1:]):02d}" not in before,
          (s.table.renaming, sorted(before)))
    press(s.surface, "escape")
    screen.flush()
    check("(precondition) Escape ends the rename and leaves the focus on the table",
          s.table.renaming is None and s.surface.focused is s.table,
          (s.table.renaming, type(s.surface.focused).__name__))
    move_after(s, screen, before, "Escape from a rename whose row the wheel took out of view, while k2, far above, "
               "is selected")

    s, screen, texts = wheeled_with_pointer()
    before = s.drawn_rows(texts)
    s.table.start_rename("k0")
    screen.flush()
    check("(precondition) start_rename of k0, above the viewport, opens", s.table.renaming == "k0",
          s.table.renaming)
    move_after(s, screen, before, "start_rename of a row above the viewport")


section("1 set_rows mid-rename keeps the rows", rename_update_keeps_rows)
section("1 set_rows swap mid-rename", rename_swap)
section("2 focus brings the table into view", focus_into_view)
section("2 a press moves nothing", press_moves_nothing)
section("3 hover after scrolls", hover_after_scrolls)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
