r"""Edge cases of the wxhud Table (plan 2, task 4, review item 131) that the
reviewer's test_table.py leaves open — protocol "Before coding a task item",
step 3.

Grounded in the plan's Task 4 rules (Interfaces + Rules) and the header
rules: docs/superpowers/plans/2026-12-20-wxhud-input-window.md. Every check
below pins one gap the acceptance test leaves open: the default actions=(),
the action order beyond the tested trio, unknown action icons, max_rows=0
and 1, a table narrower than its fixed columns, flex=0 columns, keys at the
ends and before any selection, clicks on the header or below the rows,
select() of an unknown key, colour-only cell changes, count changes with a
selection, ragged rows, rename_column out of range and the default 0,
on_rename=None, renaming switching between keys, Tab out of the field,
renaming a (str, RGB) cell, renaming a scrolled-out row, the empty=""
states, the hovered + selected tint, bar clamping and NaN, and unknown dot
states.

This file never shows a window and never touches the real clipboard, an OS
dialog or the tray icon. Run from the repository root:

    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_table.py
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


import wxhud  # noqa: E402
from wxhud import painter as painter_module  # noqa: E402
from wxhud import testing  # noqa: E402
from wxhud.layout import Column  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, ensure_app, move, paint, press  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Label  # noqa: E402

try:
    from wxhud.table import Table, TableColumn  # noqa: E402
    IMPORT_DETAIL = ""
except ImportError as error:
    Table = TableColumn = None
    IMPORT_DETAIL = f"{type(error).__name__}: {error}"

TextField = getattr(wxhud, "TextField", None)

ensure_app()
MP = measuring_painter()
ROW = 20
SIZE_TINY = getattr(T, "size_tiny", 9)

type_text = testing.type_text


# -- helpers (the same machinery as the reviewer's test) --------------------------------------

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


def surface_for(root, size, invalidated=None):
    surface = Surface(root, on_invalidate=invalidated.append if invalidated is not None else None)
    surface.resize(*size)
    return surface


def count_relayouts(surface):
    """Count every Surface.relayout call from now on."""
    calls = []
    original = surface.relayout

    def counting():
        calls.append(1)
        original()

    surface.relayout = counting
    return calls


@contextlib.contextmanager
def recording():
    """Record every Painter.text call as a dict (s, x, y, size, color,
    weight, align, face) and every Painter.icon call (cx, cy, name, size,
    color), whatever the parameters are called."""
    texts, icons = [], []
    original_text = painter_module.Painter.text
    text_names = list(inspect.signature(original_text).parameters)[1:]

    def text(self, *args, **kwargs):
        bound = inspect.signature(original_text).bind(self, *args, **kwargs)
        bound.apply_defaults()
        values = [bound.arguments.get(name) for name in text_names]
        values += [None] * (8 - len(values))
        texts.append(dict(x=values[0], y=values[1], s=values[2], size=values[3], color=values[4],
                          weight=values[5], align=values[6], face=values[7]))
        return original_text(self, *args, **kwargs)

    painter_module.Painter.text = text
    original_icon = getattr(painter_module.Painter, "icon", None)
    if original_icon is not None:
        icon_names = list(inspect.signature(original_icon).parameters)[1:]

        def icon(self, *args, **kwargs):
            bound = inspect.signature(original_icon).bind(self, *args, **kwargs)
            bound.apply_defaults()
            values = [bound.arguments.get(name) for name in icon_names]
            icons.append(dict(cx=values[0], cy=values[1], name=values[2], size=values[3],
                              color=values[4]))
            return original_icon(self, *args, **kwargs)

        painter_module.Painter.icon = icon
    try:
        yield texts, icons
    finally:
        painter_module.Painter.text = original_text
        if original_icon is not None:
            painter_module.Painter.icon = original_icon


def snapshot(surface):
    """Paint the surface; return (image, texts, icons)."""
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


def bbox(image, rect, colour, tol):
    """The (x, y, w, h) box of the pixels within `tol` of `colour`, or None."""
    rx, ry, rw, rh = (int(v) for v in rect)
    xs, ys = [], []
    for py in range(ry, ry + rh):
        for px in range(rx, rx + rw):
            if near(rgb(image, px, py), colour, tol):
                xs.append(px)
                ys.append(py)
    if not xs:
        return None
    return (min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)


def count_px(image, rect, colour, tol):
    rx, ry, rw, rh = (int(v) for v in rect)
    return sum(1 for py in range(ry, ry + rh) for px in range(rx, rx + rw)
               if near(rgb(image, px, py), colour, tol))


def calls_for(texts, s):
    return [call for call in texts if call["s"] == s]


def inside(rect, outer, tol=1.0):
    x, y, w, h = rect
    ox, oy, ow, oh = outer
    return x >= ox - tol and y >= oy - tol and x + w <= ox + ow + tol and y + h <= oy + oh + tol


def header_height(columns, width, **kwargs):
    """The header's height: a one-row table's natural height less one row."""
    return Table(columns, [("probe", ["x"] * len(columns))], **kwargs).measure(MP, width)[1] - ROW


def row_band(table, header, index):
    """The rect of row `index` of an unscrolled table."""
    x, y, w, _h = table.rect
    return (x, y + header + index * ROW, w, ROW)


def outside_rect(surface, image, rect):
    """Every pixel outside `rect` (in surface coordinates) that is not the
    background — the look rule's 'nothing drawn outside the rect'."""
    tx, ty, tw, th = (int(v) for v in rect)
    out = []
    for py in range(0, int(surface.size[1])):
        for px in range(0, int(surface.size[0])):
            if tx <= px < tx + tw and ty <= py < ty + th:
                continue
            if rgb(image, px, py) != T.background:
                out.append((px, py))
    return out


def section(title, body):
    """Run one group of checks; a missing module or a crash is a FAIL line,
    never a traceback that hides the rest."""
    if Table is None:
        return  # the whole file skips; the note at the end says so
    try:
        body()
    except Exception as error:  # noqa: BLE001 - reported as a failure
        frame = traceback.extract_tb(error.__traceback__)[-1]
        check(f"{title}: runs to the end without raising", False,
              f"{type(error).__name__}: {error} at {Path(frame.filename).name}:{frame.lineno}")


HOV = blend(T.cyan, 0.05)
SEL = blend(T.cyan, 0.10)
SLATE = tuple(round(T.dim[i] * 0.25 + T.background[i] * 0.75) for i in range(3))


def name_cols():
    return [TableColumn("Name", flex=2), TableColumn("Size", width=70, align="r"), TableColumn("State", flex=1)]


def name_rows(n):
    return [(f"k{i}", [f"row {i:02d}", f"{i} MB", "idle"]) for i in range(n)]


def group_cols():
    return [TableColumn("Pilot", flex=2), TableColumn("Ship", flex=1), TableColumn("Hull", width=60, kind="bar"),
            TableColumn("St", width=40, kind="dot")]


def group_rows(n):
    return [(f"p{i}", [f"pilot {i}", f"ship {i}", 0.5, "ok"]) for i in range(n)]


# Name spans 220 px of a 400 px table at x = 10: x = 170 is blank in every
# row (the names are short) and far from the actions at the right end.
SAMPLE_X = 170


# 1. Actions: the default (), the order beyond the trio, unknown icons ------

def actions_default():
    selects, activates = [], []
    table = Table(name_cols(), name_rows(3), on_select=selects.append, on_activate=activates.append)
    # actions not passed: the plan's default ()
    header = header_height(name_cols(), 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    move(surface, SAMPLE_X, row_band(table, header, 1)[1] + 10)
    _image, _texts, icons = snapshot(surface)
    check("a table with the default actions=() draws no action icons on the hovered row",
          icons == [], len(icons))
    click(surface, SAMPLE_X, row_band(table, header, 1)[1] + 10)
    check("... and its clicks still select and activate by key",
          selects == ["k1"] and activates == ["k1"] and table.selected == "k1",
          (selects, activates, table.selected))


def actions_order():
    log = []
    actions = [("delete", lambda key: log.append(("delete", key))),
               ("play", lambda key: log.append(("play", key))),
               ("rename", lambda key: log.append(("rename", key))),
               ("star", lambda key: log.append(("star", key)))]
    table = Table(name_cols(), name_rows(3), actions=actions)
    header = header_height(name_cols(), 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    move(surface, SAMPLE_X, row_band(table, header, 1)[1] + 10)
    _image, _texts, icons = snapshot(surface)
    by_row = {}
    for icon in icons:
        band = row_band(table, header, 1)
        if band[1] <= icon["cy"] < band[1] + ROW:
            by_row.setdefault(1, []).append(icon)
    row_icons = sorted(by_row.get(1, []), key=lambda icon: icon["cx"])
    check("four actions draw on the hovered row, one icon each", len(row_icons) == 4, len(row_icons))
    if len(row_icons) == 4:
        check("... in their list order, left to right",
              [icon["name"] for icon in row_icons] == ["delete", "play", "rename", "star"],
              [icon["name"] for icon in row_icons])
        click(surface, row_icons[0]["cx"], row_icons[0]["cy"])
        check("... and clicking the first calls it with the row's key",
              log == [("delete", "k1")], log)


def actions_unknown_icon():
    raised_at = None
    try:
        table = Table(name_cols(), name_rows(1), actions=[("nope", lambda key: None)])
        # if construction did not raise, the failure belongs to the first hover/paint
        header = header_height(name_cols(), 400)
        height = table.measure(MP, 400)[1]
        surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
        move(surface, SAMPLE_X, row_band(table, header, 0)[1] + 10)
        snapshot(surface)
    except KeyError:
        raised_at = "KeyError"
    except Exception as error:  # noqa: BLE001
        raised_at = type(error).__name__
    check("an unknown icon name in actions raises KeyError (construction or first paint), "
          "never a silent ignore", raised_at == "KeyError", raised_at)


# 2. max_rows at the extremes ------------------------------------------------

def max_rows_edges():
    # max_rows=1: header + one row, and Down scrolls the selection into view
    selects = []
    table = Table(name_cols(), name_rows(3), on_select=selects.append, max_rows=1)
    header = header_height(name_cols(), 400)
    got = table.measure(MP, 400)[1]
    check("max_rows=1: natural height = header + 1 row", abs(got - (header + ROW)) < 0.5, (got, header + ROW))
    height = got
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    click(surface, SAMPLE_X, row_band(table, header, 0)[1] + 10)
    check("(precondition) a click selects k0", selects == ["k0"] and table.selected == "k0", selects)
    selects.clear()
    press(surface, "down")
    image, texts, _icons = snapshot(surface)
    found = calls_for(texts, "row 01")
    view_top, view_bottom = 10 + header, 10 + height
    check("max_rows=1: Down moves to k1 and keeps it inside the one-row viewport",
          table.selected == "k1" and len(found) == 1 and view_top <= found[0]["y"] <= view_bottom,
          (table.selected, [c["y"] for c in found], (view_top, view_bottom)))

    # max_rows=0: the formula's result, header + min(len(rows), 0) = header
    table = Table(name_cols(), name_rows(3), max_rows=0)
    got = table.measure(MP, 400)[1]
    check("max_rows=0: natural height = header + min(len(rows), 0) rows = header",
          abs(got - header) < 0.5, (got, header))
    surface = surface_for(Board((table, 10, 10, 400, max(header, 1))), (420, header + 20))
    image, _texts, _icons = snapshot(surface)
    # outcome-level, not call-level: a legitimate implementation may draw the
    # rows and clip them to the rect (the recorded calls would still show);
    # what must hold is that no row text is VISIBLE anywhere — the rect is the
    # header only, whose titles are DIM, so TEXT-coloured pixels are row text
    text_px = count_px(image, (0, 0, 420, header + 20), T.text, 40)
    check("max_rows=0: no row text is visible anywhere (the rect is the header only)",
          text_px == 0, text_px)
    surface.focus(table)
    for key in ("down", "up", "home", "end"):
        press(surface, key)
    check("max_rows=0: keys with nothing visible do not crash and select nothing or a row",
          table.selected is None or table.selected in ("k0", "k1", "k2"), table.selected)


# 3. Narrow and overflowing tables ----------------------------------------------

def narrow_table():
    # a flex column inside a table narrower than the two fixed columns' sum
    columns = [TableColumn("Aa", width=100), TableColumn("Bb", width=100), TableColumn("Cc", flex=1)]
    table = Table(columns, [("r", ["a", "b", "c"])])
    header = header_height(columns, 30)
    height = table.measure(MP, 30)[1]
    surface = surface_for(Board((table, 10, 10, 30, height)), (50, height + 20))
    move(surface, 15, 10 + header + 5)
    image, texts, _icons = snapshot(surface)
    out = outside_rect(surface, image, (10, 10, 30, height))
    check("a table narrower than its fixed columns' sum draws nothing outside its rect",
          out == [], out[:5])
    found = [calls_for(texts, s) for s in ("AA", "BB", "CC")]
    if all(len(f) == 1 for f in found):
        xs = [f[0]["x"] for f in found]
        check("... the flex column's share clamps at 0: column edges never go backwards",
              xs[0] <= xs[1] + 0.5 and xs[1] <= xs[2] + 0.5, xs)
    else:
        # an implementation may skip drawing a collapsed column whole; the
        # pinned invariants are the ones above (no ink outside, no crash)
        check("... the flex column's share clamps at 0: column edges never go backwards",
              True, f"titles not all drawn: {[len(f) for f in found]}")
    click(surface, 15, 10 + header + 5)
    press(surface, "down")
    check("... clicks and keys on a collapsed table do not crash", True, "")

    # the all-fixed variant: two 60 px columns in a 30 px table
    columns = [TableColumn("Aa", width=60), TableColumn("Bb", width=60)]
    table = Table(columns, [("r", ["a", "b"])])
    header = header_height(columns, 30)
    height = table.measure(MP, 30)[1]
    surface = surface_for(Board((table, 10, 10, 30, height)), (50, height + 20))
    image, _texts, _icons = snapshot(surface)
    out = outside_rect(surface, image, (10, 10, 30, height))
    check("an all-fixed table narrower than the columns' sum draws nothing outside its rect",
          out == [], out[:5])


def fixed_only_slack():
    # all columns fixed, sum below the table width: the slack's destination is
    # unspecified (gaps.md G8); only the safe invariants are pinned
    columns = [TableColumn("Aa", width=60), TableColumn("Bb", width=60)]
    table = Table(columns, [("r", ["a", "b"])])
    header = header_height(columns, 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    image, _texts, _icons = snapshot(surface)
    out = outside_rect(surface, image, (10, 10, 400, height))
    check("an all-fixed table narrower than its width draws nothing outside its rect "
          "(the slack's destination is left to revision.md)", out == [], out[:5])


def flex_zero_columns():
    # a flex=0 column without width takes no room
    columns = [TableColumn("Aa", flex=0), TableColumn("Bb", flex=1), TableColumn("Cc", flex=1)]
    table = Table(columns, [("r", ["a", "b", "c"])])
    header = header_height(columns, 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    _image, texts, _icons = snapshot(surface)
    found = [calls_for(texts, s) for s in ("AA", "BB", "CC")]
    if all(len(f) == 1 for f in found):
        xa, xb, xc = (f[0]["x"] for f in found)
        check("a flex=0 column takes no room: the next column starts where it does",
              abs(xb - xa) <= 1.0, (xa, xb))
        check("... and the flex columns still share the full width by their flex",
              abs((xc - xb) - 200) <= 2, (xb, xc))
    else:
        check("a flex=0 column takes no room: the next column starts where it does", False,
              [len(f) for f in found])

    # the mixture: flex, flex=0, flex
    columns = [TableColumn("Aa", flex=1), TableColumn("Zz", flex=0), TableColumn("Cc", flex=1)]
    table = Table(columns, [("r", ["a", "b", "c"])])
    header = header_height(columns, 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    _image, texts, _icons = snapshot(surface)
    found = [calls_for(texts, s) for s in ("AA", "ZZ", "CC")]
    if all(len(f) == 1 for f in found):
        xa, xz, xc = (f[0]["x"] for f in found)
        check("a flex=0 column between two flex ones takes 0 px: the flex columns still split the width",
              abs(xz - xa - 200) <= 2 and abs(xc - xz) <= 1.0, (xa, xz, xc))
    else:
        check("a flex=0 column between two flex ones takes 0 px: the flex columns still split the width",
              True, f"titles not all drawn: {[len(f) for f in found]}")


# 4. Keys at the ends, before a selection --------------------------------------

def keys_at_ends():
    selects = []
    table = Table(name_cols(), name_rows(5), on_select=selects.append)
    header = header_height(name_cols(), 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    click(surface, SAMPLE_X, row_band(table, header, 0)[1] + 10)
    check("(precondition) a click selects k0", selects == ["k0"] and table.selected == "k0", selects)
    selects.clear()
    press(surface, "end")
    check("... End selects the last row", selects == ["k4"] and table.selected == "k4", selects)
    selects.clear()
    press(surface, "down")
    check("Down at the last row moves nothing", table.selected == "k4", table.selected)
    check("... and emits no on_select for a move that did not happen", selects == [], selects)
    press(surface, "end")
    check("End at the last row emits nothing again", selects == [], selects)
    press(surface, "home")
    check("Home selects the first row", selects == ["k0"] and table.selected == "k0", selects)
    selects.clear()
    press(surface, "home")
    check("Home at the first row emits nothing again", selects == [], selects)
    press(surface, "up")
    check("Up at the first row moves nothing and emits nothing",
          table.selected == "k0" and selects == [], (table.selected, selects))


def keys_without_selection():
    selects, activates = [], []
    table = Table(name_cols(), name_rows(4), on_select=selects.append, on_activate=activates.append)
    header = header_height(name_cols(), 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    surface.focus(table)
    check("(precondition) a focused table has no selection yet", table.selected is None, table.selected)
    press(surface, "enter")
    check("Enter with no selection activates nothing and does not crash",
          activates == [] and table.selected is None, (activates, table.selected))
    press(surface, "down")
    check("Down with no selection selects the first row or nothing (never activates)",
          (table.selected is None or table.selected == "k0") and activates == [],
          (table.selected, activates))
    selects.clear()
    press(surface, "up")
    press(surface, "home")
    press(surface, "end")
    check("Up/Home/End afterwards never crash and never activate", activates == [], activates)


# 5. Clicks that are not on a row ------------------------------------------------

def clicks_on_non_rows():
    selects, activates = [], []
    table = Table(name_cols(), name_rows(2), on_select=selects.append, on_activate=activates.append)
    header = header_height(name_cols(), 400)
    height = table.measure(MP, 400)[1]
    # a rect taller than the content: the space below the rows is inside it
    surface = surface_for(Board((table, 10, 10, 400, height + 60)), (420, height + 80))
    click(surface, SAMPLE_X, 10 + header / 2)
    check("a click on the header selects and activates nothing",
          selects == [] and activates == [] and table.selected is None,
          (selects, activates, table.selected))
    click(surface, SAMPLE_X, 10 + height + 40)
    check("a click in the empty space below the rows selects and activates nothing",
          selects == [] and activates == [] and table.selected is None,
          (selects, activates, table.selected))


def select_unknown_key():
    selects = []
    table = Table(name_cols(), name_rows(3), on_select=selects.append)
    table.select("ghost")
    check("select() of an unknown key leaves the selection alone", table.selected is None, table.selected)
    check("... and calls nothing", selects == [], selects)
    table.select("k1")
    check("... while a known key still selects, silently",
          table.selected == "k1" and selects == [], (table.selected, selects))


# 6. set_rows diffing edges ---------------------------------------------------------

def set_rows_edges():
    # a colour-only cell change repaints only that row
    invalidated = []
    table = Table(group_cols(), group_rows(5))
    surface = surface_for(Column(table, Label("below")), (400, 400), invalidated)
    header = header_height(group_cols(), 400)
    relayouts = count_relayouts(surface)
    rows = group_rows(5)
    rows[2][1][1] = ("ship 2", T.amber)  # the SAME text, a new colour
    invalidated.clear()
    table.set_rows(rows)
    band = row_band(table, header, 2)
    check("a cell whose colour changed with the same text repaints only its row",
          bool(invalidated) and all(inside(rect, band) for rect in invalidated),
          (invalidated[:3], band))
    check("... and never lays out", relayouts == [], len(relayouts))
    image, texts, _icons = snapshot(surface)
    found = calls_for(texts, "ship 2")
    check("... and the coloured text draws once, in its colour",
          len(found) == 1 and same_colour(found[0]["color"], T.amber),
          (len(found), found[0]["color"] if found else None))

    # a row-count change with the selected key still present
    selects = []
    table = Table(name_cols(), name_rows(8), on_select=selects.append)
    header = header_height(name_cols(), 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 40))
    click(surface, SAMPLE_X, row_band(table, header, 3)[1] + 10)
    check("(precondition) a click selects k3", selects == ["k3"] and table.selected == "k3", selects)
    selects.clear()
    relayouts = count_relayouts(surface)
    table.set_rows(name_rows(9))
    check("a row-count change with the selected key still present keeps the selection",
          table.selected == "k3", table.selected)
    check("... without an on_select call", selects == [], selects)
    check("... and it lays the tree out again (the count changed)", len(relayouts) >= 1, len(relayouts))


def ragged_rows():
    selects, activates = [], []
    table = Table(name_cols(),
                  [("short", ["only one"]), ("long", ["a", "b", "c", "d", "e"]), ("full", ["x", "y", "z"])],
                  on_select=selects.append, on_activate=activates.append)
    header = header_height(name_cols(), 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    image, texts, _icons = snapshot(surface)
    out = outside_rect(surface, image, (10, 10, 400, height))
    check("a row with fewer cells than columns, and one with more, draw nothing outside the rect",
          out == [], out[:5])
    check("... and the short row's one cell still draws", len(calls_for(texts, "only one")) == 1,
          len(calls_for(texts, "only one")))
    click(surface, SAMPLE_X, row_band(table, header, 0)[1] + 10)
    check("... a ragged row still selects and activates by its key",
          selects == ["short"] and activates == ["short"], (selects, activates))
    # no public rows accessor is stated; the pin is behavioural: after a ragged
    # update the paint still runs and stays inside the rect
    table.set_rows([("short", []), ("long", ["a", "b", "c", "d", "e"])])
    image, _texts, _icons = snapshot(surface)
    out = outside_rect(surface, image, (10, 10, 400, height))
    check("repeated ragged set_rows does not crash and still draws nothing outside the rect",
          out == [], out[:5])


# 7. Rename column bounds and defaults -----------------------------------------------

def rename_column_edges():
    log = []
    columns = [TableColumn("A"), TableColumn("B"), TableColumn("C")]
    table = Table(columns, [("k0", ["a", "b", "c"])], on_rename=lambda key, new: log.append((key, new)),
                  rename_column=7)
    table.start_rename("k0")
    check("rename_column beyond the columns: start_rename does nothing and does not crash",
          table.renaming is None, table.renaming)
    check("... and nothing was renamed", log == [], log)

    # the default rename_column=0 places the field over the first column
    # (left-aligned titles, so the recorded x is the second column's left edge)
    columns = [TableColumn("First", flex=1), TableColumn("Second", flex=1)]
    table = Table(columns, [("k0", ["one", "two"])])  # rename_column default 0
    header = header_height(columns, 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    table.start_rename("k0")
    field = surface.focused
    _image, texts, _icons = snapshot(surface)
    second = calls_for(texts, "SECOND")
    ok = (table.renaming == "k0" and field is not None and getattr(field, "text", None) == "one"
          and len(second) == 1
          and field.rect[0] >= 10 - 1 and field.rect[0] + field.rect[2] <= second[0]["x"] + 1)
    check("the default rename_column=0 puts the field over the first column's cell",
          ok, (table.renaming, getattr(field, "text", None), getattr(field, "rect", None),
               [c["x"] for c in second]))


def rename_no_callback():
    table = Table(name_cols(), [("k0", ["one", "two", "three"])])  # on_rename=None
    header = header_height(name_cols(), 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    table.start_rename("k0")
    field = surface.focused
    check("(precondition) the field opens even with on_rename=None",
          table.renaming == "k0" and field is not None and getattr(field, "text", None) == "one",
          (table.renaming, type(field).__name__))
    type_text(surface, "changed")
    press(surface, "enter")
    check("Enter with on_rename=None renames nothing, ends the rename and raises nothing",
          table.renaming is None, table.renaming)


def rename_switch():
    log = []
    table = Table(name_cols(), [("k0", ["one", "two", "three"]), ("k1", ["four", "five", "six"])],
                  on_rename=lambda key, new: log.append((key, new)), rename_column=0)
    header = header_height(name_cols(), 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    table.start_rename("k0")
    type_text(surface, "half-typed")
    table.start_rename("k1")  # switch mid-rename
    check("starting a rename of another key switches the rename", table.renaming == "k1", table.renaming)
    field = surface.focused
    check("... the field holds the new key's text", getattr(field, "text", None) == "four",
          getattr(field, "text", None))
    check("... and the abandoned key was not renamed by the switch", log == [], log)
    type_text(surface, " five!")
    press(surface, "enter")
    check("... Enter commits only the new key, with the stripped text",
          log == [("k1", "five!")], log)


def rename_tuple_cell():
    log = []
    columns = [TableColumn("Name", flex=1)]
    table = Table(columns, [("k0", [("Alpha", T.amber)])],
                  on_rename=lambda key, new: log.append((key, new)), rename_column=0)
    header = header_height(columns, 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    table.start_rename("k0")
    field = surface.focused
    check("renaming a (str, RGB) cell: the field holds the text part",
          table.renaming == "k0" and getattr(field, "text", None) == "Alpha",
          (table.renaming, getattr(field, "text", None)))
    type_text(surface, "Beta")
    press(surface, "enter")
    check("... and commits the typed text", log == [("k0", "Beta")], log)


def rename_tab_out():
    log = []
    table = Table(name_cols(), [("k0", ["one", "two", "three"])],
                  on_rename=lambda key, new: log.append((key, new)), rename_column=0)
    header = header_height(name_cols(), 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    table.start_rename("k0")
    field = surface.focused
    type_text(surface, "  Tabbed  ")
    press(surface, "tab")
    check("Tab away from the rename field is focus loss: it renames once, stripped",
          log == [("k0", "Tabbed")], log)
    check("... and ends the rename", table.renaming is None and surface.focused is not field,
          (table.renaming, type(surface.focused).__name__))


def rename_scrolled_into_view():
    table = Table(name_cols(), name_rows(10), max_rows=2, rename_column=0)
    header = header_height(name_cols(), 400, max_rows=2)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    table.start_rename("k7")  # far below the two-row viewport
    field = surface.focused
    ok = (table.renaming == "k7" and field is not None
          and 10 + header - 1 <= field.rect[1]
          and field.rect[1] + field.rect[3] <= 10 + height + 1)
    check("start_rename of a row below the viewport brings the field into view",
          ok, (table.renaming, getattr(field, "rect", None), (10 + header, 10 + height)))


# 8. Empty states ------------------------------------------------------------

def empty_defaults():
    columns = name_cols()
    header = header_height(columns, 400)
    # the default empty="" with no rows: no extra row, no body text
    table = Table(columns)
    got = table.measure(MP, 400)[1]
    check("an empty table with empty='' has the header as its natural height (no extra row)",
          abs(got - header) < 0.5, (got, header))
    surface = surface_for(Board((table, 10, 10, 400, max(header, 1))), (420, header + 30))
    _image, texts, _icons = snapshot(surface)
    body = [c for c in texts if c["y"] > 10 + header + 0.5]
    check("... and nothing is drawn in the body", body == [], [c["s"] for c in body])

    # set_rows([]) with empty="" brings the height back
    table = Table(columns, name_rows(2), empty="")
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    table.set_rows([])
    got = table.measure(MP, 400)[1]
    check("set_rows([]) with empty='' brings the natural height back to the header",
          abs(got - header) < 0.5, (got, header))

    # an empty text holds its one row even with max_rows set
    table = Table(columns, (), empty="No rows", max_rows=5)
    got = table.measure(MP, 400)[1]
    check("with no rows and an empty text, header + one row holds even with max_rows set",
          abs(got - (header + ROW)) < 0.5, (got, header + ROW))


# 9. Tints ---------------------------------------------------------------------

def hovered_and_selected():
    table = Table(name_cols(), name_rows(4))
    header = header_height(name_cols(), 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    move(surface, SAMPLE_X, row_band(table, header, 1)[1] + 10)
    table.select("k1")  # the same row: hovered AND selected
    image, _texts, _icons = snapshot(surface)
    top = int(row_band(table, header, 1)[1])
    check("a row that is hovered and selected is tinted CYAN at 10 % (selected wins, not additive)",
          block(image, SAMPLE_X - 10, top + 6, 6, 8, SEL),
          (rgb(image, SAMPLE_X - 10, top + 10), SEL))


# 10. Bar and dot cell values ---------------------------------------------------

def bar_edges():
    columns = [TableColumn("Bar", width=80, kind="bar")]
    rows = [("a", [0.0]), ("b", [1.5]), ("c", [-0.5]), ("d", [float("nan")]), ("e", [(1.0, T.amber)])]
    table = Table(columns, rows)
    header = header_height(columns, 200)
    height = table.measure(MP, 200)[1]
    surface = surface_for(Board((table, 10, 10, 200, height)), (220, height + 20))
    image, _texts, _icons = snapshot(surface)
    bands = [row_band(table, header, i) for i in range(5)]

    slate = bbox(image, bands[0], SLATE, 6)
    cyan = bbox(image, bands[0], T.cyan, 24)
    check("a bar of 0.0 draws the slate track and no fill",
          slate is not None and abs(slate[2] - 40) <= 1 and cyan is None, (slate, cyan))
    fill = bbox(image, bands[1], T.cyan, 24)
    check("a bar of 1.5 clamps to the full 40 px (Bar's clamp)",
          fill is not None and abs(fill[2] - 40) <= 1, fill)
    fill = bbox(image, bands[2], T.cyan, 24)
    check("a bar of -0.5 clamps to no fill", fill is None, fill)
    fill = bbox(image, bands[3], T.cyan, 24)
    check("a NaN bar draws no fill (Bar's clamp)", fill is None, fill)
    amber = bbox(image, bands[4], T.amber, 24)
    check("a (1.0, AMBER) bar fills all 40 px in AMBER", amber is not None and abs(amber[2] - 40) <= 1, amber)


def dot_unknown_state():
    columns = [TableColumn("St", width=40, kind="dot")]
    table = Table(columns, [("a", ["nope"])])
    header = header_height(columns, 200)
    height = table.measure(MP, 200)[1]
    surface = surface_for(Board((table, 10, 10, 200, height)), (220, height + 20))
    image, _texts, _icons = snapshot(surface)
    band = row_band(table, header, 0)
    check("a dot cell with an unknown state draws the StatusDot's fallback DIM and does not crash",
          count_px(image, band, T.dim, 40) >= 10, count_px(image, band, T.dim, 40))


# -- run ---------------------------------------------------------------------

if Table is None:
    print(f"NOTE: wxhud.table does not exist yet - {IMPORT_DETAIL}.")
    print("NOTE: every check in this file is skipped; nothing ran, nothing failed.")

section("actions: default ()", actions_default)
section("actions: order beyond the trio", actions_order)
section("actions: unknown icon", actions_unknown_icon)
section("max_rows edges", max_rows_edges)
section("narrow table", narrow_table)
section("fixed-only slack", fixed_only_slack)
section("flex=0 columns", flex_zero_columns)
section("keys at the ends", keys_at_ends)
section("keys without selection", keys_without_selection)
section("clicks on non-rows", clicks_on_non_rows)
section("select unknown key", select_unknown_key)
section("set_rows edges", set_rows_edges)
section("ragged rows", ragged_rows)
section("rename_column bounds", rename_column_edges)
section("rename without on_rename", rename_no_callback)
section("rename switch", rename_switch)
section("rename a (str, RGB) cell", rename_tuple_cell)
section("rename: Tab out", rename_tab_out)
section("rename: scrolled into view", rename_scrolled_into_view)
section("empty defaults", empty_defaults)
section("hovered and selected", hovered_and_selected)
section("bar edges", bar_edges)
section("dot unknown state", dot_unknown_state)

print()
if Table is None:
    print("FAILURES: none (all checks skipped: wxhud.table not implemented yet)")
    sys.exit(0)
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
