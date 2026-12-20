r"""Acceptance tests for the third review of the wxhud table (f145c3c and
c83cd41, the fixes to items 198-209): items 252-256.

Written by the reviewer before the fixes: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong). No check shows a window, touches the
clipboard, the tray or an OS dialog: every paint is offscreen, on the
headless Surface. No text width is assumed (the header's height comes from
the table's own natural height, a row is 20 px as the plan says), colours
are compared with colours read from a paint, and no check reads a private
attribute or an exact scroll amount of the table.

The screen these checks look at is the one SurfaceWindow shows, modelled
more strictly than in test_review_p2t4b: every rect the surface reports
through its public on_invalidate hook is recorded, rounded outward to whole
pixels (as the window's _refresh_rect does at scale 1); a flush paints the
bounding box of those rects as the paint region, as the window's paint
does, but pastes only the pixels inside the rects themselves over the
screen (the paint DC is clipped to the update region). A missed
invalidation shows as pixels that differ from a fresh full paint of the
same state, even where another rect's bounding box happens to cover them.

Rules these checks pin:
- 252 The fitted-text cache stays bounded and keeps item 208. A 20-row
  table whose Size column changes at every update (3000 set_rows, each
  followed by the region paint it asks for: 10 minutes at 5 Hz) grows the
  memory tracemalloc traces to the wxhud package's own files by less than
  1.5 MiB (an unbounded cache: about 8 MiB; an LRU of 2048 entries: about
  0.5 MiB); a drag-resize of the same table from 300 to 800 px, with a full
  paint at every width, grows it by less than 1.5 MiB too (an unbounded
  cache: about 3.5 MiB). The growth measured is printed under each check.
  A second full paint of an unchanged table calls Painter.fit and
  Painter.text_width zero times: on a fresh table, after the updates and
  after the resize.
- 253 The hover comes back after a disable or a hide. The pointer resting
  on row 2 of a 5-row table: set_enabled(False), set_enabled(True), then a
  move 5 px inside row 2 leaves the screen equal to a full paint, which
  draws the hover on row 2; the same with set_visible(False),
  set_visible(True).
- 254 The hover follows a scroll of an enclosing ScrollView. A full-height
  20-row table in a 150 px ScrollView, the pointer resting on row 3: one
  wheel notch over the table (the table cannot scroll, the view takes it),
  then a move onto row 3, or onto row 5, leaves the screen equal to a full
  paint, which draws the hover under the pointer. The pointer resting on
  row 2, the table focused with k4 selected: Down three times (the view
  scrolls to keep the selection visible), then a move onto row 2, the same.
- 255 Enter and Escape at the end of a rename leave the renamed row where
  it was on screen (its Size cell drawn at the same baseline), the rename
  ended and the keyboard on the table: in a 30-row table of max_rows=5
  wheeled five notches, renaming k12 in the middle of its viewport, and in
  a full-height 30-row table inside a 150 px ScrollView scrolled so k15
  sits mid-view, renaming k15; each with k2 selected (far above), k28
  selected (far below) and nothing selected.
- 256 A click keeps the ScrollView's offset (item 165), also on a row the
  view's edge cuts. A full-height 20-row table in a 150 px ScrollView: a
  click on the visible part of a row cut by the view's bottom edge, or by
  its top edge, the table focused before or not, leaves the view's offset
  unchanged and every row drawn where it was, and selects the row drawn
  under the pointer (on_select once, with its key).

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t4c.py
"""

import contextlib
import gc
import inspect
import math
import random
import sys
import tracemalloc
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []
checks = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    checks.append(name)
    if not cond:
        failures.append(name)


def note(text):
    """An informational line, never a failure: what a check measured."""
    print(("     " + text).encode("ascii", "backslashreplace").decode("ascii"))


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
from wxhud.layout import Column, Spacer  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.table import Table, TableColumn  # noqa: E402
from wxhud.testing import ensure_app, paint, render  # noqa: E402
from wxhud.widget import Widget  # noqa: E402

ensure_app()

MP = measuring_painter()
ROW = 20
WXHUD_DIR = Path(wxhud.__file__).resolve().parent
BOUND = 1536 * 1024  # bytes: the most the wxhud package may keep after either sweep

# Name spans 220 px of a 400 px table at x = 10: x = 170 is blank in every
# row (the names are short) and the tables here have no action icons.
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


# every surface a Screen may watch: id -> (surface, the rects its on_invalidate hook reported)
_INVALIDATED = {}


def surface_for(root, size):
    """A Surface whose public on_invalidate hook records every rect, as
    SurfaceWindow's _refresh_rect receives them."""
    rects = []
    surface = Surface(root, on_invalidate=rects.append)
    _INVALIDATED[id(surface)] = (surface, rects)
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


def rgb(image, x, y):
    x, y = int(x), int(y)
    return (image.GetRed(x, y), image.GetGreen(x, y), image.GetBlue(x, y))


def full(surface):
    """A fresh full paint of the surface, as an image."""
    return paint(surface).ConvertToImage()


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


@contextlib.contextmanager
def counting():
    """Count the Painter.fit and Painter.text_width calls made meanwhile."""
    counts = {"fit": 0, "text_width": 0}
    cls = painter_module.Painter
    original_fit, original_width = cls.fit, cls.text_width

    def fit(self, *args, **kwargs):
        counts["fit"] += 1
        return original_fit(self, *args, **kwargs)

    def text_width(self, *args, **kwargs):
        counts["text_width"] += 1
        return original_width(self, *args, **kwargs)

    cls.fit, cls.text_width = fit, text_width
    try:
        yield counts
    finally:
        cls.fit, cls.text_width = original_fit, original_width


def texts_of(surface):
    """The text calls of a full paint of the surface."""
    with recording() as texts:
        paint(surface)
    return texts


def _round_out(rect, w, h):
    x0 = max(0, math.floor(rect[0]))
    y0 = max(0, math.floor(rect[1]))
    x1 = min(w, math.ceil(rect[0] + rect[2]))
    y1 = min(h, math.ceil(rect[1] + rect[3]))
    if x1 <= x0 or y1 <= y0:
        return None
    return (x0, y0, x1 - x0, y1 - y0)


class Screen:
    """What the window shows: a full paint once; then every flush paints
    the bounding box of the rects invalidated since the last flush as the
    paint region, and pastes only the pixels inside those rects (rounded
    outward to whole pixels) over the old ones."""

    def __init__(self, surface):
        self.surface = surface
        self.rects = _INVALIDATED[id(surface)][1]
        self.rects.clear()
        self.image = full(surface)

    def flush(self):
        w, h = (int(v) for v in self.surface.size)
        boxes = [box for box in (_round_out(rect, w, h) for rect in self.rects) if box is not None]
        self.rects.clear()
        if not boxes:
            return None
        x0 = min(box[0] for box in boxes)
        y0 = min(box[1] for box in boxes)
        x1 = max(box[0] + box[2] for box in boxes)
        y1 = max(box[1] + box[3] for box in boxes)
        bbox = (x0, y0, x1 - x0, y1 - y0)
        image = render(lambda p: self.surface.paint(p, region=bbox), self.surface.size,
                       theme=self.surface.theme).ConvertToImage()
        for box in boxes:
            self.image.Paste(image.GetSubImage(wx.Rect(*box)), box[0], box[1])
        return bbox

    def stale(self):
        """(count, detail) of the screen pixels that differ from a fresh full paint."""
        fresh = full(self.surface)
        a = bytes(self.image.GetData())
        b = bytes(fresh.GetData())
        if a == b:
            return 0, "0 stale px"
        w = int(self.surface.size[0])
        n = 0
        x0 = y0 = 10 ** 9
        x1 = y1 = -1
        for i in range(0, len(a), 3):
            if a[i:i + 3] != b[i:i + 3]:
                n += 1
                x, y = (i // 3) % w, (i // 3) // w
                x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x), max(y1, y)
        return n, f"{n} stale px, bbox {(x0, y0, x1 - x0 + 1, y1 - y0 + 1)}"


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


def baseline_of(texts, s):
    """The baseline of the one text `s` drawn, or None."""
    found = [c["y"] for c in texts if c["s"] == s]
    return found[0] if len(found) == 1 else None


def in_scroll_view(rows):
    """A full-height table of `rows` rows between two 30 px spacers in a
    150 px ScrollView at (10, 10), 400 wide, one wheel notch = one row."""
    log = {"select": [], "rename": []}
    table = Table(name_cols(), name_rows(rows), on_select=log["select"].append,
                  on_rename=lambda key, text: log["rename"].append((key, text)))
    view = ScrollView(Column(Spacer(0, 30), table, Spacer(0, 30)), step=ROW)
    surface = surface_for(Board((view, 10, 10, 400, 150)), (420, 180))
    return table, view, surface, log


def row_top(table, header, index):
    """Where row `index` of a table that cannot scroll itself is drawn."""
    return table.rect[1] + header + index * ROW


# 252. The fitted-text cache stays bounded and keeps item 208 ------------------------------------------

def note_cols():
    return [TableColumn("Name", flex=1), TableColumn("Size", width=70, align="r"), TableColumn("Note", flex=1)]


def note_rows(n):
    return [(f"k{i}", [f"a fairly long name for row {i} that must be cut", f"{i} MB",
                       f"WWWWWWWWWWWWWWWWWWWWWWWW iiiiiiiiiiiiiiiiiiii note {i}"]) for i in range(n)]


def wxhud_growth(before, after):
    """(bytes kept by allocations made in the wxhud package, bytes kept
    overall, the three wxhud files that kept the most)."""
    inside = 0
    overall = 0
    per_file = []
    for stat in after.compare_to(before, "filename"):
        overall += stat.size_diff
        name = stat.traceback[0].filename
        try:
            ours = Path(name).resolve().is_relative_to(WXHUD_DIR)
        except (OSError, ValueError):
            ours = False
        if ours:
            inside += stat.size_diff
            per_file.append((stat.size_diff, Path(name).name))
    per_file.sort(reverse=True)
    top = ", ".join(f"{name} {size / 1024:+.0f} KiB" for size, name in per_file[:3])
    return inside, overall, top


def warm_paint(surface):
    """A full paint, then the counts of a second one."""
    paint(surface)
    with counting() as counts:
        paint(surface)
    return counts


def fit_cache():
    table = Table(note_cols(), note_rows(20))
    height = table.measure(MP, 400)[1]
    # a plain Surface: no recorder of the test's own keeps rects alive
    surface = Surface(Board((table, 0, 0, 400, height)))
    surface.resize(400, height)
    counts = warm_paint(surface)
    check("252 a second full paint of a fresh, unchanged table fits nothing (item 208: Painter.fit and "
          "text_width called zero times)", counts == {"fit": 0, "text_width": 0}, counts)

    rnd = random.Random(5)
    rows = note_rows(20)
    gc.collect()
    tracemalloc.start()
    try:
        before = tracemalloc.take_snapshot()
        for _ in range(3000):
            rows = [(key, [cells[0], f"{rnd.uniform(0, 99999):.1f} m", cells[2]]) for key, cells in rows]
            table.set_rows(rows)
            region = surface.dirty
            if region is not None:
                render(lambda p: surface.paint(p, region=region), surface.size, theme=surface.theme)
        gc.collect()
        after = tracemalloc.take_snapshot()
    finally:
        tracemalloc.stop()
    grown, overall, top = wxhud_growth(before, after)
    del before, after
    check(f"252 3000 set_rows changing one column of a 20-row table, each followed by its region paint, keep less "
          f"than {BOUND // 1024} KiB more traced to the wxhud package", grown < BOUND,
          f"+{grown / 1024:.0f} KiB from wxhud ({top}); +{overall / 1024:.0f} KiB overall")
    note(f"measured: +{grown / 1024:.0f} KiB from wxhud ({top}); +{overall / 1024:.0f} KiB overall")
    counts = warm_paint(surface)
    check("252 ... and after the updates a second full paint of the unchanged table still fits nothing",
          counts == {"fit": 0, "text_width": 0}, counts)

    resized = Table(note_cols(), note_rows(20))
    root = Widget()
    root.add(resized)  # the base layout gives the table the whole surface
    sweep = Surface(root)
    sweep.resize(300, height)
    paint(sweep)
    gc.collect()
    tracemalloc.start()
    try:
        before = tracemalloc.take_snapshot()
        for width in range(300, 801):
            sweep.resize(width, height)
            paint(sweep)
        gc.collect()
        after = tracemalloc.take_snapshot()
    finally:
        tracemalloc.stop()
    grown, overall, top = wxhud_growth(before, after)
    del before, after
    check("(precondition) the drag-resize sweep ends with the table 800 px wide", resized.rect[2] == 800,
          resized.rect)
    check(f"252 a drag-resize of a 20-row table from 300 to 800 px, a full paint at every width, keeps less than "
          f"{BOUND // 1024} KiB more traced to the wxhud package", grown < BOUND,
          f"+{grown / 1024:.0f} KiB from wxhud ({top}); +{overall / 1024:.0f} KiB overall")
    note(f"measured: +{grown / 1024:.0f} KiB from wxhud ({top}); +{overall / 1024:.0f} KiB overall")
    counts = warm_paint(sweep)
    check("252 ... and after the resize a second full paint of the unchanged table still fits nothing",
          counts == {"fit": 0, "text_width": 0}, counts)


# 253. The hover comes back after a disable or a hide --------------------------------------------------

def hover_after_state(kind):
    table = Table(name_cols(), name_rows(5))
    header = header_height(name_cols(), 400)
    height = table.measure(MP, 400)[1]
    surface = surface_for(Board((table, 10, 10, 400, height), (Focusable(), 10, 10 + height + 30, 60, 20)),
                          (420, height + 80))

    def mid(i):
        return 10 + header + i * ROW + ROW / 2

    screen = Screen(surface)
    move(surface, SAMPLE_X, mid(2))
    screen.flush()
    fresh = full(surface)
    tint = rgb(fresh, SAMPLE_X, mid(2))
    plain = rgb(fresh, SAMPLE_X, mid(4))
    n, detail = screen.stale()
    check(f"(precondition, {kind}) the pointer on row 2 draws the hover there, the screen equal to a full paint",
          n == 0 and tint != plain, (detail, tint, plain))
    if kind == "set_enabled":
        table.set_enabled(False)
        screen.flush()
        table.set_enabled(True)
        screen.flush()
    else:
        table.set_visible(False)
        screen.flush()
        table.set_visible(True)
        screen.flush()
    move(surface, SAMPLE_X + 5, mid(2))
    screen.flush()
    n, detail = screen.stale()
    check(f"253 the pointer resting on row 2: {kind}(False), {kind}(True), a move 5 px inside row 2 leaves the "
          "screen equal to a full paint", n == 0, detail)
    fresh = full(surface)
    check(f"253 ... and after {kind}(True) and the move, the hover is drawn on row 2",
          rgb(fresh, SAMPLE_X + 5, mid(2)) == tint, (rgb(fresh, SAMPLE_X + 5, mid(2)), tint))


def hover_after_disable():
    hover_after_state("set_enabled")


def hover_after_hide():
    hover_after_state("set_visible")


# 254. The hover follows a scroll of an enclosing ScrollView -------------------------------------------

def hover_after_wheel(target):
    table, view, surface, _log = in_scroll_view(20)
    header = header_height(name_cols(), 400)
    screen = Screen(surface)
    y = row_top(table, header, 3) + ROW / 2
    move(surface, SAMPLE_X, y)
    screen.flush()
    fresh = full(surface)
    tint = rgb(fresh, SAMPLE_X, y)
    plain = rgb(fresh, SAMPLE_X, row_top(table, header, 5) + ROW / 2)
    n, detail = screen.stale()
    check(f"(precondition, row {target}) the pointer on row 3 of a full-height table in a ScrollView draws the hover "
          "there, the screen equal to a full paint", n == 0 and tint != plain, (detail, tint, plain))
    offset = view.offset
    wheel(surface, SAMPLE_X, y, -1)
    screen.flush()
    ty = row_top(table, header, target) + ROW / 2
    vy, vh = view.rect[1], view.rect[3]
    check(f"(precondition, row {target}) one wheel notch over the table scrolls the view, row {target} inside it",
          view.offset != offset and vy < ty < vy + vh, (offset, view.offset, ty, (vy, vy + vh)))
    move(surface, SAMPLE_X, ty)
    screen.flush()
    n, detail = screen.stale()
    check(f"254 the pointer resting on row 3, one wheel notch scrolls the enclosing ScrollView, then a move onto row "
          f"{target} leaves the screen equal to a full paint", n == 0, detail)
    fresh = full(surface)
    check(f"254 ... and the hover is drawn under the pointer on row {target}", rgb(fresh, SAMPLE_X, ty) == tint,
          (rgb(fresh, SAMPLE_X, ty), tint))


def hover_after_wheel_row3():
    hover_after_wheel(3)


def hover_after_wheel_row5():
    hover_after_wheel(5)


def hover_after_down_walk():
    table, view, surface, _log = in_scroll_view(20)
    header = header_height(name_cols(), 400)
    screen = Screen(surface)
    move(surface, SAMPLE_X, row_top(table, header, 2) + ROW / 2)
    screen.flush()
    surface.focus(table)
    screen.flush()
    table.select("k4")
    screen.flush()
    offset = view.offset
    for _ in range(3):
        press(surface, "down")
        screen.flush()
    ty = row_top(table, header, 2) + ROW / 2
    vy, vh = view.rect[1], view.rect[3]
    check("(precondition) Down three times from k4 selects k7 and scrolls the enclosing ScrollView, row 2 still "
          "inside it", table.selected == "k7" and view.offset != offset and vy < ty < vy + vh,
          (table.selected, offset, view.offset, ty, (vy, vy + vh)))
    move(surface, SAMPLE_X, ty)
    screen.flush()
    n, detail = screen.stale()
    check("254 the pointer resting on row 2, Down three times scrolls the enclosing ScrollView to keep the "
          "selection visible, then a move onto row 2 leaves the screen equal to a full paint", n == 0, detail)


# 255. Enter and Escape at the end of a rename leave the renamed row where it was ---------------------

SELECTIONS = (("k2", "k2 selected far above"), ("k28", "k28 selected far below"), (None, "nothing selected"))


def end_rename(surface, table, key, ender):
    table.start_rename(key)
    type_text(surface, "Q")
    press(surface, ender)


def rename_end_scrollable():
    header = header_height(name_cols(), 400, max_rows=5)
    for selection, what in SELECTIONS:
        for ender in ("enter", "escape"):
            renamed = []
            table = Table(name_cols(), name_rows(30), max_rows=5,
                          on_rename=lambda key, text: renamed.append((key, text)))
            height = table.measure(MP, 400)[1]
            surface = surface_for(Board((table, 10, 10, 400, height),
                                        (Focusable(), 10, 10 + height + 40, 60, 20)), (420, height + 100))
            view_top, view_bottom = 10 + header, 10 + height
            wheel(surface, SAMPLE_X, view_top + 2.5 * ROW, -5)
            if selection is not None:
                table.select(selection)
            before = baseline_of(texts_of(surface), "12 MB")
            end_rename(surface, table, "k12", ender)
            after = baseline_of(texts_of(surface), "12 MB")
            shown = before is not None and view_top < before <= view_bottom
            check(f"255 a 30-row table of max_rows=5 wheeled five notches, {what}: {ender.capitalize()} at the end "
                  "of a rename of k12 (on screen) leaves the renamed row where it was, the rename ended and the "
                  "keyboard on the table",
                  shown and after == before and table.renaming is None and surface.focused is table,
                  f"k12's Size cell baseline {before} -> {after}, rows' viewport ({view_top}, {view_bottom}], "
                  f"renaming {table.renaming}, focused {type(surface.focused).__name__}")


def rename_end_in_scroll_view():
    for selection, what in SELECTIONS:
        for ender in ("enter", "escape"):
            table, view, surface, _log = in_scroll_view(30)
            view.scroll_to(300)
            if selection is not None:
                table.select(selection)
            top, bottom = view.rect[1], view.rect[1] + view.rect[3]
            offset = view.offset
            before = baseline_of(texts_of(surface), "15 MB")
            end_rename(surface, table, "k15", ender)
            after = baseline_of(texts_of(surface), "15 MB")
            shown = before is not None and top + ROW / 2 < before <= bottom - ROW / 2
            check(f"255 a full-height 30-row table in a ScrollView, {what}: {ender.capitalize()} at the end of a "
                  "rename of k15 (mid-view) leaves the renamed row where it was, the rename ended and the keyboard "
                  "on the table",
                  shown and after == before and table.renaming is None and surface.focused is table,
                  f"k15's Size cell baseline {before} -> {after}, view ({top}, {bottom}], offset {offset} -> "
                  f"{view.offset}, renaming {table.renaming}, focused {type(surface.focused).__name__}")


# 256. A click keeps the ScrollView's offset, also on a row the view's edge cuts -----------------------

def click_cut_row(edge, focused):
    table, view, surface, log = in_scroll_view(20)
    header = header_height(name_cols(), 400)
    state = "focused" if focused else "unfocused"
    if focused:
        surface.focus(table)
    if edge == "top":
        # row 3 cut 6 px by the view's top edge
        view.scroll_to(30 + header + 3 * ROW + 6)
    top, bottom = view.rect[1], view.rect[1] + view.rect[3]
    band = None
    for index in range(20):
        y = row_top(table, header, index)
        if (edge == "bottom" and y < bottom < y + ROW) or (edge == "top" and y < top < y + ROW):
            band = y
            break
    texts = texts_of(surface)
    under = row_in_band(texts, band) if band is not None else None
    check(f"(precondition, {edge}, {state}) a row is cut by the view's {edge} edge, the table {state} and "
          "unselected", under is not None and (surface.focused is table) == focused and table.selected is None,
          (band, (top, bottom), under, type(surface.focused).__name__, table.selected))
    if under is None:
        return
    y = (band + bottom) / 2 if edge == "bottom" else (top + band + ROW) / 2
    before = row_texts(texts)
    offset = view.offset
    click(surface, SAMPLE_X, y)
    after = row_texts(texts_of(surface))
    check(f"256 a click on a row cut by the ScrollView's {edge} edge ({state} table) leaves the view's offset "
          "unchanged (item 165)", view.offset == offset, (offset, view.offset))
    check(f"256 ... and moves no row ({edge} edge, {state})", after == before,
          (sorted(before.items())[:2], sorted(after.items())[:2]))
    check(f"256 ... and selects the row drawn under the pointer ({edge} edge, {state})",
          log["select"] == [key_of(under)] and table.selected == key_of(under), (key_of(under), log["select"]))


def clicks_on_cut_rows():
    for edge in ("bottom", "top"):
        for focused in (False, True):
            click_cut_row(edge, focused)


section("252 the fit cache stays bounded", fit_cache)
section("253 hover after a disable", hover_after_disable)
section("253 hover after a hide", hover_after_hide)
section("254 hover after a wheel scrolls the view (row 3)", hover_after_wheel_row3)
section("254 hover after a wheel scrolls the view (row 5)", hover_after_wheel_row5)
section("254 hover after Down walks the view", hover_after_down_walk)
section("255 rename end in a scrollable table", rename_end_scrollable)
section("255 rename end in a ScrollView", rename_end_in_scroll_view)
section("256 clicks on cut rows", clicks_on_cut_rows)

print()
print(f"{len(checks)} checks")
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
