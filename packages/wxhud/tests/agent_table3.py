r"""Edge cases of the wxhud Table third review (items 257-261) that the
reviewer has no test for — protocol "Before coding a task item", step 3.
The reviewer's tests for the third review are `test_review_p2t4c.py` and the
amended `test_review_p2t4b.py`. These checks pin:

- 257: from the keyboard path, always the row rect up to every enclosing
  view: a max_rows=5 table partly below a ScrollView's fold keeps the
  keyboard selection (every Down leaves the selected row fully inside the
  view), and a table in nested views keeps it inside both (the rect is
  re-read at every ancestor, after the inner view scrolled).
- 258: the fit cache key includes the font face: a paint under a theme that
  differs only in its face draws that face's own fits, not the fits a
  previous face's cache left behind.
- 259: the press/release match is symmetric: a press on a row's body
  released on that row's action icon fires nothing, as the reverse fires
  nothing, and two icons of one row are not each other.
- 260: the no-selection rect test checks the meaning — the table holds the
  focus and has no selection — not the 44 px height: with a selection a
  44-px-tall rect still scrolls the rows, and focused without one a
  20-px-tall rect still leaves the rows alone.
- 261: a disabled table's selected row keeps its half-alpha tint and
  carries a CYAN left edge the hover never draws, so it does not read like
  an enabled table's hover tint (which sits one step from it).

Nothing here shows a window. Run from the repository root:

    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_table3.py
"""

import dataclasses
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
    """Run one group of checks; an exception is a FAIL line, not a crash."""
    try:
        body()
    except Exception as error:  # noqa: BLE001 - reported as a failure
        frame = traceback.extract_tb(error.__traceback__)[-1]
        check(f"{title}: runs to the end without raising", False,
              f"{type(error).__name__}: {error} at {Path(frame.filename).name}:{frame.lineno}")


import wxhud  # noqa: E402
import wxhud.table as table_module  # noqa: E402
from wxhud import painter as painter_module  # noqa: E402
from wxhud.events import KeyEvent, MouseEvent  # noqa: E402
from wxhud.layout import Column, Spacer  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.table import Table, TableColumn  # noqa: E402
from wxhud.testing import ensure_app, paint  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402

ensure_app()

MP = measuring_painter()
ROW = 20
HEADER = 24


def name_rows(count):
    return [(f"k{i}", [f"row {i:02d}", f"{i} MB", "idle"]) for i in range(count)]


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


def rgb(image, x, y):
    x, y = int(x), int(y)
    return (image.GetRed(x, y), image.GetGreen(x, y), image.GetBlue(x, y))


def near_colour(pixel, colour, tol):
    return all(abs(pixel[i] - colour[i]) <= tol for i in range(3))


def recording():
    """Record every Painter.text call as {s, x, y}, whatever the parameters
    are called."""
    import contextlib

    @contextlib.contextmanager
    def ctx():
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

    return ctx()


# 257. The keyboard selection reaches every enclosing view ----------------------

def selection_below_the_fold():
    """A max_rows=5 table below a ScrollView's fold: every Down keeps the
    selected row fully inside the view (on the unfixed tree three of five
    Downs left it below the fold — the walk ran only for a table that
    cannot scroll itself)."""
    table = Table(name_cols(), name_rows(30), max_rows=5)
    view = ScrollView(Column(Spacer(0, 100), table, Spacer(0, 30)), step=ROW)
    surface = Surface(Board((view, 10, 10, 400, 150)))
    surface.resize(420, 180)
    surface.focus(table)
    vy0, vy1 = view.rect[1], view.rect[1] + view.rect[3]
    for i in range(5):
        press(surface, "down")
        rect = table._row_rect(table._index_of(table.selected))
        check(f"257 Down #{i + 1}: the keyboard selection stays fully inside the view",
              rect[1] >= vy0 and rect[1] + rect[3] <= vy1,
              (table.selected, rect, (vy0, vy1)))


class Fixed(Widget):
    """Holds one child at a fixed natural height."""

    def __init__(self, child, height):
        super().__init__()
        self.add(child)
        self.height = float(height)

    def measure(self, painter, width):
        return (float(width), self.height)


def selection_in_nested_views():
    """The table in an inner view inside an outer one, the outer one with a
    long tail: every key keeps the selected row fully inside both — the
    outer view must get the row rect the inner view's scroll left, not the
    one computed before it (item 285: a read-once walk leaves the row
    hidden in the outer view)."""
    table = Table(name_cols(), name_rows(20))
    inner = ScrollView(table, step=ROW)  # 200 px tall through its Fixed
    outer = ScrollView(Column(Fixed(inner, 200), Spacer(0, 600)), step=ROW)
    surface = Surface(Board((outer, 10, 10, 400, 120)))
    surface.resize(420, 150)
    surface.focus(table)
    keys = (["down"] * 6 + ["end", "home", "up"] * 3
            + ["down"] * 4 + ["end", "home"] + ["up"] * 5 + ["down"] * 8)
    for i, key in enumerate(keys):
        press(surface, key)
        rect = table._row_rect(table._index_of(table.selected))
        inside_inner = (rect[1] >= inner.rect[1]
                        and rect[1] + rect[3] <= inner.rect[1] + inner.rect[3])
        inside_outer = (rect[1] >= outer.rect[1]
                        and rect[1] + rect[3] <= outer.rect[1] + outer.rect[3])
        check(f"257 nested views, {key} #{i + 1}: the selection stays fully inside both views",
              inside_inner and inside_outer,
              (table.selected, rect, inner.rect, outer.rect))


def name_cols():
    return [TableColumn("Name", flex=2), TableColumn("Size", width=70, align="r"),
            TableColumn("State", flex=1)]


# 258. The fit cache key includes the font face ---------------------------------

def fit_cache_key_has_the_face():
    """A theme that differs only in its face must not reuse the other
    face's cached fits: `Painter.fit` measures with the theme's font face,
    and the cache key carries it."""
    long_text = "WWWWWWWWWWWWWWWWWWWWWWWW iiiiiiiiiiiiiiiiiiii note 7"
    room = 90.0
    other = dataclasses.replace(T, font_face="Consolas")
    fit_default = measuring_painter(T).fit(long_text, T.size_small, room, 400)
    fit_other = measuring_painter(other).fit(long_text, T.size_small, room, 400)
    check("(precondition) the two faces fit the long text differently",
          fit_default != fit_other, (fit_default, fit_other))
    if fit_default == fit_other:
        return
    cols = [TableColumn("Name", width=100), TableColumn("Size", width=70),
            TableColumn("Note", width=room + 8)]  # the Note cell's room is `room`
    rows = [(f"k{i}", [f"row {i}", f"{i} MB", long_text if i == 0 else "x"])
            for i in range(3)]
    width = 178 + room
    table_module._FITTED.clear()
    first = Table(cols, rows)
    surface_first = Surface(Board((first, 0, 0, width, 24 + 60)))
    surface_first.resize(width, 24 + 60)
    paint(surface_first)  # the cache now holds the default face's fits
    second = Table(cols, rows)
    surface_second = Surface(Board((second, 0, 0, width, 24 + 60)), theme=other)
    surface_second.resize(width, 24 + 60)
    with recording() as texts:
        paint(surface_second)
    drawn_cached = [c["s"] for c in texts
                    if isinstance(c["s"], str) and c["s"].startswith("WWWW")]
    table_module._FITTED.clear()
    with recording() as texts:
        paint(surface_second)
    drawn_fresh = [c["s"] for c in texts
                   if isinstance(c["s"], str) and c["s"].startswith("WWWW")]
    check("258 the fit cache key carries the font face: the other face's paint "
          "draws the same fits with a warm cache and with a cold one",
          drawn_cached == drawn_fresh and drawn_cached != [],
          (drawn_cached, drawn_fresh))
    check("... and the drawn fit is not the default face's",
          drawn_cached != [fit_default], drawn_cached)


# 259. The press/release match is symmetric -------------------------------------

def press_release_scene():
    log = {"play": [], "delete": [], "select": [], "activate": []}
    table = Table(name_cols(), name_rows(5),
                  actions=[("play", log["play"].append), ("delete", log["delete"].append)],
                  on_select=log["select"].append, on_activate=log["activate"].append)
    surface = Surface(Board((table, 10, 10, 400, 124)))
    surface.resize(420, 170)
    return table, surface, log


def press_release_symmetric():
    def fired(log):
        return any(log[kind] for kind in log)

    # the scene is rebuilt per gesture, so each one gets its own table,
    # surface and log
    table, surface, log = press_release_scene()
    body_x, body_y = table.rect[0] + 20, table._row_rect(2)[1] + 10
    icons = table._action_geometry(2)
    icon0_x = icons[0][0][0] + icons[0][0][2] / 2
    icon0_y = icons[0][0][1] + icons[0][0][3] / 2
    icon1_x = icons[1][0][0] + icons[1][0][2] / 2
    icon1_y = icons[1][0][1] + icons[1][0][3] / 2

    # (a) the body pressed, released on the same row's delete icon
    move(surface, body_x, body_y)
    surface.dispatch_mouse(MouseEvent("down", float(body_x), float(body_y)))
    move(surface, icon1_x, icon1_y)
    surface.dispatch_mouse(MouseEvent("up", float(icon1_x), float(icon1_y)))
    check("259: a press on a row's body released on that row's action icon fires nothing",
          not fired(log), dict(log))

    # (b) the reverse: the icon pressed, released on the row body
    table, surface, log = press_release_scene()
    body_x, body_y = table.rect[0] + 20, table._row_rect(2)[1] + 10
    icon0_x = table._action_geometry(2)[0][0][0] + table._action_geometry(2)[0][0][2] / 2
    icon0_y = table._action_geometry(2)[0][0][1] + table._action_geometry(2)[0][0][3] / 2
    move(surface, icon0_x, icon0_y)
    surface.dispatch_mouse(MouseEvent("down", float(icon0_x), float(icon0_y)))
    move(surface, body_x, body_y)
    surface.dispatch_mouse(MouseEvent("up", float(body_x), float(body_y)))
    check("259: a press on the action icon released on the row body fires nothing",
          not fired(log), dict(log))

    # (c) two icons of the same row are not each other
    table, surface, log = press_release_scene()
    icons = table._action_geometry(2)
    x0 = icons[0][0][0] + icons[0][0][2] / 2
    y0 = icons[0][0][1] + icons[0][0][3] / 2
    x1 = icons[1][0][0] + icons[1][0][2] / 2
    y1 = icons[1][0][1] + icons[1][0][3] / 2
    move(surface, x0, y0)
    surface.dispatch_mouse(MouseEvent("down", float(x0), float(y0)))
    move(surface, x1, y1)
    surface.dispatch_mouse(MouseEvent("up", float(x1), float(y1)))
    check("259: a press on one action icon released on another fires nothing",
          not fired(log), dict(log))

    # (d) the plain press still selects and activates
    table, surface, log = press_release_scene()
    body_x, body_y = table.rect[0] + 20, table._row_rect(2)[1] + 10
    move(surface, body_x, body_y)
    surface.dispatch_mouse(MouseEvent("down", float(body_x), float(body_y)))
    surface.dispatch_mouse(MouseEvent("up", float(body_x), float(body_y)))
    check("259: a press on the row body released on it selects and activates once",
          log["select"] == ["k2"] and log["activate"] == ["k2"]
          and not log["play"] and not log["delete"], dict(log))

    # (e) the icon press still fires its action once
    table, surface, log = press_release_scene()
    icon1 = table._action_geometry(2)[1][0]
    x1 = icon1[0] + icon1[2] / 2
    y1 = icon1[1] + icon1[3] / 2
    move(surface, x1, y1)
    surface.dispatch_mouse(MouseEvent("down", float(x1), float(y1)))
    surface.dispatch_mouse(MouseEvent("up", float(x1), float(y1)))
    check("259: a press on the action icon released on it fires it once with the row's key",
          log["delete"] == ["k2"] and not log["play"]
          and not log["select"] and not log["activate"], dict(log))


# 260. The no-selection rect test checks the meaning -----------------------------

def no_selection_rect_by_meaning():
    # the real path: a focus with a selection wheeled far above brings it in
    table = Table(name_cols(), name_rows(30), max_rows=5)
    surface = Surface(Board((table, 10, 40, 400, 124)))
    surface.resize(420, 200)
    table.select("k1")
    wheel(surface, 170, 100, -8)  # scroll 320: k1 far above the viewport
    r0 = table._row_rect(1)[1]
    surface.focus(table)
    r1 = table._row_rect(1)[1]
    check("260 (real path): a focus with a selection wheeled far above brings the row into view",
          r0 <= table.rect[1] and table._view_top() <= r1
          and r1 + ROW <= table._view_bottom(), (r0, r1, table._view_top()))

    # with a selection, a 44-px-tall rect above the viewport still scrolls:
    # the skip is keyed on the meaning, not on the height
    table2 = Table(name_cols(), name_rows(20))
    surface2 = Surface(Board((table2, 10, 10, 400, 224)))
    surface2.resize(420, 260)
    table2._set_scroll(150.0)
    table2.select("k2")
    surface2.focus(table2)
    before = table2._scroll_y
    table2.ensure_visible((table2.rect[0], table2.rect[1] - 60.0,
                           table2.rect[2], HEADER + ROW))
    check("260: with a selection the no-selection skip does not fire: a 44-px-tall "
          "rect above the viewport still scrolls the rows",
          table2._scroll_y != before, (before, table2._scroll_y))

    # focused without a selection, a short rect above the viewport is still
    # left to an enclosing view: the rows do not move for it
    table3 = Table(name_cols(), name_rows(20))
    surface3 = Surface(Board((table3, 10, 10, 400, 224)))
    surface3.resize(420, 260)
    table3._set_scroll(150.0)
    surface3.focus(table3)
    before = table3._scroll_y
    table3.ensure_visible((table3.rect[0], table3.rect[1] - 60.0,
                           table3.rect[2], 20.0))
    check("260: focused with no selection the rows do not move for a rect of "
          "any height above the viewport",
          table3._scroll_y == before, (before, table3._scroll_y))


# 261. The disabled selected row does not read like a hover ----------------------

def disabled_selected_row_differs():
    """The disabled selected row's tint sits one step from an enabled
    table's hover tint, so the selected row carries a CYAN left edge the
    hover never draws: the row reads as selected, not hovered."""
    table = Table(name_cols(), name_rows(5))
    height = table.measure(MP, 400)[1]
    surface = Surface(Board((table, 10, 10, 400, height)))
    surface.resize(420, height + 30)
    hover_y = table._row_rect(2)[1] + 10
    selected_y = table._row_rect(1)[1] + 10

    move(surface, 170, hover_y)
    image = paint(surface).ConvertToImage()
    hover_tint = rgb(image, 170, hover_y)
    hover_edge = rgb(image, 11, hover_y)
    check("(precondition) the enabled hover tint is (13, 28, 37) within a step",
          near_colour(hover_tint, (13, 28, 37), 2), hover_tint)
    check("(precondition) the hovered row's left edge draws no marker",
          near_colour(hover_edge, hover_tint, 2), (hover_edge, hover_tint))

    table.select("k1")
    image = paint(surface).ConvertToImage()
    selected_tint_enabled = rgb(image, 170, selected_y)
    selected_edge_enabled = rgb(image, 11, selected_y)
    check("(precondition) the enabled selected row's left edge draws no marker",
          near_colour(selected_edge_enabled, selected_tint_enabled, 2),
          (selected_edge_enabled, selected_tint_enabled))

    table.set_enabled(False)
    image = paint(surface).ConvertToImage()
    tint = rgb(image, 170, selected_y)
    edge = rgb(image, 11, selected_y)
    check("(precondition) the disabled selected row keeps its half-alpha tint, "
          "one step from the hover tint",
          near_colour(tint, (13, 27, 36), 2), (tint, hover_tint))
    check("261: the disabled selected row carries a CYAN left edge the hover "
          "never draws, so it does not read like a hover tint",
          edge[1] > 80 and edge[2] > 100 and edge[1] - tint[1] > 40,
          (edge, tint, hover_tint))


section("257 the keyboard selection below a fold", selection_below_the_fold)
section("257 the selection in nested views", selection_in_nested_views)
section("258 the fit cache key", fit_cache_key_has_the_face)
section("259 the symmetric press/release", press_release_symmetric)
section("260 the no-selection rect by meaning", no_selection_rect_by_meaning)
section("261 the disabled selected row", disabled_selected_row_differs)

print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
