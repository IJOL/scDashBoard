r"""Acceptance tests for the review of wxhud plan 2 task 4, the table with
inline rename (review items 165-178).

Written by the reviewer before the fixes: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong). No check shows a window, touches the
clipboard, the tray or an OS dialog; no text width is assumed (the header's
height comes from the table's own natural height, a row is 20 px as the
plan says), colours are RGB, and costs are counted calls, never time.

Rules these checks pin:
- The focus never moves the rows under a press (item 165). On an unfocused
  30-row table of max_rows=5 scrolled two wheel notches, a click on a row
  selects and activates the row drawn under the pointer, and every row
  stays drawn where it was; a click on the action icon drawn under the
  pointer calls that action with that row's key, selects and activates
  nothing, and moves no row; Tab into the scrolled table moves no row. A
  12-row table under a label inside a 150 px ScrollView: a click on its
  row 2 selects and activates k2 and leaves the view's offset alone, also
  when k10, below the view, was selected before (silently, the table not
  focused).
- The rename field is drawn only inside the rows' viewport (item 166):
  renaming k1 and wheeling one notch down leaves the header band exactly
  as it is drawn with no rename; a field whose row is wheeled below the
  viewport draws nothing outside the table's rect; after a set_rows that
  reverses the rows mid-rename, either the rename has ended or the field's
  rect is inside the viewport, and nothing is drawn outside the table.
- Cells are fitted and clipped to their column (item 167): a long text in
  an 80 px column draws one string, a prefix of it ending in the ellipsis
  "\u2026", and no ink past the column's right edge; a long right-aligned
  value in a 60 px column draws no ink before the column's left edge; a
  1.0 bar in a 30 px column draws CYAN inside its column and none past it.
- A paint draws only what its region needs (item 168): after a full paint
  and a set_rows that changes one text cell, painting the surface with
  `surface.dirty` as the region makes the same number of non-empty
  Painter.text calls with 12 rows as with 48, and no more than the number
  of columns plus 2; the changed text is among them. The pointer moving
  from row 0 to row 1 invalidates only rects inside those two rows, and
  together they cover both.
- The hover is the row under the pointer, not a key (item 169): after a
  wheel notch under a still pointer, and after a set_rows that reverses
  the rows under a still pointer, the row slot under the pointer is tinted
  CYAN at 5 % and holds the action icons, and no other slot does.
- An unknown action icon name is a KeyError from the constructor (item
  170); known names construct fine.
- Actions and activation fire on the release over what was pressed (item
  171): a press on an action icon released outside the table calls
  nothing; a press and release on it calls it once with the row's key; a
  row pressed, dragged out of the table and released there activates
  nothing. The action icon under the pointer is drawn CYAN, the others
  DIM.
- The keyboard stays on the table around a rename (item 172): Down while a
  rename is open moves no selection and calls no on_select; after Enter,
  and after Escape, the table holds the focus and Down selects the next
  row.
- Duplicate row keys are a ValueError from the constructor and from
  set_rows (item 173).
- layout() keeps the scroll in range (item 174): after End in a 5-row
  rect, a relayout into a 10-row rect draws a row in each of the 10 row
  slots, the last one "row 29".
- A disabled table draws no hover and starts no rename (item 175): the
  hovered row of a table disabled under the pointer shows no tint and no
  action icons; start_rename leaves renaming None.
- set_rows repaints only rows in view (item 176): a change to a row below
  the viewport, or to one wheeled above it, invalidates nothing; a change
  to a row in view still invalidates inside that row.
- Bar values as Bar takes them (item 177): an identical set_rows with a
  NaN bar (a new float("nan") each time) invalidates nothing; an inf bar
  draws no CYAN fill.
- A title is aligned as its column (item 178): the ink of an "r" column's
  title ends within 2 px of where its cells' ink ends.

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t4.py
"""

import contextlib
import inspect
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
from wxhud import painter as painter_module  # noqa: E402
from wxhud.events import KeyEvent, MouseEvent  # noqa: E402
from wxhud.layout import Column  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.table import Table, TableColumn  # noqa: E402
from wxhud.testing import ensure_app, paint, render  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Label  # noqa: E402

ensure_app()

TextField = getattr(wxhud, "TextField", None)
MP = measuring_painter()
ROW = 20
ELLIPSIS = "\u2026"


# -- scaffolding ----------------------------------------------------------------------------------

class Board(Widget):
    """Places each (widget, x, y, w, h) of `spots` at that rect; a test may
    replace `spots` and lay the tree out again."""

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


def surface_for(root, size, invalidated=None):
    surface = Surface(root, on_invalidate=invalidated.append if invalidated is not None else None)
    surface.resize(*size)
    return surface


def move(surface, x, y):
    surface.dispatch_mouse(MouseEvent("move", float(x), float(y)))


def down(surface, x, y):
    surface.dispatch_mouse(MouseEvent("down", float(x), float(y)))


def up(surface, x, y):
    surface.dispatch_mouse(MouseEvent("up", float(x), float(y)))


def click(surface, x, y):
    move(surface, x, y)
    down(surface, x, y)
    up(surface, x, y)


def wheel(surface, x, y, notches):
    """One wheel event per notch, negative downwards."""
    for _ in range(abs(int(notches))):
        surface.dispatch_mouse(MouseEvent("wheel", float(x), float(y), wheel=1 if notches > 0 else -1))


def press(surface, key, *mods):
    surface.dispatch_key(KeyEvent(key, mods=frozenset(mods)))


def type_text(surface, text):
    for char in text:
        surface.dispatch_key(KeyEvent("char", char=char))


def noop(_key):
    pass


@contextlib.contextmanager
def recording():
    """Record every Painter.text call (s, x, y, size, color, weight, align)
    and every Painter.icon call (cx, cy, name, size, color), whatever the
    parameters are called."""
    texts, icons = [], []
    original_text = painter_module.Painter.text
    text_names = list(inspect.signature(original_text).parameters)[1:]

    def text(self, *args, **kwargs):
        bound = inspect.signature(original_text).bind(self, *args, **kwargs)
        bound.apply_defaults()
        values = [bound.arguments.get(name) for name in text_names]
        values += [None] * (8 - len(values))
        texts.append(dict(x=values[0], y=values[1], s=values[2], size=values[3], color=values[4],
                          weight=values[5], align=values[6]))
        return original_text(self, *args, **kwargs)

    original_icon = painter_module.Painter.icon
    icon_names = list(inspect.signature(original_icon).parameters)[1:]

    def icon(self, *args, **kwargs):
        bound = inspect.signature(original_icon).bind(self, *args, **kwargs)
        bound.apply_defaults()
        values = [bound.arguments.get(name) for name in icon_names]
        icons.append(dict(cx=values[0], cy=values[1], name=values[2], size=values[3], color=values[4]))
        return original_icon(self, *args, **kwargs)

    painter_module.Painter.text = text
    painter_module.Painter.icon = icon
    try:
        yield texts, icons
    finally:
        painter_module.Painter.text = original_text
        painter_module.Painter.icon = original_icon


def snapshot(surface):
    """Paint the whole surface; return (image, texts, icons)."""
    with recording() as (texts, icons):
        bmp = paint(surface)
    return bmp.ConvertToImage(), texts, icons


def rgb(image, x, y):
    return (image.GetRed(int(x), int(y)), image.GetGreen(int(x), int(y)), image.GetBlue(int(x), int(y)))


def near(a, b, tol):
    return all(abs(a[i] - b[i]) <= tol for i in range(3))


def blend(colour, alpha):
    """`colour` at `alpha` (as the painter quantises it) over the background."""
    a = round(alpha * 255) / 255
    return tuple(round(T.background[i] + (colour[i] - T.background[i]) * a) for i in range(3))


def same_colour(colour, ref):
    if colour is None:
        return False
    colour = tuple(colour)
    return colour[:3] == tuple(ref) and (len(colour) == 3 or colour[3] == 255)


def block(image, x, y, w, h, colour, tol=3):
    """Whether every pixel of the block is within `tol` of `colour`."""
    return all(near(rgb(image, px, py), colour, tol) for py in range(y, y + h) for px in range(x, x + w))


def ink(image, x0, x1, y0, y1, tol=24):
    """The (x, y) of the pixels in [x0, x1) x [y0, y1) that are not the
    background (any channel more than `tol` away)."""
    return [(px, py) for py in range(int(y0), int(y1)) for px in range(int(x0), int(x1))
            if not near(rgb(image, px, py), T.background, tol)]


def count_px(image, x0, x1, y0, y1, colour, tol):
    return sum(1 for py in range(int(y0), int(y1)) for px in range(int(x0), int(x1))
               if near(rgb(image, px, py), colour, tol))


def outside_ink(image, surface, rect):
    """Pixels of the surface outside `rect` that are not the background."""
    rx, ry, rw, rh = rect
    width, height = (int(v) for v in surface.size)
    return [(px, py) for py in range(height) for px in range(width)
            if not (rx <= px < rx + rw and ry <= py < ry + rh) and rgb(image, px, py) != T.background]


def calls_for(texts, s):
    return [call for call in texts if call["s"] == s]


def inside(rect, outer, tol=1.0):
    x, y, w, h = rect
    ox, oy, ow, oh = outer
    return x >= ox - tol and y >= oy - tol and x + w <= ox + ow + tol and y + h <= oy + oh + tol


def union(rects):
    left = min(r[0] for r in rects)
    top = min(r[1] for r in rects)
    right = max(r[0] + r[2] for r in rects)
    bottom = max(r[1] + r[3] for r in rects)
    return (left, top, right - left, bottom - top)


def header_height(columns, width, **kwargs):
    """The header's height: a one-row table's natural height less one row."""
    return Table(columns, [("probe", ["x"] * len(columns))], **kwargs).measure(MP, width)[1] - ROW


def name_cols():
    return [TableColumn("Name", flex=2), TableColumn("Size", width=70, align="r"), TableColumn("State", flex=1)]


def name_rows(n):
    return [(f"k{i}", [f"row {i:02d}", f"{i} MB", "idle"]) for i in range(n)]


def is_field(widget):
    return TextField is not None and isinstance(widget, TextField)


HOV = blend(T.cyan, 0.05)
SEL = blend(T.cyan, 0.10)

# Name spans 220 px of a 400 px table at x = 10: x = 170 is blank in every
# row (the names are short) and far from the actions at the right end.
SAMPLE_X = 170


class Scrolled:
    """A 30-row table of max_rows=5 at (10, 10), 400 wide, on a surface
    with another focusable widget below it."""

    def __init__(self, rows=30, actions=(), **kwargs):
        self.log = {"select": [], "activate": [], "play": [], "delete": []}
        kwargs.setdefault("max_rows", 5)
        self.table = Table(name_cols(), name_rows(rows), on_select=self.log["select"].append,
                           on_activate=self.log["activate"].append,
                           actions=tuple((name, self.log[name].append) for name in actions), **kwargs)
        self.header = header_height(name_cols(), 400, max_rows=kwargs["max_rows"])
        self.height = self.table.measure(MP, 400)[1]
        self.other = Focusable()
        self.board = Board((self.table, 10, 10, 400, self.height),
                           (self.other, 10, 10 + self.height + 40, 60, 20))
        self.invalidated = []
        self.surface = surface_for(self.board, (420, self.height + 100), self.invalidated)
        self.view_top = 10 + self.header
        self.view_bottom = 10 + self.height

    def slot_mid(self, i):
        return self.view_top + i * ROW + ROW / 2

    def slot_band(self, i):
        return (10, self.view_top + i * ROW, 400, ROW)

    def drawn_rows(self, texts):
        """{row text: baseline} of the rows drawn with their baseline inside
        the viewport."""
        return {c["s"]: c["y"] for c in texts
                if isinstance(c["s"], str) and c["s"].startswith("row ")
                and self.view_top < c["y"] <= self.view_bottom}

    def row_in_slot(self, texts, i):
        """The row text drawn in slot i, or None."""
        top = self.view_top + i * ROW
        found = [c["s"] for c in texts if isinstance(c["s"], str) and c["s"].startswith("row ")
                 and top < c["y"] <= top + ROW]
        return found[0] if len(found) == 1 else None


def key_of(row_text):
    return None if row_text is None else "k" + str(int(row_text[4:]))


def icons_in_slots(icons, scrolled, slots=5):
    """{slot: [icons]} by each icon's centre."""
    found = {}
    for icon in icons:
        for i in range(slots):
            top = scrolled.view_top + i * ROW
            if top <= icon["cy"] < top + ROW:
                found.setdefault(i, []).append(icon)
    return found


# 165. The focus moves no row under a press ----------------------------------------------------------

def focus_scroll():
    s = Scrolled()
    wheel(s.surface, SAMPLE_X, s.slot_mid(3), -2)
    _image, texts, _icons = snapshot(s.surface)
    under = s.row_in_slot(texts, 2)
    before = s.drawn_rows(texts)
    check("(precondition) two wheel notches scroll the unfocused table",
          under is not None and under != "row 02" and s.surface.focused is not s.table, (under, s.surface.focused))
    click(s.surface, SAMPLE_X, s.slot_mid(2))
    _image, texts, _icons = snapshot(s.surface)
    key = key_of(under)
    check("a click on a scrolled, unfocused table selects and activates the row drawn under the pointer "
          "(item 165)",
          s.log["select"] == [key] and s.log["activate"] == [key] and s.table.selected == key,
          (key, s.log["select"], s.log["activate"]))
    check("... and the focus it brings moves no row (item 165)", s.drawn_rows(texts) == before,
          (sorted(before.items())[:2], sorted(s.drawn_rows(texts).items())[:2]))

    s = Scrolled(actions=("play",))
    wheel(s.surface, SAMPLE_X, s.slot_mid(3), -2)
    move(s.surface, SAMPLE_X, s.slot_mid(2))
    _image, texts, icons = snapshot(s.surface)
    under = s.row_in_slot(texts, 2)
    before = s.drawn_rows(texts)
    mine = icons_in_slots(icons, s).get(2, [])
    check("(precondition) the hovered row of the scrolled table shows its action", len(mine) == 1, len(mine))
    if mine:
        click(s.surface, mine[0]["cx"], mine[0]["cy"])
        _image, texts, _icons = snapshot(s.surface)
        check("a click on the action icon drawn under the pointer calls it with that row's key (item 165)",
              s.log["play"] == [key_of(under)], (key_of(under), s.log["play"]))
        check("... and selects and activates nothing (item 165)",
              s.log["select"] == [] and s.log["activate"] == [], (s.log["select"], s.log["activate"]))
        check("... and moves no row (item 165)", s.drawn_rows(texts) == before,
              (sorted(before.items())[:2], sorted(s.drawn_rows(texts).items())[:2]))

    s = Scrolled()
    wheel(s.surface, SAMPLE_X, s.slot_mid(3), -2)
    _image, texts, _icons = snapshot(s.surface)
    before = s.drawn_rows(texts)
    s.surface.focus(s.other)
    press(s.surface, "tab")
    check("(precondition) Tab from the other widget focuses the table", s.surface.focused is s.table,
          type(s.surface.focused).__name__)
    _image, texts, _icons = snapshot(s.surface)
    check("Tab into a scrolled table moves no row (item 165)", s.drawn_rows(texts) == before,
          (sorted(before.items())[:2], sorted(s.drawn_rows(texts).items())[:2]))

    selects, activates = [], []
    table = Table(name_cols(), name_rows(12), on_select=selects.append, on_activate=activates.append)
    view = ScrollView(Column(Label("SECTION"), table))
    surface = surface_for(Board((view, 10, 10, 400, 150)), (420, 200))
    header = header_height(name_cols(), 400)
    y = table.rect[1] + header + 2 * ROW + ROW / 2
    check("(precondition) the 12-row table is taller than the 150 px view and its row 2 is in view",
          table.rect[3] > 150 and 10 <= y < 160, (table.rect, y))
    offset = view.offset
    click(surface, SAMPLE_X, y)
    check("a click on row 2 of a tall table inside a ScrollView selects and activates k2 (item 165)",
          selects == ["k2"] and activates == ["k2"], (selects, activates))
    check("... and leaves the view's offset alone (item 165)", view.offset == offset, (offset, view.offset))

    # the same with a selected row below the view: the press must not
    # bring that row in first
    selects, activates = [], []
    table = Table(name_cols(), name_rows(12), on_select=selects.append, on_activate=activates.append)
    view = ScrollView(Column(Label("SECTION"), table))
    surface = surface_for(Board((view, 10, 10, 400, 150)), (420, 200))
    table.select("k10")
    y = table.rect[1] + header + 2 * ROW + ROW / 2
    check("(precondition) the selected k10 is below the view, row 2 in it",
          table.rect[1] + header + 10 * ROW > 160 and 10 <= y < 160 and surface.focused is not table,
          (table.rect, y))
    offset = view.offset
    click(surface, SAMPLE_X, y)
    check("with k10 selected below the view, a click on row 2 selects and activates k2 (item 165)",
          selects == ["k2"] and activates == ["k2"], (selects, activates))
    check("... and leaves the view's offset alone (item 165)", view.offset == offset, (offset, view.offset))


# 166. The rename field only inside the viewport -------------------------------------------------------

def rename_field_clipped():
    s = Scrolled()
    image, _texts, _icons = snapshot(s.surface)
    band = (10, 10, 400, int(s.header))
    rest = [rgb(image, px, py) for py in range(band[1], band[1] + band[3]) for px in range(band[0], band[0] + band[2])]
    s.table.start_rename("k1")
    field = s.surface.focused
    check("(precondition) start_rename focuses a TextField", is_field(field) and s.table.renaming == "k1",
          (type(field).__name__, s.table.renaming))
    wheel(s.surface, SAMPLE_X, s.slot_mid(3), -1)
    image, _texts, _icons = snapshot(s.surface)
    now = [rgb(image, px, py) for py in range(band[1], band[1] + band[3]) for px in range(band[0], band[0] + band[2])]
    changed = sum(1 for a, b in zip(rest, now) if a != b)
    check("renaming k1 and wheeling one notch down leaves the header band as it is drawn with no rename "
          "(item 166)", changed == 0, f"{changed} pixels differ; field rect {getattr(field, 'rect', None)}")

    s = Scrolled()
    wheel(s.surface, SAMPLE_X, s.slot_mid(3), -2)
    _image, texts, _icons = snapshot(s.surface)
    target = key_of(s.row_in_slot(texts, 2))
    s.table.start_rename(target)
    field = s.surface.focused
    wheel(s.surface, SAMPLE_X, s.slot_mid(4), 2)
    image, _texts, _icons = snapshot(s.surface)
    stray = outside_ink(image, s.surface, s.table.rect)
    check("a rename field wheeled below the viewport draws nothing outside the table (item 166)",
          is_field(field) and stray == [], (type(field).__name__, getattr(field, "rect", None), stray[:4]))

    s = Scrolled()
    s.table.start_rename("k1")
    field = s.surface.focused
    type_text(s.surface, "Draft")
    s.table.set_rows(list(reversed(name_rows(30))))
    viewport = (10, s.view_top, 400, s.view_bottom - s.view_top)
    kept = s.table.renaming is None or (field is not None and inside(field.rect, viewport))
    check("after a set_rows that reverses the rows mid-rename, the rename has ended or its field is inside "
          "the viewport (item 166)", kept, (s.table.renaming, getattr(field, "rect", None), viewport))
    image, _texts, _icons = snapshot(s.surface)
    stray = outside_ink(image, s.surface, s.table.rect)
    check("... and nothing is drawn outside the table (item 166)", stray == [], stray[:4])


# 167. Cells fitted and clipped -----------------------------------------------------------------------

def cells_fitted():
    long_text = "a very long name that does not fit at all in eighty pixels"
    columns = [TableColumn("Name", width=80), TableColumn("Next", width=80)]
    table = Table(columns, [("k", [long_text, ""])])
    header = header_height(columns, 160)
    height = table.measure(MP, 160)[1]
    surface = surface_for(Board((table, 10, 10, 160, height)), (200, height + 20))
    image, texts, _icons = snapshot(surface)
    top = 10 + header
    past = ink(image, 90, 170, top, top + ROW)
    check("a long text in an 80 px column leaves no ink past the column's edge (item 167)", past == [],
          f"{len(past)} px, first {past[:3]}")
    drawn = [c["s"] for c in texts if c["s"] and top < c["y"] <= top + ROW]
    check("... and draws one string, a prefix of the text ending in the ellipsis (item 167)",
          len(drawn) == 1 and drawn[0].endswith(ELLIPSIS) and drawn[0] != long_text
          and long_text.startswith(drawn[0][:-1]), drawn)

    columns = [TableColumn("Name", width=80), TableColumn("Size", width=60, align="r")]
    table = Table(columns, [("k", ["", "1234567890 1234567890 MB"])])
    height = table.measure(MP, 140)[1]
    surface = surface_for(Board((table, 10, 10, 140, height)), (180, height + 20))
    image, _texts, _icons = snapshot(surface)
    before = ink(image, 10, 90, top, top + ROW)
    check("a long right-aligned value leaves no ink before its column (item 167)", before == [],
          f"{len(before)} px, first {before[:3]}")

    columns = [TableColumn("Hull", width=30, kind="bar"), TableColumn("Next", width=60)]
    table = Table(columns, [("k", [1.0, ""])])
    height = table.measure(MP, 90)[1]
    surface = surface_for(Board((table, 10, 10, 90, height)), (120, height + 20))
    image, _texts, _icons = snapshot(surface)
    beyond = count_px(image, 40, 100, top, top + ROW, T.cyan, 30)
    within = count_px(image, 10, 40, top, top + ROW, T.cyan, 30)
    check("a 1.0 bar in a 30 px column draws no CYAN past the column (item 167)", beyond == 0, beyond)
    check("... and still draws its fill inside the column (item 167)", within > 0, within)


# 168. A paint draws only its region; a hover repaints two rows ------------------------------------------

def group_cols():
    return [TableColumn("Pilot", flex=2), TableColumn("Ship", flex=2), TableColumn("State", flex=2),
            TableColumn("Hull", width=56, kind="bar"), TableColumn("Mission", flex=3),
            TableColumn("Where", flex=3), TableColumn("Shard", width=80), TableColumn("", width=20, kind="dot")]


def group_rows(n):
    return [(f"p{i}", [f"Pilot {i}", "TITAN", "FLYING", 0.85, "Patrol", "Levski", "use1b-010", "ok"])
            for i in range(n)]


def region_paint():
    counts = {}
    for n in (12, 48):
        invalidated = []
        table = Table(group_cols(), group_rows(n))
        height = table.measure(MP, 540)[1]
        surface = surface_for(Board((table, 10, 10, 540, height)), (560, height + 20), invalidated)
        paint(surface)
        rows = group_rows(n)
        rows[5][1][4] = "Escort"
        table.set_rows(rows)
        region = surface.dirty
        if region is None:
            check(f"(precondition) a changed cell leaves a dirty region ({n} rows)", False)
            continue
        with recording() as (texts, _icons):
            render(lambda p: surface.paint(p, region=region), surface.size)
        drawn = [c["s"] for c in texts if c["s"]]
        counts[n] = len(drawn)
        check(f"(precondition) the region paint of {n} rows draws the changed text", "Escort" in drawn, drawn[:8])
    limit = len(group_cols()) + 2
    check("painting the dirty region after one changed cell costs the same with 12 rows as with 48 (item 168)",
          len(counts) == 2 and counts[12] == counts[48], counts)
    check(f"... and no more than {limit} text calls (item 168)",
          len(counts) == 2 and max(counts.values()) <= limit, counts)

    invalidated = []
    table = Table(group_cols(), group_rows(12))
    header = header_height(group_cols(), 540)
    height = table.measure(MP, 540)[1]
    surface = surface_for(Board((table, 10, 10, 540, height)), (560, height + 20), invalidated)
    top = 10 + header
    move(surface, 100, top + 10)
    invalidated.clear()
    move(surface, 100, top + ROW + 10)
    two_rows = (10, top, 540, 2 * ROW)
    ok = (bool(invalidated) and all(inside(r, two_rows) for r in invalidated)
          and inside(two_rows, union(invalidated)))
    check("the pointer moving from row 0 to row 1 invalidates those two rows and nothing else (item 168)",
          ok, (invalidated[:4], two_rows))


# 169. The hover is the row under the pointer --------------------------------------------------------

def hover_by_position():
    s = Scrolled(actions=("play",))
    move(s.surface, SAMPLE_X, s.slot_mid(0))
    wheel(s.surface, SAMPLE_X, s.slot_mid(0), -1)
    image, texts, icons = snapshot(s.surface)
    check("(precondition) a wheel notch under a still pointer scrolls the rows",
          s.row_in_slot(texts, 0) not in (None, "row 00"), s.row_in_slot(texts, 0))
    tinted = [i for i in range(5) if block(image, SAMPLE_X - 10, int(s.view_top + i * ROW) + 6, 6, 8, HOV)]
    check("after a wheel notch the slot under the still pointer is the hovered one (item 169)", tinted == [0],
          (tinted, rgb(image, SAMPLE_X - 10, s.view_top + 10), HOV))
    slots = sorted(icons_in_slots(icons, s))
    check("... and holds the action icons, alone (item 169)", slots == [0], slots)

    s = Scrolled(rows=5, actions=("play",))
    move(s.surface, SAMPLE_X, s.slot_mid(1))
    s.table.set_rows(list(reversed(name_rows(5))))
    image, texts, icons = snapshot(s.surface)
    tinted = [i for i in range(5) if block(image, SAMPLE_X - 10, int(s.view_top + i * ROW) + 6, 6, 8, HOV)]
    check("after a set_rows that reverses the rows the slot under the still pointer is the hovered one "
          "(item 169)", tinted == [1], tinted)
    slots = sorted(icons_in_slots(icons, s))
    check("... and holds the action icons, alone (item 169)", slots == [1], slots)


# 170. An unknown action icon name ----------------------------------------------------------------------

def unknown_icon():
    try:
        Table(name_cols(), name_rows(3), actions=(("nope", noop),))
        raised = None
    except Exception as error:  # noqa: BLE001 - the kind is the check
        raised = error
    check("an unknown action icon name is a KeyError from the constructor (item 170)",
          isinstance(raised, KeyError), repr(raised))
    try:
        Table(name_cols(), name_rows(3), actions=(("play", noop), ("rename", noop), ("delete", noop)))
        raised = None
    except Exception as error:  # noqa: BLE001
        raised = error
    check("... and known names construct fine (item 170)", raised is None, repr(raised))


# 171. Actions and activation on the release; the hovered icon CYAN ------------------------------------

def release_and_hover_look():
    s = Scrolled(rows=5, actions=("play", "delete"))
    move(s.surface, SAMPLE_X, s.slot_mid(2))
    _image, _texts, icons = snapshot(s.surface)
    mine = sorted(icons_in_slots(icons, s).get(2, []), key=lambda icon: icon["cx"])
    check("(precondition) the hovered row shows its two actions", len(mine) == 2, len(mine))
    if len(mine) != 2:
        return
    play = mine[0]
    move(s.surface, play["cx"], play["cy"])
    _image, _texts, icons = snapshot(s.surface)
    now = sorted(icons_in_slots(icons, s).get(2, []), key=lambda icon: icon["cx"])
    check("the action icon under the pointer is drawn CYAN (item 171)",
          len(now) == 2 and same_colour(now[0]["color"], T.cyan), [icon["color"] for icon in now])
    check("... and the other one DIM (item 171)", len(now) == 2 and same_colour(now[1]["color"], T.dim),
          [icon["color"] for icon in now])

    down(s.surface, play["cx"], play["cy"])
    move(s.surface, SAMPLE_X, s.view_bottom + 25)
    up(s.surface, SAMPLE_X, s.view_bottom + 25)
    check("a press on an action icon released outside the table calls nothing (item 171)",
          s.log["play"] == [] and s.log["select"] == [] and s.log["activate"] == [],
          (s.log["play"], s.log["select"], s.log["activate"]))
    s.log["play"].clear()
    move(s.surface, play["cx"], play["cy"])
    down(s.surface, play["cx"], play["cy"])
    up(s.surface, play["cx"], play["cy"])
    check("a press and release on an action icon calls it once with the row's key (item 171)",
          s.log["play"] == ["k2"] and s.log["delete"] == [], (s.log["play"], s.log["delete"]))

    move(s.surface, SAMPLE_X, s.slot_mid(3))
    down(s.surface, SAMPLE_X, s.slot_mid(3))
    move(s.surface, SAMPLE_X, s.view_bottom + 25)
    up(s.surface, SAMPLE_X, s.view_bottom + 25)
    check("a row pressed, dragged out of the table and released there activates nothing (item 171)",
          s.log["activate"] == [], s.log["activate"])


# 172. The keyboard around a rename ---------------------------------------------------------------------

def keys_around_rename():
    s = Scrolled(rows=8, max_rows=8)
    s.surface.focus(s.table)
    s.table.select("k2")
    s.table.start_rename("k2")
    field = s.surface.focused
    check("(precondition) start_rename focuses a TextField", is_field(field) and s.table.renaming == "k2",
          (type(field).__name__, s.table.renaming))
    press(s.surface, "down")
    check("Down while a rename is open leaves the selection alone (item 172)",
          s.table.selected == "k2" and s.log["select"] == [], (s.table.selected, s.log["select"]))
    press(s.surface, "enter")
    check("after Enter ends a rename the table holds the focus (item 172)", s.surface.focused is s.table,
          type(s.surface.focused).__name__)
    s.table.select("k2")
    s.log["select"].clear()
    press(s.surface, "down")
    check("... and Down selects the next row (item 172)",
          s.table.selected == "k3" and s.log["select"] == ["k3"], (s.table.selected, s.log["select"]))

    s.table.select("k4")
    s.log["select"].clear()
    s.table.start_rename("k4")
    type_text(s.surface, "zz")
    press(s.surface, "escape")
    check("after Escape ends a rename the table holds the focus (item 172)", s.surface.focused is s.table,
          type(s.surface.focused).__name__)
    press(s.surface, "down")
    check("... and Down selects the next row (item 172)",
          s.table.selected == "k5" and s.log["select"] == ["k5"], (s.table.selected, s.log["select"]))


# 173. Duplicate keys ----------------------------------------------------------------------------------

def duplicate_keys():
    rows = [("a", ["one", "1", "x"]), ("b", ["two", "2", "x"]), ("a", ["three", "3", "x"])]
    try:
        Table(name_cols(), rows)
        raised = None
    except Exception as error:  # noqa: BLE001
        raised = error
    check("duplicate row keys are a ValueError from the constructor (item 173)", isinstance(raised, ValueError),
          repr(raised))
    table = Table(name_cols(), name_rows(3))
    try:
        table.set_rows(rows)
        raised = None
    except Exception as error:  # noqa: BLE001
        raised = error
    check("... and from set_rows (item 173)", isinstance(raised, ValueError), repr(raised))


# 174. layout() keeps the scroll in range ---------------------------------------------------------------

def layout_clamp():
    s = Scrolled()
    s.surface.focus(s.table)
    press(s.surface, "end")
    s.board.spots = ((s.table, 10, 10, 400, s.header + 10 * ROW),)
    s.surface.relayout()
    _image, texts, _icons = snapshot(s.surface)
    slots = []
    for i in range(10):
        top = s.view_top + i * ROW
        slots.append([c["s"] for c in texts if isinstance(c["s"], str) and c["s"].startswith("row ")
                      and top < c["y"] <= top + ROW])
    filled = [len(found) == 1 for found in slots]
    check("after End in a 5-row rect, a relayout into a 10-row rect draws a row in every slot (item 174)",
          all(filled), [i for i, ok in enumerate(filled) if not ok])
    check("... the last slot showing the last row (item 174)", slots[9] == ["row 29"], slots[9])


# 175. A disabled table ---------------------------------------------------------------------------------

def disabled():
    s = Scrolled(rows=5, actions=("play",))
    move(s.surface, SAMPLE_X, s.slot_mid(2))
    image, _texts, icons = snapshot(s.surface)
    top = int(s.view_top + 2 * ROW)
    check("(precondition) the hovered row is tinted and shows its action",
          block(image, SAMPLE_X - 10, top + 6, 6, 8, HOV) and sorted(icons_in_slots(icons, s)) == [2])
    s.table.set_enabled(False)
    image, _texts, icons = snapshot(s.surface)
    check("a table disabled under the pointer draws no hover tint on that row (item 175)",
          block(image, SAMPLE_X - 10, top + 6, 6, 8, T.background, tol=2),
          (rgb(image, SAMPLE_X - 10, top + 10), T.background))
    check("... and no action icons on it (item 175)", 2 not in icons_in_slots(icons, s),
          sorted(icons_in_slots(icons, s)))
    s.table.start_rename("k1")
    check("start_rename on a disabled table starts nothing (item 175)", s.table.renaming is None,
          s.table.renaming)


# 176. set_rows repaints only rows in view ---------------------------------------------------------------

def rows_out_of_view():
    s = Scrolled()
    rows = name_rows(30)
    rows[20] = ("k20", ["changed", "20 MB", "idle"])
    s.invalidated.clear()
    s.table.set_rows(rows)
    check("a set_rows that changes a row below the viewport invalidates nothing (item 176)",
          s.invalidated == [], s.invalidated[:3])
    wheel(s.surface, SAMPLE_X, s.slot_mid(3), -2)
    rows = [(key, list(cells)) for key, cells in rows]
    rows[0] = ("k0", ["changed", "0 MB", "idle"])
    s.invalidated.clear()
    s.table.set_rows(rows)
    check("... and so does one that changes a row wheeled above it (item 176)", s.invalidated == [],
          s.invalidated[:3])
    _image, texts, _icons = snapshot(s.surface)
    slot = s.row_in_slot(texts, 1)
    index = int(slot[4:]) if slot else None
    if index is None:
        check("(precondition) a row is drawn in slot 1", False)
        return
    rows = [(key, list(cells)) for key, cells in rows]
    rows[index] = (f"k{index}", ["fresh", f"{index} MB", "idle"])
    s.invalidated.clear()
    s.table.set_rows(rows)
    check("... while a change to a row in view still invalidates inside that row (item 176)",
          bool(s.invalidated) and all(inside(r, s.slot_band(1)) for r in s.invalidated),
          (s.invalidated[:3], s.slot_band(1)))


# 177. Bar values ----------------------------------------------------------------------------------------

def bar_values():
    columns = [TableColumn("Name", flex=1), TableColumn("Hull", width=60, kind="bar")]
    invalidated = []
    table = Table(columns, [("p0", ["A", float("nan")])])
    header = header_height(columns, 300)
    height = table.measure(MP, 300)[1]
    surface = surface_for(Board((table, 10, 10, 300, height)), (320, height + 20), invalidated)
    invalidated.clear()
    table.set_rows([("p0", ["A", float("nan")])])
    check("an identical set_rows with a NaN bar invalidates nothing (item 177)", invalidated == [], invalidated[:3])

    table = Table(columns, [("p0", ["A", float("inf")])])
    surface = surface_for(Board((table, 10, 10, 300, height)), (320, height + 20))
    image, _texts, _icons = snapshot(surface)
    top = 10 + header
    filled = count_px(image, 250, 310, top, top + ROW, T.cyan, 30)
    check("an inf bar draws no CYAN fill, as Bar draws it (item 177)", filled == 0, filled)


# 178. Titles aligned as their column ---------------------------------------------------------------------

def title_alignment():
    columns = [TableColumn("Name", flex=1), TableColumn("Size", width=90, align="r")]
    table = Table(columns, [("a", ["x", "12 MB"]), ("b", ["y", "3 MB"])])
    header = header_height(columns, 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    image, _texts, _icons = snapshot(surface)
    left, right = 10 + 400 - 90, 10 + 400
    title = ink(image, left, right, 10, 10 + header)
    cells = ink(image, left, right, 10 + header, 10 + header + 2 * ROW)
    if not title or not cells:
        check("(precondition) the 'r' column's title and cells draw ink", False, (len(title), len(cells)))
        return
    title_end = max(px for px, _py in title)
    cells_end = max(px for px, _py in cells)
    check("an 'r' column's title ends where its cells end, within 2 px (item 178)",
          abs(title_end - cells_end) <= 2, (title_end, cells_end))


section("165 focus moves no row", focus_scroll)
section("166 rename field clipped", rename_field_clipped)
section("167 cells fitted and clipped", cells_fitted)
section("168 region paint and hover repaint", region_paint)
section("169 hover by position", hover_by_position)
section("170 unknown action icon", unknown_icon)
section("171 release and hover look", release_and_hover_look)
section("172 keys around a rename", keys_around_rename)
section("173 duplicate keys", duplicate_keys)
section("174 layout clamps the scroll", layout_clamp)
section("175 disabled table", disabled)
section("176 rows out of view", rows_out_of_view)
section("177 bar values", bar_values)
section("178 title alignment", title_alignment)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
