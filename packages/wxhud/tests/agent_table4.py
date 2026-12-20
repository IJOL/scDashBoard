r"""Edge cases of the wxhud Table fourth review (items 284-290) that the
reviewer has no test for — protocol "Before coding a task item", step 3.
These checks pin:

- 284: an on_rename that re-keys the row and calls set_rows: after Enter
  the row at the same index keeps its screen y (the hand-back uses the
  slot the rename held), with k2, k28, none and the renamed row selected.
- 287: Shift+Tab from the rename field does not jump the view (the marker
  survives the walk that is already running).
- 288: a click on a row cut by the table's own top or bottom edge does not
  move the rows and selects the row under the pointer.
- 289: the hover refresh never repaints a row outside the viewport.

Nothing here shows a window. Run from the repository root:

    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_table4.py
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


import wx  # noqa: E402

from wxhud.events import KeyEvent, MouseEvent  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.table import Table, TableColumn  # noqa: E402
from wxhud.testing import ensure_app  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Button  # noqa: E402

ensure_app()


def name_rows(count):
    return [(f"k{i}", [f"row {i:02d}"]) for i in range(count)]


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


def click(surface, x, y):
    move(surface, x, y)
    surface.dispatch_mouse(MouseEvent("down", float(x), float(y)))
    surface.dispatch_mouse(MouseEvent("up", float(x), float(y)))


def wheel(surface, x, y, notches):
    for _ in range(abs(int(notches))):
        surface.dispatch_mouse(MouseEvent("wheel", float(x), float(y),
                                          wheel=1 if notches > 0 else -1))


def inside_table(dirty, table):
    tx, ty, tw, th = table.rect
    return (dirty[0] >= tx and dirty[1] >= ty
            and dirty[0] + dirty[2] <= tx + tw
            and dirty[1] + dirty[3] <= ty + th)


# 284. An on_rename that re-keys the row ----------------------------------------------------------
def rekey_rename_keeps_its_row():
    for selected in ("k2", "k28", None, "k13"):
        table = Table([TableColumn("Name")], rows=name_rows(30), max_rows=5)

        def rekey(key, new, tbl=table):
            rows = [(("file:" + new) if k == key else k, cells)
                    for k, cells in tbl._rows]
            tbl.set_rows(rows)

        table.on_rename = rekey
        surface = Surface(Board((table, 10, 10, 400, 124)))
        surface.resize(500, 200)
        wheel(surface, 170, 70, -5)  # rows 10-14 in view
        if selected is not None:
            table._selected = selected
        table.start_rename("k13")
        for char in "new":
            surface.dispatch_key(KeyEvent("char", char=char))
        before = table._row_rect(13)[1]
        surface.dispatch_key(KeyEvent("enter"))
        wx.GetApp().ProcessPendingEvents()
        after = table._row_rect(13)[1]
        check(f"284: a re-key rename keeps the row at its index in view "
              f"(selected {selected})",
              abs(after - before) <= 1.0, (before, after, selected))


# 287. Shift+Tab from the rename field -------------------------------------------------------------
def shift_tab_keeps_the_view():
    table = Table([TableColumn("Name")], rows=name_rows(30), max_rows=5)
    surface = Surface(Board((table, 10, 10, 400, 124)))
    surface.resize(500, 200)
    wheel(surface, 170, 70, -5)  # rows 10-14 in view
    table._selected = "k2"  # far above: the selection a plain walk jumps to
    table.start_rename("k13")
    scroll_before = table._scroll_y
    row_before = table._row_rect(13)[1]
    surface.dispatch_key(KeyEvent("tab", mods=frozenset(("shift",))))
    wx.GetApp().ProcessPendingEvents()
    check("287: Shift+Tab from the rename field does not jump the view",
          abs(table._scroll_y - scroll_before) <= 0.5
          and abs(table._row_rect(13)[1] - row_before) <= 0.5,
          (scroll_before, table._scroll_y, table._selected))
    check("... the keyboard moved to the table and the rename ended",
          surface.focused is table and table.renaming is None,
          (type(surface.focused).__name__, table.renaming))


# 288. A click on a row cut by the table's own edge ------------------------------------------------
def click_on_cut_row_keeps_rows():
    table = Table([TableColumn("Name")], rows=name_rows(30), max_rows=5)
    surface = Surface(Board((table, 10, 10, 400, 124)))
    surface.resize(500, 200)
    # the top edge: row 3 straddles the viewport's top (view_top = 34)
    table._set_scroll(74.0)
    scroll_before = table._scroll_y
    click(surface, 170.0, 37.0)
    check("288: a click on a row cut by the table's top edge does not move "
          "the rows, and selects the row under the pointer",
          abs(table._scroll_y - scroll_before) <= 0.5 and table._selected == "k3",
          (scroll_before, table._scroll_y, table._selected))
    # the bottom edge: row 29 straddles the viewport's bottom (view_bottom = 134)
    table._set_scroll(490.0)
    scroll_before = table._scroll_y
    click(surface, 170.0, 129.0)
    check("288: a click on a row cut by the table's bottom edge does not move "
          "the rows, and selects the row under the pointer",
          abs(table._scroll_y - scroll_before) <= 0.5 and table._selected == "k29",
          (scroll_before, table._scroll_y, table._selected))


# 289. The hover refresh never repaints outside the viewport ---------------------------------------
def repaints_stay_inside_the_table():
    table = Table([TableColumn("Name")], rows=name_rows(30), max_rows=5)
    below = Button("below")
    surface = Surface(Board((table, 10, 10, 400, 124), (below, 10, 150, 100, 22)))
    surface.resize(500, 220)
    move(surface, 170.0, 70.0)  # hover row 1
    surface.dirty = None
    table._set_scroll(200.0)  # row 1 scrolls out; the refresh would
    # invalidate it at its new position, below the table
    check("289: the hover refresh never repaints a row outside the viewport",
          surface.dirty is not None and inside_table(surface.dirty, table),
          (surface.dirty, table.rect))


section("284 the re-key rename", rekey_rename_keeps_its_row)
section("287 Shift+Tab from the rename field", shift_tab_keeps_the_view)
section("288 the click on a cut row", click_on_cut_row_keeps_rows)
section("289 the repaints stay inside", repaints_stay_inside_the_table)

print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")