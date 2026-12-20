r"""Edge cases of the wxhud Table second review (items 201-209) that the
reviewer has no test for — protocol "Before coding a task item", step 3.
The reviewer's test for 198-200 is `test_review_p2t4b.py`. These checks
pin:

- 201: Enter on a rename brings the renamed row back into view instead of
  jumping to the selection.
- 202: a disabled table draws its selected row (at half alpha); the hover
  tint and the action icons do not.
- 203: press and release need not land on the same thing: a press on an
  icon released on the row body fires nothing, and a row that vanished
  mid-press fires nothing.
- 204: a row scrolled partly under the header paints nothing over the
  header band.
- 205: a table keeps no stale hover after it is disabled and enabled again.
- 206: a (float, RGB) bar with a NaN compares equal to itself: an
  identical update repaints nothing.
- 207: the clipped rename field takes no press in the header band.
- 208: the fitted cell texts are cached: the second paint fits nothing.
- 209: a full-height table in a ScrollView keeps the keyboard selection
  visible.

Nothing here shows a window. Run from the repository root:

    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_table2.py
"""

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
    """Run one group of checks; an exception is a FAIL line, not a crash."""
    try:
        body()
    except Exception as error:  # noqa: BLE001 - reported as a failure
        frame = traceback.extract_tb(error.__traceback__)[-1]
        check(f"{title}: runs to the end without raising", False,
              f"{type(error).__name__}: {error} at {Path(frame.filename).name}:{frame.lineno}")


from wxhud import painter as painter_module  # noqa: E402
from wxhud.events import KeyEvent, MouseEvent  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.table import Table, TableColumn, _blend  # noqa: E402
from wxhud.testing import ensure_app, paint  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T, with_alpha  # noqa: E402
from wxhud.widget import Widget  # noqa: E402

ensure_app()

ROW = 20
HEADER = 24


def name_rows(count):
    return [(f"k{i}", [f"row {i:02d}", f"{i + 1} MB", "idle"]) for i in range(count)]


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


def move(surface, x, y):
    surface.dispatch_mouse(MouseEvent("move", float(x), float(y)))


def wheel(surface, x, y, notches):
    for _ in range(abs(int(notches))):
        surface.dispatch_mouse(MouseEvent("wheel", float(x), float(y),
                                          wheel=1 if notches > 0 else -1))


def press(surface, key):
    surface.dispatch_key(KeyEvent(key))


def rect_calls(painter):
    """Record every Painter.rect call as (x, y, w, h, fill)."""
    calls = []
    original = painter_module.Painter.rect

    def rect(self, x, y, w, h, fill=None, stroke=None, sw=1.0, radius=0.0):
        calls.append((x, y, w, h, fill))
        return original(self, x, y, w, h, fill=fill, stroke=stroke, sw=sw, radius=radius)

    painter_module.Painter.rect = rect
    return calls, original


# 201. Enter on a rename brings the renamed row back into view ------------------
def rename_returns_to_its_row():
    table = Table([TableColumn("Name", 120), TableColumn("Size", 80)],
                  rows=name_rows(30), max_rows=5)
    s = Surface(Board((table, 10, 10, 400, 124)))
    s.resize(500, 200)
    wheel(s, 170, 70, -5)  # rows 10-14 in view
    table._selected = "k2"  # far above: the selection the focus back would jump to
    table.start_rename("k13")
    press(s, "enter")
    row_y = table._row_rect(13)[1]
    check("201: Enter on a rename brings the renamed row back into view",
          table._view_top() <= row_y and row_y + ROW <= table._view_bottom() + 1,
          (row_y, table._view_top(), table._view_bottom()))
    far_y = table._row_rect(2)[1]
    check("... and not the selection's row", far_y + ROW <= table._view_top(), far_y)


# 202. A disabled table draws its selected row -----------------------------------
def disabled_selected_row():
    table = Table([TableColumn("Name", 120), TableColumn("Size", 80)],
                  rows=name_rows(5))
    s = Surface(Board((table, 10, 10, 400, 124)))
    s.resize(500, 200)
    table._selected = "k1"
    tint = with_alpha(_blend(T.cyan, 0.10, T.background), 0.5)
    table.enabled = False
    calls, original = rect_calls(table.surface)
    try:
        paint(s)
    finally:
        painter_module.Painter.rect = original
    row_y = table._row_rect(1)[1]
    check("202: a disabled table draws its selected row at half alpha",
          any(r[1] == row_y and r[4] == tint for r in calls),
          [(r[1], r[4]) for r in calls if r[4] is not None][:4])
    # the hover tint and the icons do not: hover another row, paint again
    move(s, 170, table._row_rect(3)[1] + 10)
    calls, original = rect_calls(table.surface)
    try:
        paint(s)
    finally:
        painter_module.Painter.rect = original
    hover_row = table._row_rect(3)[1]
    hover_tint = with_alpha(_blend(T.cyan, 0.05, T.background), 0.5)
    check("... the hover tint does not", not any(r[1] == hover_row and r[4] == hover_tint
                                                 for r in calls), hover_tint)


# 203. Press and release need not land on the same thing --------------------------
def press_release_mismatch():
    log = {"delete": [], "select": [], "activate": []}
    table = Table([TableColumn("Name", 120), TableColumn("Size", 80), TableColumn("", 60)],
                  rows=name_rows(5), actions=[("delete", log["delete"].append)],
                  on_select=log["select"].append, on_activate=log["activate"].append)
    s = Surface(Board((table, 10, 10, 400, 124)))
    s.resize(500, 200)
    # (a) press an icon, release on the row body: nothing fires
    icon_rect, _name, _callback = table._action_geometry(1)[0]
    cx = icon_rect[0] + icon_rect[2] / 2
    cy = icon_rect[1] + icon_rect[3] / 2
    move(s, cx, cy)
    s.dispatch_mouse(MouseEvent("down", cx, cy))
    s.dispatch_mouse(MouseEvent("up", table.rect[0] + 20, cy))
    check("203: a press on an icon released on the row body fires nothing",
          log["delete"] == [] and log["select"] == [] and log["activate"] == [],
          (log["delete"], log["select"], log["activate"]))
    # (b) a row that vanished mid-press fires nothing
    body_x = table.rect[0] + 20
    body_y = table._row_rect(2)[1] + 10
    move(s, body_x, body_y)
    s.dispatch_mouse(MouseEvent("down", body_x, body_y))
    table.set_rows([row for row in name_rows(5) if row[0] != "k2"])
    s.dispatch_mouse(MouseEvent("up", body_x, body_y))
    check("203: a row that vanished mid-press fires nothing",
          log["select"] == [] and log["activate"] == [] and table._selected is None,
          (log["select"], log["activate"], table._selected))


# 204. A row under the header paints nothing over the header band ----------------
def row_under_header():
    table = Table([TableColumn("Name", 120)], rows=name_rows(30), max_rows=5)
    s = Surface(Board((table, 10, 10, 400, 124)))
    s.resize(500, 200)
    table._set_scroll(10.0)  # row 0 straddles the header's bottom edge
    a = paint(s).ConvertToImage()
    table._set_scroll(0.0)  # clean: no row under the header
    b = paint(s).ConvertToImage()
    x, y, w, _h = table.rect
    diff = sum(1
               for px in range(int(x), int(x + w))
               for py in range(int(y), int(y + HEADER))
               if (a.GetRed(px, py), a.GetGreen(px, py), a.GetBlue(px, py))
               != (b.GetRed(px, py), b.GetGreen(px, py), b.GetBlue(px, py)))
    check("204: a row scrolled partly under the header paints nothing over the "
          "header band", diff == 0, diff)


# 205. No stale hover after disable and enable ------------------------------------
def stale_hover():
    table = Table([TableColumn("Name", 120)], rows=name_rows(5))
    s = Surface(Board((table, 10, 10, 400, 124)))
    s.resize(500, 200)
    row2_y = table._row_rect(2)[1]
    move(s, 170, row2_y + 10)  # hover row 2
    table.enabled = False
    move(s, 450, 190)  # the pointer leaves
    table.enabled = True
    calls, original = rect_calls(table.surface)
    try:
        paint(s)
    finally:
        painter_module.Painter.rect = original
    hover_tint = _blend(T.cyan, 0.05, T.background)
    check("205: no stale hover tint after disable and enable",
          not any(r[1] == row2_y and r[4] == hover_tint for r in calls),
          [(r[1], r[4]) for r in calls if r[4] == hover_tint])
    # the hover works again on a move
    move(s, 170, row2_y + 10)
    calls, original = rect_calls(table.surface)
    try:
        paint(s)
    finally:
        painter_module.Painter.rect = original
    check("... and the hover works again on a move",
          any(r[1] == row2_y and r[4] == hover_tint for r in calls),
          [(r[1], r[4]) for r in calls if r[4] == hover_tint])


# 206. A (float, RGB) NaN bar compares equal to itself ----------------------------
def nan_pair_bar():
    nan = float("nan")
    cell = (nan, (200, 50, 50))
    rows = [("k1", [cell]), ("k2", ["text"])]
    table = Table([TableColumn("Name", 120), TableColumn("Val", 80, kind="bar")],
                  rows=rows)
    s = Surface(Board((table, 10, 10, 400, 124)))
    s.resize(500, 200)
    s.dirty = (0.0, 0.0, 0.0, 0.0)  # the layout's own dirty does not count
    table.set_rows([("k1", [cell]), ("k2", ["text"])])
    check("206: an identical (float, RGB) NaN bar update repaints nothing",
          s.dirty == (0, 0, 0, 0), s.dirty)
    s.dirty = (0.0, 0.0, 0.0, 0.0)
    table.set_rows([("k1", [(0.5, (200, 50, 50))]), ("k2", ["text"])])
    check("... a changed value repaints", s.dirty != (0, 0, 0, 0), s.dirty)


# 207. The clipped rename field takes no press in the header band ------------------
def clipped_field_no_press():
    table = Table([TableColumn("Name", 120)], rows=name_rows(30), max_rows=5)
    s = Surface(Board((table, 10, 10, 400, 124)))
    s.resize(500, 200)
    table.start_rename("k0")
    table._set_scroll(10.0)  # the field straddles the header's bottom edge
    field = table._rename_field
    fx, fy, fw, fh = field.rect
    check("207 (precondition): the field straddles the header's bottom edge",
          fy < table._view_top() < fy + fh, field.rect)
    check("207: the clipped rename field takes no press in the header band",
          table.hit(fx + fw / 2, fy + 2) is table, table.hit(fx + fw / 2, fy + 2))
    check("... and takes presses inside the rows' viewport",
          table.hit(fx + fw / 2, fy + fh - 2) is field, table.hit(fx + fw / 2, fy + fh - 2))


# 208. The fitted cell texts are cached --------------------------------------------
def fitted_cache():
    rows = [(f"k{i}", ["a long cell value that must be fitted to its column", "x"])
            for i in range(12)]
    table = Table([TableColumn("Name", 120), TableColumn("Val", 80)],
                  rows=rows, max_rows=5)
    s = Surface(Board((table, 10, 10, 400, 124)))
    s.resize(500, 200)
    calls = []
    original = painter_module.Painter.fit

    def counting(self, s, size, width, weight=400, face=None):
        calls.append(s)
        return original(self, s, size, width, weight=weight, face=face)

    painter_module.Painter.fit = counting
    try:
        paint(s)
        first = len(calls)
        calls.clear()
        paint(s)
        check("208: the fitted cell texts are cached: the second paint fits nothing",
              first > 0 and len(calls) == 0, (first, len(calls)))
    finally:
        painter_module.Painter.fit = original


# 209. A full-height table keeps the keyboard selection visible ---------------------
def selection_visible_in_scrollview():
    table = Table([TableColumn("Name", 120)], rows=name_rows(12))  # full height
    view = ScrollView(table)
    s = Surface(Board((view, 10, 10, 200, 150)))
    s.resize(300, 200)
    s.focus(table)
    for i in range(1, 13):
        press(s, "down")
        index = table._index_of(table._selected)
        row_y = table._row_rect(index)[1]
        view_top, view_bottom = view.rect[1], view.rect[1] + view.rect[3]
        check(f"209: Down #{i}: the selected row intersects the view",
              index is not None and row_y < view_bottom and row_y + ROW > view_top,
              (index, row_y, view_top, view_bottom))


section("201 the rename returns to its row", rename_returns_to_its_row)
section("202 the disabled selected row", disabled_selected_row)
section("203 press and release mismatch", press_release_mismatch)
section("204 the row under the header", row_under_header)
section("205 the stale hover", stale_hover)
section("206 the NaN pair bar", nan_pair_bar)
section("207 the clipped field", clipped_field_no_press)
section("208 the fitted cache", fitted_cache)
section("209 the selection in a scroll view", selection_visible_in_scrollview)

print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
