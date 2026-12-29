r"""Acceptance tests for wxhud plan 2, task 4: the table with inline rename
(review item 131).

Written by the reviewer before the code: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong). The plan's task 4 Interfaces block is
binding: docs/superpowers/plans/2026-12-20-wxhud-input-window.md. Review
Focus items 3 and 5 belong to this task.

Rules these checks pin:
- TableColumn(title, width=None, flex=1, kind="text", align="l"): a fixed
  width or a flex share of what the fixed columns leave, together filling
  the table's width; kinds "text" (str or (str, RGB)), "bar" (float or
  (float, RGB), a 40 x 6 bar on the slate track) and "dot" (a StatusDot
  state, the StatusDot's colour); align l / r / c places the cell text.
- Table(columns, rows=(), on_select=None, on_activate=None, actions=(),
  on_rename=None, rename_column=0, max_rows=None, empty=""), focusable;
  rows are (key, cells); set_rows(rows), selected, select(key) (silent),
  start_rename(key), renaming. Exported from wxhud with TableColumn.
- Look (the mockup's table): the titles upper case, 9 px bold DIM; cells
  11 px, TEXT unless the cell gives its colour; a header row then 20 px
  rows; hover tints a row CYAN at 5 %, the selected row CYAN at 10 %;
  `empty` in DIM when there are no rows; nothing drawn outside the rect.
- Natural height = header + min(len(rows), max_rows) rows (all rows when
  max_rows is None); with more rows they scroll inside under a header that
  stays put.
- A click selects (on_select(key)) and activates (on_activate(key)), each
  once; Up / Down / Home / End move the selection with on_select only and
  keep the selected row inside the viewport; Enter activates the selected
  row.
- The actions are plain IconButtons (DIM glyphs) at the right end of the
  hovered row and of the selected row, in their list order, on no other
  row; the pointer on one keeps its row hovered; a click on one calls it
  with that row's key and neither selects nor activates.
- set_rows keeps the selection by key (cleared silently when the key is
  gone), repaints only the rows whose cells changed (nothing when none
  did) and calls Surface.relayout only when the number of rows changes;
  hovering rows and showing their actions call it never (the GROUP table
  at 5 Hz, Review Focus 5).
- Rename: a TextField over the rename_column cell of that row, holding its
  text, all selected and focused; the cell's own text is not drawn under
  it. Enter or focus loss (a click elsewhere, a click on another row, the
  focus cleared) calls on_rename(key, new) once with the stripped text
  when it is non-empty and differs from the cell's; blank or unchanged
  text renames nothing; Enter and Escape end the rename either way, and
  Escape renames nothing; Enter in the field activates nothing.
  set_rows keeps the same field, focused, with its typed text, over the
  key's new row while the key exists, and ends the rename — renaming
  nothing — when the key is gone (Review Focus 3).

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_table.py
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
from wxhud.events import KeyEvent  # noqa: E402
from wxhud.layout import Column  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, ensure_app, move, paint, press  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Button, Label  # noqa: E402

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


def type_text(surface, text):
    """testing.type_text when it exists (plan 2 task 1), else the same events."""
    helper = getattr(testing, "type_text", None)
    if helper is not None:
        helper(surface, text)
        return
    for char in text:
        surface.dispatch_key(KeyEvent("char", char=char))


# -- helpers ----------------------------------------------------------------------------------------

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


def edges(call):
    """The left and right edge of a recorded text call."""
    kwargs = {"face": call["face"]} if call["face"] else {}
    width = MP.text_width(call["s"], call["size"], call["weight"], **kwargs)
    align = call["align"] or "l"
    left = call["x"] - width if align == "r" else (call["x"] - width / 2 if align == "c" else call["x"])
    return left, left + width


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


def selected_band(image, table, header, x):
    """The y span (top, bottom) of the selected tint at column x inside the
    table, or None; also whether it is one contiguous run."""
    tx, ty, tw, th = (int(v) for v in table.rect)
    ys = [py for py in range(ty + int(header), ty + th) if near(rgb(image, x, py), SEL, 3)]
    if not ys:
        return None, True
    return (ys[0], ys[-1] + 1), ys == list(range(ys[0], ys[-1] + 1))


def section(title, body):
    """Run one group of checks; a missing module or a crash is a FAIL line,
    never a traceback that hides the rest."""
    if Table is None:
        check(f"{title}: wxhud.table provides Table and TableColumn", False, IMPORT_DETAIL)
        return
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


# Name spans 220 px of a 400 px table at x = 10: x = 170 is blank in every
# row (the names are short) and far from the actions at the right end.
SAMPLE_X = 170


# 1. Interfaces ------------------------------------------------------------------------------------

def interfaces():
    check("wxhud exports Table and TableColumn",
          getattr(wxhud, "Table", None) is Table and getattr(wxhud, "TableColumn", None) is TableColumn)
    parameters = inspect.signature(TableColumn).parameters
    check("TableColumn(title, width, flex, kind, align)",
          list(parameters) == ["title", "width", "flex", "kind", "align"], list(parameters))
    defaults = {name: p.default for name, p in parameters.items() if p.default is not inspect.Parameter.empty}
    check("... with the plan's defaults", defaults == {"width": None, "flex": 1, "kind": "text", "align": "l"},
          defaults)
    column = TableColumn("Pilot")
    fields = tuple(getattr(column, name, "?") for name in ("title", "width", "flex", "kind", "align"))
    check("... and the same names as attributes", fields == ("Pilot", None, 1, "text", "l"), fields)
    parameters = inspect.signature(Table).parameters
    expected = ["columns", "rows", "on_select", "on_activate", "actions", "on_rename", "rename_column",
                "max_rows", "empty", "header", "multi"]
    check("Table(columns, rows, on_select, on_activate, actions, on_rename, rename_column, max_rows, empty, header, multi)",
          list(parameters) == expected, list(parameters))
    defaults = {name: p.default for name, p in parameters.items() if p.default is not inspect.Parameter.empty}
    check("... with the plan's defaults",
          defaults == {"rows": (), "on_select": None, "on_activate": None, "actions": (), "on_rename": None,
                       "rename_column": 0, "max_rows": None, "empty": "", "header": True, "multi": False}, defaults)
    check("a Table is focusable", Table.focusable is True)
    table = Table(name_cols(), name_rows(3))
    check("set_rows, select and start_rename are methods",
          all(callable(getattr(table, name, None)) for name in ("set_rows", "select", "start_rename")))
    check("selected and renaming start as None",
          getattr(table, "selected", "?") is None and getattr(table, "renaming", "?") is None,
          (getattr(table, "selected", "?"), getattr(table, "renaming", "?")))
    selects = []
    table = Table(name_cols(), name_rows(3), on_select=selects.append)
    table.select("k1")
    check("select(key) selects silently", table.selected == "k1" and selects == [], (table.selected, selects))


# 2. Natural height ----------------------------------------------------------------------------------

def natural_height():
    header = header_height(name_cols(), 400)
    check("the header row has room for its 9 px titles", header > SIZE_TINY, header)

    def height(n, **kwargs):
        return Table(name_cols(), name_rows(n), **kwargs).measure(MP, 400)[1]

    got = [height(n) - header for n in (1, 3, 10, 30)]
    check("natural height = header + 20 px per row without max_rows", got == [20, 60, 200, 600], got)
    got = [height(n, max_rows=5) - header for n in (1, 3, 5, 6, 30)]
    check("natural height = header + min(len(rows), max_rows) rows", got == [20, 60, 100, 100, 100], got)


# 3. Header and cells: text, colours, bars, dots, widths, alignment --------------------------------

def look():
    columns = [TableColumn("Pilot", flex=2), TableColumn("Hull", width=60, kind="bar"),
               TableColumn("Status", width=60, kind="dot"), TableColumn("Shard", flex=1)]
    rows = [("pepe", ["Pepe", 0.5, "ok", "use1b-010"]),
            ("ana", ["Ana", (0.25, T.green), "error", ("euw1b-117", T.amber)]),
            ("luis", ["Luis", 1.0, "warn", ("Cutlass", T.dim)])]
    table = Table(columns, rows)
    header = header_height(columns, 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 30))
    image, texts, _icons = snapshot(surface)

    titles = [calls_for(texts, title) for title in ("PILOT", "HULL", "STATUS", "SHARD")]
    check("each title is drawn once, in upper case", all(len(found) == 1 for found in titles),
          [len(found) for found in titles])
    if all(len(found) == 1 for found in titles):
        calls = [found[0] for found in titles]
        check("... at 9 px bold", all(c["size"] == SIZE_TINY and c["weight"] >= 600 for c in calls),
              [(c["size"], c["weight"]) for c in calls])
        check("... in DIM", all(same_colour(c["color"], T.dim) for c in calls), [c["color"] for c in calls])
        check("... inside the header row", all(10 < c["y"] <= 10 + header for c in calls),
              ([c["y"] for c in calls], header))
    for s in ("Pilot", "Hull", "Status", "Shard"):
        if calls_for(texts, s):
            check(f"the title {s!r} is not drawn as given (only upper case)", False)

    cells = {s: calls_for(texts, s) for s in ("Pepe", "Ana", "Luis", "use1b-010", "euw1b-117", "Cutlass")}
    check("every text cell is drawn once", all(len(found) == 1 for found in cells.values()),
          {s: len(found) for s, found in cells.items()})
    if all(len(found) == 1 for found in cells.values()):
        c = {s: found[0] for s, found in cells.items()}
        check("cells are 11 px and not bold", all(x["size"] == T.size_small and x["weight"] < 600 for x in c.values()),
              [(x["size"], x["weight"]) for x in c.values()])
        check("a plain str cell is TEXT", same_colour(c["Pepe"]["color"], T.text) and same_colour(c["use1b-010"]["color"], T.text),
              (c["Pepe"]["color"], c["use1b-010"]["color"]))
        check("a (str, RGB) cell is drawn in its colour",
              same_colour(c["euw1b-117"]["color"], T.amber) and same_colour(c["Cutlass"]["color"], T.dim),
              (c["euw1b-117"]["color"], c["Cutlass"]["color"]))
        baselines = [c["Pepe"]["y"], c["Ana"]["y"], c["Luis"]["y"]]
        check("each row's text sits 20 px below the previous row's",
              abs(baselines[1] - baselines[0] - ROW) < 0.01 and abs(baselines[2] - baselines[1] - ROW) < 0.01,
              baselines)
        check("the first row's text is below the header",
              row_band(table, header, 0)[1] < baselines[0] <= row_band(table, header, 0)[1] + ROW,
              (baselines[0], row_band(table, header, 0)))

    band0, band1, band2 = (row_band(table, header, i) for i in range(3))
    fill = bbox(image, band0, T.cyan, 24)
    check("a bar cell of 0.5 fills 20 of its 40 px, 6 px tall, inside its row",
          fill is not None and abs(fill[2] - 20) <= 1 and abs(fill[3] - 6) <= 1, fill)
    track = [bbox(image, band0, SLATE, 6), fill]
    if None not in track:
        left = min(track[0][0], track[1][0])
        right = max(track[0][0] + track[0][2], track[1][0] + track[1][2])
        check("... on the slate track: 40 px in all", abs(right - left - 40) <= 1, (track, right - left))
    else:
        check("... on the slate track: 40 px in all", False, track)
    fill = bbox(image, band1, T.green, 24)
    check("a (0.25, GREEN) bar cell fills 10 px in GREEN", fill is not None and abs(fill[2] - 10) <= 1, fill)
    fill = bbox(image, band2, T.cyan, 24)
    check("a bar cell of 1.0 fills all 40 px", fill is not None and abs(fill[2] - 40) <= 1, fill)

    dot = bbox(image, band0, T.green, 40)
    check("an 'ok' dot cell draws an 8 px GREEN dot", dot is not None and 6 <= dot[2] <= 10 and 6 <= dot[3] <= 10
          and count_px(image, band0, T.green, 40) >= 20, (dot, count_px(image, band0, T.green, 40)))
    check("an 'error' dot cell is RED", count_px(image, band1, T.red, 40) >= 20, count_px(image, band1, T.red, 40))
    check("a 'warn' dot cell is AMBER", count_px(image, band2, T.amber, 40) >= 20,
          count_px(image, band2, T.amber, 40))
    check("no row is tinted before any hover or selection",
          all(block(image, SAMPLE_X, int(band[1]) + 6, 6, 8, T.background) for band in (band0, band1, band2)))

    # widths: a fixed width, flex shares of the rest, filling the table
    columns = [TableColumn("Aa", width=100), TableColumn("Bb", flex=1), TableColumn("Cc", flex=2),
               TableColumn("Dd", width=50)]
    table = Table(columns, [("r", ["a", "b", "c", "d"])])
    height = table.measure(MP, 500)[1]
    surface = surface_for(Board((table, 10, 10, 500, height)), (520, height + 20))
    _image, texts, _icons = snapshot(surface)
    xs = [calls_for(texts, s) for s in ("AA", "BB", "CC", "DD")]
    if all(len(found) == 1 for found in xs):
        a, b, c, d = (found[0]["x"] for found in xs)
        pad = a - 10
        check("a fixed width column is that wide", abs(b - a - 100) <= 1, (a, b))
        check("flex columns share the rest by their flex", abs((d - c) - 2 * (c - b)) <= 1.5, (b, c, d))
        check("the columns fill the table's width", abs(d - pad + 50 - 510) <= 2, (d, pad))
    else:
        check("the four titles are drawn once each", False, [len(found) for found in xs])

    # alignment
    columns = [TableColumn("N"), TableColumn("R", width=90, align="r"), TableColumn("C", width=90, align="c")]
    table = Table(columns, [("a", ["x", "1", "7"]), ("b", ["yyyyy", "22222", "88888"])])
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 20))
    _image, texts, _icons = snapshot(surface)
    found = [calls_for(texts, s) for s in ("x", "yyyyy", "1", "22222", "7", "88888")]
    if all(len(f) == 1 for f in found):
        e = [edges(f[0]) for f in found]
        check("align 'l' lines the left edges up", abs(e[0][0] - e[1][0]) <= 1, (e[0], e[1]))
        check("align 'r' lines the right edges up", abs(e[2][1] - e[3][1]) <= 1 and e[3][0] < e[2][0] - 10,
              (e[2], e[3]))
        check("align 'c' lines the centres up", abs(sum(e[4]) / 2 - sum(e[5]) / 2) <= 1 and e[5][0] < e[4][0] - 5,
              (e[4], e[5]))
    else:
        check("every aligned cell is drawn once", False, [len(f) for f in found])


# 4. Hover, selection, actions ------------------------------------------------------------------------

def hover_and_actions():
    log = {"select": [], "activate": [], "play": [], "rename": [], "delete": []}
    actions = [(name, (lambda n: lambda key: log[n].append(key))(name)) for name in ("play", "rename", "delete")]
    table = Table(name_cols(), name_rows(6), on_select=log["select"].append, on_activate=log["activate"].append,
                  actions=actions)
    header = header_height(name_cols(), 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 60))
    relayouts = count_relayouts(surface)
    bands = [row_band(table, header, i) for i in range(6)]

    def mid(i):
        return bands[i][1] + ROW / 2

    def icons_by_row(icons):
        rows = {}
        for icon in icons:
            for i, band in enumerate(bands):
                if band[1] <= icon["cy"] < band[1] + ROW:
                    rows.setdefault(i, []).append(icon)
        return rows

    move(surface, SAMPLE_X, mid(2))
    image, _texts, icons = snapshot(surface)
    top = int(bands[2][1])
    check("a hovered row is tinted CYAN at 5 %", block(image, SAMPLE_X - 10, top + 6, 6, 8, HOV),
          (rgb(image, SAMPLE_X - 10, top + 10), HOV))
    check("... and its neighbours are not",
          all(block(image, SAMPLE_X - 10, int(bands[i][1]) + 6, 6, 8, T.background) for i in (1, 3)),
          [rgb(image, SAMPLE_X - 10, int(bands[i][1]) + 10) for i in (1, 3)])
    by_row = icons_by_row(icons)
    check("the actions are drawn on the hovered row only", sorted(by_row) == [2], sorted(by_row))
    if 2 in by_row:
        row_icons = sorted(by_row[2], key=lambda icon: icon["cx"])
        check("... one icon per action, in their order",
              [icon["name"] for icon in row_icons] == ["play", "rename", "delete"],
              [icon["name"] for icon in row_icons])
        check("... at the right end of the row", all(icon["cx"] > 10 + 400 * 0.6 for icon in row_icons),
              [icon["cx"] for icon in row_icons])
        check("... as plain icon buttons: DIM glyphs", all(same_colour(icon["color"], T.dim) for icon in row_icons),
              [icon["color"] for icon in row_icons])
        delete = row_icons[-1]
    else:
        delete = None

    table.select("k4")
    image, _texts, icons = snapshot(surface)
    top = int(bands[4][1])
    check("the selected row is tinted CYAN at 10 %", block(image, SAMPLE_X - 10, top + 6, 6, 8, SEL),
          (rgb(image, SAMPLE_X - 10, top + 10), SEL))
    check("... while the hovered row keeps its 5 %", block(image, SAMPLE_X - 10, int(bands[2][1]) + 6, 6, 8, HOV))
    by_row = icons_by_row(icons)
    check("the actions are drawn on the hovered and the selected row, on no other", sorted(by_row) == [2, 4],
          sorted(by_row))
    check("... in full on each", all(len(by_row.get(i, [])) == 3 for i in (2, 4)),
          {i: len(icons) for i, icons in by_row.items()})

    move(surface, SAMPLE_X, mid(3))
    _image, _texts, icons = snapshot(surface)
    check("the pointer on the next row moves the actions with it", sorted(icons_by_row(icons)) == [3, 4],
          sorted(icons_by_row(icons)))
    for i in range(6):
        move(surface, SAMPLE_X - 40 + i * 7, mid(i))
        move(surface, SAMPLE_X + 20, mid(i) + 3)
    move(surface, SAMPLE_X, mid(3))
    if delete is not None:
        move(surface, delete["cx"], mid(3))
        _image, _texts, icons = snapshot(surface)
        check("with the pointer on an action icon its row stays hovered with its actions",
              sorted(icons_by_row(icons)) == [3, 4], sorted(icons_by_row(icons)))
        click(surface, delete["cx"], mid(3))
        check("a click on an action icon calls it with that row's key", log["delete"] == ["k3"], log["delete"])
        check("... and neither selects nor activates",
              log["select"] == [] and log["activate"] == [] and table.selected == "k4",
              (log["select"], log["activate"], table.selected))
    move(surface, SAMPLE_X, height + 40)
    _image, _texts, icons = snapshot(surface)
    by_row = icons_by_row(icons)
    check("with the pointer outside the table only the selected row shows its actions", sorted(by_row) == [4],
          sorted(by_row))
    if 4 in by_row:
        play = sorted(by_row[4], key=lambda icon: icon["cx"])[0]
        click(surface, play["cx"], mid(4))
        check("a click on the selected row's first action calls it with that row's key", log["play"] == ["k4"],
              log["play"])
        check("... and neither selects nor activates", log["select"] == [] and log["activate"] == [],
              (log["select"], log["activate"]))
    check("hovering rows and showing their actions never calls Surface.relayout (Review Focus 5)",
          relayouts == [], len(relayouts))


# 5. Click, keys, scrolling ---------------------------------------------------------------------------

def click_and_keys():
    selects, activates = [], []
    table = Table(name_cols(), name_rows(6), on_select=selects.append, on_activate=activates.append)
    header = header_height(name_cols(), 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 40))
    click(surface, SAMPLE_X, row_band(table, header, 2)[1] + 10)
    check("a click on a row calls on_select and on_activate once with its key",
          selects == ["k2"] and activates == ["k2"], (selects, activates))
    check("... and selects it", table.selected == "k2", table.selected)
    click(surface, SAMPLE_X, row_band(table, header, 0)[1] + 10)
    check("a click on another row does the same for that row",
          selects == ["k2", "k0"] and activates == ["k2", "k0"], (selects, activates))
    press(surface, "enter")
    check("Enter activates the selected row and selects nothing",
          activates == ["k2", "k0", "k0"] and selects == ["k2", "k0"], (selects, activates))
    press(surface, "down")
    check("Down selects the next row: on_select only", selects == ["k2", "k0", "k1"] and len(activates) == 3,
          (selects, activates))

    selects, activates = [], []
    table = Table(name_cols(), name_rows(30), on_select=selects.append, on_activate=activates.append,
                  actions=[("play", lambda key: None)], max_rows=5)
    header = header_height(name_cols(), 400, max_rows=5)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 60))
    view_top, view_bottom = 10 + header, 10 + height
    click(surface, SAMPLE_X, view_top + 10)
    check("(precondition) a click on the first row of 30 selects k0", selects == ["k0"] and activates == ["k0"],
          (selects, activates))
    selects.clear()
    activates.clear()
    move(surface, SAMPLE_X, height + 40)

    def visible(key, name, label):
        image, texts, _icons = snapshot(surface)
        span, contiguous = selected_band(image, table, header, SAMPLE_X)
        found = calls_for(texts, name)
        ok = (table.selected == key and span is not None and contiguous and span[1] - span[0] >= 16
              and view_top <= span[0] and span[1] <= view_bottom
              and len(found) == 1 and span[0] <= found[0]["y"] <= span[1])
        check(f"{label} keeps the selected row inside the viewport", ok,
              (table.selected, span, contiguous, [c["y"] for c in found], (view_top, view_bottom)))

    for _ in range(7):
        press(surface, "down")
    check("Down x7 calls on_select with each row in turn and never on_activate",
          selects == [f"k{i}" for i in range(1, 8)] and activates == [], (selects, activates))
    visible("k7", "row 07", "Down x7 in a 30-row table of max_rows=5")
    press(surface, "end")
    check("End selects the last row: on_select only", selects[-1:] == ["k29"] and activates == [],
          (selects[-1:], activates))
    visible("k29", "row 29", "End")
    press(surface, "up")
    check("Up selects the previous row: on_select only", selects[-1:] == ["k28"] and activates == [],
          (selects[-1:], activates))
    visible("k28", "row 28", "Up")
    press(surface, "home")
    check("Home selects the first row: on_select only", selects[-1:] == ["k0"] and activates == [],
          (selects[-1:], activates))
    visible("k0", "row 00", "Home")

    image, texts, _icons = snapshot(surface)
    title = calls_for(texts, "NAME")
    first = calls_for(texts, "row 00")
    outside = [(px, py) for py in range(0, int(surface.size[1])) for px in range(0, int(surface.size[0]))
               if not (10 <= px < 410 and 10 <= py < 10 + height)
               and rgb(image, px, py) != T.background]
    check("nothing is drawn outside the table's rect, rows past the viewport included", outside == [],
          outside[:5])
    testing.wheel(surface, SAMPLE_X, view_top + 50, -1)
    image, texts, _icons = snapshot(surface)
    title_after = calls_for(texts, "NAME")
    first_after = calls_for(texts, "row 00")
    check("a wheel notch over the rows scrolls them",
          len(first) == 1 and (not first_after or first_after[0]["y"] < first[0]["y"]),
          ([c["y"] for c in first], [c["y"] for c in first_after]))
    check("... under a header that stays put",
          len(title) == 1 and len(title_after) == 1 and title[0]["y"] == title_after[0]["y"],
          ([c["y"] for c in title], [c["y"] for c in title_after]))
    rows_seen = sorted((c["y"], c["s"]) for c in texts if c["s"].startswith("row ") and c["y"] >= view_top + 12
                       and c["y"] <= view_bottom)
    if rows_seen:
        y, name = rows_seen[0]
        key = "k" + str(int(name[4:]))
        selects.clear()
        activates.clear()
        click(surface, SAMPLE_X, y - 4)
        check("after scrolling, a click selects and activates the row under the pointer",
              selects == [key] and activates == [key], (selects, activates, key))
    else:
        check("after scrolling, some row is still drawn in the viewport", False)


# 6. set_rows: repaint only what changed, lay out only on a new row count -------------------------

def group_cols():
    return [TableColumn("Pilot", flex=2), TableColumn("Ship", flex=1), TableColumn("Hull", width=60, kind="bar"),
            TableColumn("St", width=40, kind="dot")]


def group_rows(n):
    return [(f"p{i}", [f"pilot {i}", f"ship {i}", 0.5, "ok"]) for i in range(n)]


def updates():
    invalidated = []
    table = Table(group_cols(), group_rows(10))
    below = Label("below")
    surface = surface_for(Column(table, below), (400, 400), invalidated)
    header = header_height(group_cols(), 400)
    relayouts = count_relayouts(surface)

    invalidated.clear()
    table.set_rows(group_rows(10))
    check("set_rows with nothing changed repaints nothing and lays nothing out",
          invalidated == [] and relayouts == [], (invalidated[:3], len(relayouts)))

    rows = group_rows(10)
    rows[4][1][1] = "ship four"
    invalidated.clear()
    table.set_rows(rows)
    band = row_band(table, header, 4)
    check("set_rows with one changed text cell repaints only that row's rect (Review Focus 5)",
          bool(invalidated) and all(inside(rect, band) for rect in invalidated), (invalidated[:3], band))
    check("... and never calls Surface.relayout", relayouts == [], len(relayouts))

    rows = [(key, list(cells)) for key, cells in rows]
    rows[6][1][2] = 0.6
    invalidated.clear()
    table.set_rows(rows)
    band6 = row_band(table, header, 6)
    check("a changed bar value repaints only its row", bool(invalidated) and all(inside(r, band6) for r in invalidated),
          (invalidated[:3], band6))
    rows = [(key, list(cells)) for key, cells in rows]
    rows[7][1][3] = "error"
    invalidated.clear()
    table.set_rows(rows)
    band7 = row_band(table, header, 7)
    check("a changed dot state repaints only its row", bool(invalidated) and all(inside(r, band7) for r in invalidated),
          (invalidated[:3], band7))
    check("... and none of the three lays anything out", relayouts == [], len(relayouts))
    image, texts, _icons = snapshot(surface)
    check("the new values are drawn: the text", len(calls_for(texts, "ship four")) == 1 and not calls_for(texts, "ship 4"))
    fill = bbox(image, band6, T.cyan, 24)
    check("... the bar (0.6 of 40 px)", fill is not None and abs(fill[2] - 24) <= 1, fill)
    check("... the dot", count_px(image, band7, T.red, 40) >= 20, count_px(image, band7, T.red, 40))

    y_before = below.rect[1]
    table.set_rows(group_rows(11))
    check("set_rows with one more row lays the tree out again", len(relayouts) >= 1, len(relayouts))
    check("... and the widget below moves down a row", below.rect[1] == y_before + ROW, (y_before, below.rect[1]))
    relayouts.clear()
    table.set_rows(group_rows(9))
    check("set_rows with two rows fewer lays it out again", len(relayouts) >= 1, len(relayouts))
    check("... and the widget below moves up two rows", below.rect[1] == y_before - ROW, (y_before, below.rect[1]))

    relayouts.clear()
    for i in range(9):
        move(surface, 100, row_band(table, header, i)[1] + 5)
        move(surface, 300, row_band(table, header, i)[1] + 15)
    move(surface, 100, 390)
    check("hovering every row of the GROUP table lays nothing out", relayouts == [], len(relayouts))


# 7. Selection by key -----------------------------------------------------------------------------------

def selection_by_key():
    selects = []
    table = Table(name_cols(), name_rows(8), on_select=selects.append)
    header = header_height(name_cols(), 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height)), (420, height + 40))
    click(surface, SAMPLE_X, row_band(table, header, 3)[1] + 10)
    move(surface, SAMPLE_X, height + 30)
    check("(precondition) a click selects k3", table.selected == "k3", table.selected)
    selects.clear()
    relayouts = count_relayouts(surface)
    table.set_rows(list(reversed(name_rows(8))))
    check("after a reorder the selection is still the same key", table.selected == "k3", table.selected)
    check("... without a call to on_select", selects == [], selects)
    check("... and the reorder lays nothing out", relayouts == [], len(relayouts))
    image, texts, _icons = snapshot(surface)
    span, contiguous = selected_band(image, table, header, SAMPLE_X)
    found = calls_for(texts, "row 03")
    check("... and the tint follows that row to its new place",
          span is not None and contiguous and len(found) == 1 and span[0] <= found[0]["y"] <= span[1]
          and span[0] >= row_band(table, header, 4)[1] - 1, (span, [c["y"] for c in found]))
    table.set_rows([row for row in name_rows(8) if row[0] != "k3"])
    check("when the selected key goes, the selection is cleared", table.selected is None, table.selected)
    check("... silently", selects == [], selects)
    image, _texts, _icons = snapshot(surface)
    check("... and no row is tinted", selected_band(image, table, header, SAMPLE_X)[0] is None)


# 8. Rename ----------------------------------------------------------------------------------------------

def rename():
    log = {"rename": [], "select": [], "activate": []}
    holder = {}
    columns = [TableColumn("Date", width=90), TableColumn("Name", flex=1), TableColumn("Size", width=60)]

    def rows_for(names):
        return [(key, [f"19/12 2{key[1]}:00", name, f"{key[1]} MB"]) for key, name in names]

    names = [(f"c{i}", f"capture {i}") for i in range(5)]
    table = Table(columns, rows_for(names), on_select=log["select"].append, on_activate=log["activate"].append,
                  actions=[("rename", lambda key: holder["table"].start_rename(key))],
                  on_rename=lambda key, new: log["rename"].append((key, new)), rename_column=1)
    holder["table"] = table
    header = header_height(columns, 400)
    height = table.measure(MP, 400)[1]
    outside = Button("OUTSIDE")
    surface = surface_for(Board((table, 10, 10, 400, height), (outside, 10, height + 20, 100, T.row_h)),
                          (420, height + 50))

    def is_field(widget):
        if TextField is not None:
            return isinstance(widget, TextField)
        return False

    # start from the rename action on the hovered row
    band1 = row_band(table, header, 1)
    move(surface, SAMPLE_X, band1[1] + 10)
    _image, texts, icons = snapshot(surface)
    heads = {s: calls_for(texts, s) for s in ("DATE", "NAME", "SIZE")}
    on_row = [icon for icon in icons if band1[1] <= icon["cy"] < band1[1] + ROW and icon["name"] == "rename"]
    check("(precondition) the hovered row shows its rename action", len(on_row) == 1, len(on_row))
    if not on_row:
        return
    click(surface, on_row[0]["cx"], on_row[0]["cy"])
    field = surface.focused
    check("the rename action starts a rename of that row", table.renaming == "c1", table.renaming)
    check("... in a TextField that holds the focus", is_field(field), type(field).__name__)
    check("... holding the cell's text, all selected",
          getattr(field, "text", None) == "capture 1"
          and tuple(sorted(getattr(field, "selection", None) or ())) == (0, 9),
          (getattr(field, "text", None), getattr(field, "selection", None)))
    if field is not None and all(len(found) == 1 for found in heads.values()):
        fx, fy, fw, fh = field.rect
        date_x, name_x, size_x = (heads[s][0]["x"] for s in ("DATE", "NAME", "SIZE"))
        check("... over the rename column's cell of that row",
              band1[1] - 1 <= fy and fy + fh <= band1[1] + ROW + 1 and fx > date_x
              and fx <= name_x + 1 < fx + fw and fx + fw <= size_x + 1,
              (field.rect, band1, date_x, name_x, size_x))
    check("... and the icon click neither selected nor activated",
          log["select"] == [] and log["activate"] == [], (log["select"], log["activate"]))
    type_text(surface, "  Renamed  ")
    check("typing replaces the selected text", getattr(field, "text", None) == "  Renamed  ",
          getattr(field, "text", None))
    _image, texts, _icons = snapshot(surface)
    check("the cell's own text is not drawn under the field", calls_for(texts, "capture 1") == [],
          len(calls_for(texts, "capture 1")))
    press(surface, "enter")
    check("Enter renames once, with the stripped text", log["rename"] == [("c1", "Renamed")], log["rename"])
    check("... ends the rename", table.renaming is None and surface.focused is not field,
          (table.renaming, type(surface.focused).__name__))
    check("... and activates nothing", log["activate"] == [], log["activate"])
    click(surface, 40, height + 30)
    check("the blur after Enter does not rename again", log["rename"] == [("c1", "Renamed")], log["rename"])
    _image, texts, _icons = snapshot(surface)
    # the plan leaves open whether the table shows the new name before the
    # app's next set_rows: either the old or the new name, once, and never
    # the field's own unstripped text
    shown = len(calls_for(texts, "capture 1")) + len(calls_for(texts, "Renamed"))
    check("after the rename the row draws its cell again, not the field",
          shown == 1 and not calls_for(texts, "  Renamed  "),
          (len(calls_for(texts, "capture 1")), len(calls_for(texts, "Renamed")), len(calls_for(texts, "  Renamed  "))))

    def start(key):
        table.start_rename(key)
        return surface.focused

    log["rename"].clear()
    field = start("c2")
    check("start_rename(key) focuses a TextField holding the cell's text",
          table.renaming == "c2" and is_field(field) and getattr(field, "text", None) == "capture 2",
          (table.renaming, type(field).__name__, getattr(field, "text", None)))
    type_text(surface, "xyz")
    press(surface, "escape")
    check("Escape cancels: nothing renamed", log["rename"] == [], log["rename"])
    check("... and the rename ends", table.renaming is None and surface.focused is not field, table.renaming)
    click(surface, 40, height + 30)
    check("... for good: the blur after it renames nothing", log["rename"] == [], log["rename"])

    field = start("c2")
    type_text(surface, "   ")
    press(surface, "enter")
    check("blank text renames nothing", log["rename"] == [], log["rename"])
    check("... and Enter still ends the rename", table.renaming is None and surface.focused is not field,
          table.renaming)
    field = start("c2")
    press(surface, "enter")
    check("unchanged text renames nothing", log["rename"] == [], log["rename"])
    check("... and Enter still ends the rename", table.renaming is None, table.renaming)
    field = start("c2")
    type_text(surface, " capture 2 ")
    press(surface, "enter")
    check("text that is unchanged once stripped renames nothing", log["rename"] == [], log["rename"])

    field = start("c3")
    type_text(surface, "Other")
    click(surface, 40, height + 30)
    check("focus loss (a click elsewhere) renames once", log["rename"] == [("c3", "Other")], log["rename"])
    check("... and ends the rename", table.renaming is None and surface.focused is outside,
          (table.renaming, type(surface.focused).__name__))
    press(surface, "enter")
    check("... once only", log["rename"] == [("c3", "Other")], log["rename"])

    log["rename"].clear()
    field = start("c4")
    type_text(surface, "Hidden")
    surface.focus(None)
    check("the focus cleared (the window hidden to the tray) renames once", log["rename"] == [("c4", "Hidden")],
          log["rename"])
    check("... and ends the rename", table.renaming is None, table.renaming)

    log["rename"].clear()
    log["select"].clear()
    log["activate"].clear()
    field = start("c3")
    type_text(surface, "Clicked away")
    click(surface, SAMPLE_X, row_band(table, header, 0)[1] + 10)
    check("a click on another row renames once (focus loss)", log["rename"] == [("c3", "Clicked away")],
          log["rename"])
    check("... and selects and activates the clicked row",
          log["select"][-1:] == ["c0"] and log["activate"] == ["c0"] and table.renaming is None,
          (log["select"], log["activate"], table.renaming))

    # live rows while renaming (Review Focus 3)
    log["rename"].clear()
    field = start("c2")
    type_text(surface, "Draft")
    relayouts = count_relayouts(surface)
    moved = [("c4", "capture 4"), ("c0", "capture 0"), ("c1", "capture 1"), ("c2", "capture two"),
             ("c3", "capture 3")]
    rows = rows_for(moved)
    rows[1][1][2] = "9 MB"
    table.set_rows(rows)
    check("set_rows mid-rename keeps the rename", table.renaming == "c2", table.renaming)
    check("... the same field, focused, with the typed text",
          surface.focused is field and getattr(field, "text", None) == "Draft",
          (surface.focused is field, getattr(field, "text", None)))
    band3 = row_band(table, header, 3)
    check("... over the key's new row", field is not None and band3[1] - 1 <= field.rect[1]
          and field.rect[1] + field.rect[3] <= band3[1] + ROW + 1, (getattr(field, "rect", None), band3))
    check("... and lays nothing out", relayouts == [], len(relayouts))
    _image, texts, _icons = snapshot(surface)
    check("... with the cell's new text still not drawn under the field", calls_for(texts, "capture two") == [],
          len(calls_for(texts, "capture two")))
    press(surface, "enter")
    check("Enter then renames the key with the typed text", log["rename"] == [("c2", "Draft")], log["rename"])

    log["rename"].clear()
    field = start("c1")
    type_text(surface, "Gone")
    table.set_rows(rows_for([("c4", "capture 4"), ("c0", "capture 0"), ("c3", "capture 3")]))
    check("set_rows without the key ends the rename", table.renaming is None and surface.focused is not field,
          (table.renaming, type(surface.focused).__name__))
    click(surface, 40, height + 30)
    check("... and renames nothing, not even on the blur", log["rename"] == [], log["rename"])
    _image, texts, _icons = snapshot(surface)
    check("... and the field is gone", not calls_for(texts, "Gone"), len(calls_for(texts, "Gone")))

    table.start_rename("nope")
    check("start_rename of an unknown key does nothing", table.renaming is None, table.renaming)


# 9. Empty ----------------------------------------------------------------------------------------------

def empty():
    header = header_height(name_cols(), 400)
    table = Table(name_cols(), (), empty="No captures yet")
    measured = table.measure(MP, 400)[1]
    check("with no rows and an empty text the natural height is the header plus one row",
          abs(measured - (header + ROW)) < 0.5, (measured, header + ROW))
    surface = surface_for(Board((table, 10, 10, 400, header + ROW)), (420, header + ROW + 30))
    _image, texts, _icons = snapshot(surface)
    found = calls_for(texts, "No captures yet")
    check("with no rows the empty text is drawn once", len(found) == 1, len(found))
    if len(found) == 1:
        call = found[0]
        check("... in DIM", same_colour(call["color"], T.dim), call["color"])
        check("... inside the table", 10 < call["y"] <= 10 + header + ROW and 10 <= call["x"] < 410,
              (call["x"], call["y"]))
    table = Table(name_cols(), name_rows(2), empty="No captures yet")
    surface = surface_for(Board((table, 10, 10, 400, header + 2 * ROW)), (420, header + 2 * ROW + 30))
    _image, texts, _icons = snapshot(surface)
    check("with rows the empty text is not drawn", not calls_for(texts, "No captures yet"))
    table.set_rows([])
    _image, texts, _icons = snapshot(surface)
    check("set_rows([]) brings the empty text", len(calls_for(texts, "No captures yet")) == 1)


def goes_on():
    """2026-12-29: a table that goes on from another one, and rows to pick several of."""
    header = header_height(name_cols(), 400)
    table = Table(name_cols(), name_rows(3), header=False)
    check("without its titles it is as high as its rows", abs(table.measure(MP, 400)[1] - 3 * ROW) < 0.5, table.measure(MP, 400))
    surface = surface_for(Board((table, 10, 10, 400, 3 * ROW)), (420, 3 * ROW + 30))
    _image, texts, _icons = snapshot(surface)
    check("... and says none", not calls_for(texts, name_cols()[0].title.upper()), texts[:3])
    click(surface, 30, 10 + ROW * 1.5)
    check("... and its rows are where they are drawn", table.selected == table.keys[1], table.selected)
    table.set_header(True)
    check("set_header brings them back", abs(table.measure(MP, 400)[1] - (header + 3 * ROW)) < 0.5, table.measure(MP, 400))

    heard = []
    table = Table(name_cols(), name_rows(4), on_select=heard.append, multi=True)
    surface = surface_for(Board((table, 10, 10, 400, header + 4 * ROW)), (420, header + 4 * ROW + 30))
    row = lambda n: 10 + header + ROW * (n + 0.5)  # noqa: E731
    for n in (0, 2):
        click(surface, 30, row(n))
    check("multi: each click picks one more", table.picked == {table.keys[0], table.keys[2]} and heard == [table.keys[0], table.keys[2]], (table.picked, heard))
    click(surface, 30, row(0))
    check("... and a second one lets it go", table.picked == {table.keys[2]}, table.picked)
    press(surface, "down")
    press(surface, "space")
    check("the arrows walk, and the space bar picks", len(table.picked) == 2 or table.picked == {table.keys[1], table.keys[2]}, table.picked)
    table.pick([table.keys[3], "nobody"])
    check("pick() picks those and no others, and what is no row is left out", table.picked == {table.keys[3]}, table.picked)
    table.set_rows(name_rows(2))
    check("a row that goes is picked no more", table.picked == set(), table.picked)
    table = Table(name_cols(), name_rows(2))
    surface = surface_for(Board((table, 10, 10, 400, header + 2 * ROW)), (420, header + 2 * ROW + 30))
    click(surface, 30, row(0))
    check("without multi nothing is picked", table.picked == set() and table.selected == table.keys[0], table.picked)


section("interfaces", interfaces)
section("natural height", natural_height)
section("look", look)
section("hover and actions", hover_and_actions)
section("click and keys", click_and_keys)
section("set_rows updates", updates)
section("selection by key", selection_by_key)
section("rename", rename)
section("empty", empty)
section("goes on", goes_on)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
