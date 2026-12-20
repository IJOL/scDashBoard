r"""Acceptance tests for the review of wxhud plan 2 task 2, the text field
(review items 139-143, 146 and 147).

Written by the reviewer before the fixes: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong). Every field gets a fake clipboard; no
window is shown; every width is measured with the measuring painter in the
monospace face (theme.font_mono), never assumed.

Rules these checks pin:
- Every caret change that does not extend the selection clears its fixed
  end: after a click at boundary 3 of "abcdef", Right leaves no selection
  (caret 4) and Z then gives "abcdZef"; Backspace then Z gives "abZdef";
  Left, Left puts the caret at 1. After a click and any key that does not
  extend (Left, Right, Home, End, Backspace, Delete), typing replaces
  nothing. `selection` never reports an index beyond len(text). A click
  followed by Shift+Right still selects one character from the click
  (item 139).
- The horizontal scroll is state: it changes only when the caret would
  leave the visible text area, by the smallest amount, and stays within
  [0, max(0, text width - visible width)]; a press never changes it. On a
  60-character text of periods and spaces (no repeating pattern, so any
  scroll shows in the pixels) at its end: a press near the left edge puts
  the caret's pixel column within one character cell of the press and only
  the caret's columns change; a drag right in one-cell steps keeps the
  selection's start and grows its end by one per step; Left moves the
  caret's column one cell left while the text stays put. From Home, Right
  past the right edge keeps the caret at the right edge; Backspace at the
  end keeps it there too; a text that fits again starts where an unscrolled
  one does (item 140).
- A press on the SHOW / HIDE caption starts no drag: a 1 px move before the
  release neither moves the caret nor selects (item 141).
- The text, the selection and the caret are clipped left of the SHOW /
  HIDE caption: a long masked text at Home, hidden or revealed, and with
  everything selected (End, then Shift+Home), paints the same pixels in the
  caption's box as a two-character masked field (item 142).
- The caret, the selection and a press use the text's measured width, not
  one Consolas cell per character: "日本語" (wider than three cells) at its
  end puts the caret's column within 1.5 px of where the text starts plus
  its measured width; a press a quarter / three quarters into the second
  character lands on boundary 1 / 2, and at its middle on 1 or 2; the
  selection of the whole text spans its measured width (item 143).
- An edit repaints even when on_change raises: the field's rect is in the
  surface's dirty region after the keystroke (item 146).
- The placeholder is drawn in the monospace face (item 147).

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t2.py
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


def attempt(name, fn):
    """Run one group of checks; an error inside it is one failure, never a crash."""
    try:
        fn()
    except Exception as error:  # noqa: BLE001 - reported as a failure
        check(f"{name}: ran without an error", False, f"{type(error).__name__}: {error}")


import wxhud  # noqa: E402
from wxhud import painter as painter_module  # noqa: E402
from wxhud.events import KeyEvent, MouseEvent  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, differs, ensure_app, move, paint, press  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Button  # noqa: E402

ensure_app()
MP = measuring_painter()
MONO = T.font_mono
DOT = "\u2022"
CJK = "\u65e5\u672c\u8a9e"  # three CJK characters, each wider than a Consolas cell

TextField = getattr(wxhud, "TextField", None)


def mono_width(s):
    return MP.text_width(s, T.size_small, face=MONO) if s else 0.0


CW = mono_width(".")  # one Consolas cell at 11 px


def blend(colour, alpha, under=T.background):
    return tuple(round(colour[i] * alpha + under[i] * (1 - alpha)) for i in range(3))


FIELD_BG = blend(T.cyan, 0.05)
SELECTED = blend(T.cyan, 0.30, FIELD_BG)
SELECTED_BARE = blend(T.cyan, 0.30)


def near(a, b, tol):
    return all(abs(a[i] - b[i]) <= tol for i in range(3))


def rgb(image, x, y):
    return (image.GetRed(x, y), image.GetGreen(x, y), image.GetBlue(x, y))


# -- scenes ----------------------------------------------------------------------------------------------

FX, FY, FW, FH = 20, 10, 120, int(T.row_h)
RECT = (FX, FY, FW, FH)
MID_Y = FY + FH / 2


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


class FakeClipboard:
    def __init__(self, text=""):
        self.text = text
        self.sets = []

    def get_text(self):
        return self.text

    def set_text(self, s):
        self.sets.append(s)
        self.text = s


class Scene:
    """One field at RECT, a Button below it, a fake clipboard and the
    callbacks' logs (or the given on_change)."""

    def __init__(self, text="", masked=False, placeholder="", on_change=None):
        if TextField is None:
            raise RuntimeError("wxhud has no TextField")
        self.commits, self.changes = [], []
        self.clip = FakeClipboard()
        self.field = TextField(text, on_commit=self.commits.append,
                               on_change=on_change or self.changes.append,
                               masked=masked, placeholder=placeholder, clipboard=self.clip)
        self.other = Button("OTHER")
        self.board = Board((self.field, FX, FY, FW, FH), (self.other, FX, 46, 60, FH))
        self.surface = Surface(self.board)
        self.surface.resize(220, 80)

    def focus(self):
        self.surface.focus(self.field)

    def key(self, key, *mods):
        press(self.surface, key, *mods)

    def keys(self, key, times, *mods):
        for _ in range(times):
            press(self.surface, key, *mods)

    def type(self, text):
        for char in text:
            self.surface.dispatch_key(KeyEvent("char", char=char))

    def ctrl(self, char):
        self.surface.dispatch_key(KeyEvent("char", frozenset({"ctrl"}), char))

    def render(self):
        return paint(self.surface)

    def caret(self):
        return caret_columns(self.render())

    def down(self, x):
        move(self.surface, x, MID_Y)
        self.surface.dispatch_mouse(MouseEvent("down", float(x), MID_Y))

    def move(self, x):
        self.surface.dispatch_mouse(MouseEvent("move", float(x), MID_Y))

    def up(self, x):
        self.surface.dispatch_mouse(MouseEvent("up", float(x), MID_Y))

    def click(self, x):
        click(self.surface, x, MID_Y)


def sel(field):
    return tuple(sorted(field.selection))


def caret_columns(bmp):
    """Columns inside the field holding at least 5 pixels within 48 of TEXT:
    the 1 px caret, for texts without tall strokes (periods, dots)."""
    image = bmp.ConvertToImage()
    columns = []
    for px in range(FX, FX + FW):
        total = sum(1 for py in range(FY + 1, FY + FH - 1) if near(rgb(image, px, py), T.text, 48))
        if total >= 5:
            columns.append(px)
    return columns


def changed_columns(a, b, least=1):
    """Columns inside the field (its last row, the border, left out) where
    at least `least` pixels differ between the two bitmaps."""
    one, two = a.ConvertToImage(), b.ConvertToImage()
    columns = []
    for px in range(FX, FX + FW):
        total = sum(1 for py in range(FY + 1, FY + FH - 1) if rgb(one, px, py) != rgb(two, px, py))
        if total >= least:
            columns.append(px)
    return columns


def covers(dirty, rect):
    if dirty is None:
        return False
    dx, dy, dw, dh = dirty
    x, y, w, h = rect
    return dx <= x and dy <= y and dx + dw >= x + w and dy + dh >= y + h


@contextlib.contextmanager
def recording_text():
    """Record every Painter.text call as a dict."""
    calls = []
    original = painter_module.Painter.text

    def text(self, x, y, s, size, color, weight=400, align="l", face=None):
        calls.append({"x": x, "y": y, "s": s, "size": size, "color": tuple(color[:3]),
                      "weight": weight, "align": align, "face": face})
        if face is None:
            return original(self, x, y, s, size, color, weight, align)
        return original(self, x, y, s, size, color, weight, align, face=face)

    painter_module.Painter.text = text
    try:
        yield calls
    finally:
        painter_module.Painter.text = original


def drawn(scene):
    with recording_text() as calls:
        scene.render()
    return calls


def text_start(scene):
    """Where the field's text (or its dots) starts: the leftmost recorded
    call in the field's rows that is not the caption, from its anchor and
    alignment."""
    calls = sorted((call for call in drawn(scene)
                    if call["s"] not in ("SHOW", "HIDE") and FY <= call["y"] <= FY + FH),
                   key=lambda call: call["x"])
    if not calls:
        raise RuntimeError("the field's text is not drawn")
    first = calls[0]
    shift = {"l": 0.0, "c": 0.5, "r": 1.0}.get(first["align"], 0.0)
    face = first["face"] or T.font_face
    return first["x"] - shift * MP.text_width(first["s"], first["size"], first["weight"], face=face)


def caption(scene, word):
    """The recorded SHOW or HIDE call, or None."""
    found = [call for call in drawn(scene) if call["s"] == word]
    return found[0] if found else None


def caption_left(call):
    width = MP.text_width(call["s"], call["size"], call["weight"])
    return call["x"] - {"l": 0.0, "c": 0.5, "r": 1.0}.get(call["align"], 0.0) * width


def caption_centre(call):
    return caption_left(call) + MP.text_width(call["s"], call["size"], call["weight"]) / 2


# 139. A click leaves no stale anchor ---------------------------------------------------------------------
ABC = "abcdef"


def boundary_x(start, index, text=ABC):
    return start + mono_width(text[:index])


def stale_anchor():
    start = text_start(Scene(ABC))

    scene = Scene(ABC)
    field = scene.field
    scene.click(boundary_x(start, 3))
    check("a click at boundary 3 of \"abcdef\" puts the caret there with no selection",
          (field.caret, sel(field)) == (3, (3, 3)), (field.caret, field.selection))
    scene.key("right")
    check("click at 3, Right: the caret at 4 and no selection, selection == (4, 4) (item 139)",
          (field.caret, sel(field)) == (4, (4, 4)), (field.caret, field.selection))
    scene.type("Z")
    check("... then Z inserts at 4: \"abcdZef\" (item 139)", field.text == "abcdZef", field.text)

    scene = Scene(ABC)
    field = scene.field
    scene.click(boundary_x(start, 3))
    scene.key("backspace")
    check("click at 3, Backspace: \"abdef\", the caret at 2 and no selection (item 139)",
          (field.text, field.caret, sel(field)) == ("abdef", 2, (2, 2)),
          (field.text, field.caret, field.selection))
    scene.type("Z")
    check("... then Z inserts at 2 and loses nothing: \"abZdef\" (item 139)", field.text == "abZdef", field.text)

    scene = Scene(ABC)
    field = scene.field
    scene.click(boundary_x(start, 3))
    scene.keys("left", 2)
    check("click at 3, Left, Left: the caret at 1 and no selection (item 139)",
          (field.caret, sel(field)) == (1, (1, 1)), (field.caret, field.selection))

    scene = Scene(ABC)
    field = scene.field
    scene.click(boundary_x(start, 6))
    scene.key("backspace")
    check("click at the end, Backspace: selection never reports an index beyond len(text) (item 139)",
          (field.text, sel(field)) == ("abcde", (5, 5)) and max(field.selection) <= len(field.text),
          (field.text, field.selection))

    scene = Scene(ABC)
    field = scene.field
    scene.click(boundary_x(start, 3))
    scene.key("right", "shift")
    check("click at 3, Shift+Right still selects (3, 4) from the click (item 139)",
          (sel(field), field.caret) == ((3, 4), 4), (field.selection, field.caret))

    wrong = []
    for index in range(len(ABC) + 1):
        for key in ("left", "right", "home", "end", "backspace", "delete"):
            scene = Scene(ABC)
            field = scene.field
            scene.click(boundary_x(start, index))
            scene.key(key)
            before = field.text
            lo, hi = sel(field)
            inside = 0 <= lo <= hi <= len(field.text)
            scene.type("Z")
            if not inside or len(field.text) != len(before) + 1:
                wrong.append((index, key, before, field.text))
    check("after a click at any boundary and any key that does not extend (Left, Right, Home, End, "
          "Backspace, Delete), the selection stays inside the text and typing replaces nothing (item 139)",
          wrong == [], wrong[:6])


attempt("item 139: the stale anchor", stale_anchor)


# 140. The horizontal scroll is state ---------------------------------------------------------------------
def _runs(n):
    """Periods in runs of 1, 2, 3, ... separated by one space, cut at n:
    no tall strokes (the caret stays measurable) and no period, so a scroll
    by any whole number of cells changes the text's pixels."""
    out, run = "", 1
    while len(out) < n:
        out += "." * run + " "
        run += 1
    return out[:n]


LONG = _runs(60)


def one(columns):
    return columns[0] if len(columns) == 1 else None


def press_in_scrolled_text():
    scene = Scene(LONG)
    field = scene.field
    scene.focus()
    scene.key("end")
    before = scene.render()
    end = one(caret_columns(before))
    check("at the end of a 60-character text the caret is one column inside the field",
          end is not None and FX <= end < FX + FW, caret_columns(before))
    x = FX + 6
    scene.down(x)
    scene.up(x)
    after = scene.render()
    column = one(caret_columns(after))
    check("scrolled: a press near the left edge puts the caret's column within one cell of the press: "
          "the text does not jump under the pointer (item 140)",
          column is not None and abs(column + 0.5 - x) <= CW, (column, x, round(CW, 2)))
    check("... with no selection (item 140)", field.selection[0] == field.selection[1], field.selection)
    moved = changed_columns(before, after)
    allowed = {end, column}
    check("... and only the caret's columns change: the text's pixels stay where they were (item 140)",
          end is not None and set(moved) <= allowed, [px for px in moved if px not in allowed][:12])

    # the drag starts where the press put the caret (left half of the field), in one-cell steps
    start = column + 0.5 if column is not None and FX <= column < FX + FW / 2 else x
    scene.down(start)
    origin = field.caret
    path = []
    for step in range(1, 8):
        scene.move(start + step * CW)
        path.append(sel(field))
    scene.up(start + 7 * CW)
    expected = [(origin, origin + step) for step in range(1, 8)]
    check("scrolled: a drag right in one-cell steps keeps the selection's start and grows its end by "
          "one per step (item 140)", path == expected, (origin, path))


attempt("item 140: a press and a drag in a scrolled text", press_in_scrolled_text)


def left_from_the_end():
    scene = Scene(LONG)
    scene.focus()
    scene.key("end")
    before = scene.render()
    end = one(caret_columns(before))
    scene.key("left")
    after = scene.render()
    column = one(caret_columns(after))
    check("Left from the end of a scrolled text moves the caret's column one cell left (item 140)",
          end is not None and column is not None and abs(end - column - CW) <= 1.5,
          (end, column, round(CW, 2)))
    moved = changed_columns(before, after)
    allowed = {end, column}
    check("... while the text's pixels stay put: only the caret's columns change (item 140)",
          end is not None and set(moved) <= allowed, [px for px in moved if px not in allowed][:12])
    scene.keys("left", 2)
    third = one(scene.caret())
    check("... and two more Lefts move it two more cells (item 140)",
          column is not None and third is not None and abs(column - third - 2 * CW) <= 1.5,
          (column, third))


attempt("item 140: Left from the end", left_from_the_end)


def smallest_amount_and_clamp():
    scene = Scene(LONG)
    scene.focus()
    scene.key("home")
    columns = []
    for _ in range(30):
        scene.key("right")
        columns.append(one(scene.caret()))
    ok = None not in columns
    if ok:
        edge = max(columns)
        first = columns.index(edge)
        rising = all(columns[i + 1] > columns[i] for i in range(first))
        pinned = all(abs(c - edge) <= 1 for c in columns[first:])
        ok = rising and pinned and edge >= FX + FW - 8 and first < 25
    check("from Home, Right past the right edge scrolls by the smallest amount: the caret climbs to the "
          "right edge and stays there (item 140)", ok, columns)

    scene = Scene(LONG)
    scene.focus()
    scene.key("end")
    end = one(scene.caret())
    columns = []
    for _ in range(10):
        scene.key("backspace")
        columns.append(one(scene.caret()))
    check("Backspace at the end of a scrolled text keeps the caret at the right edge: the scroll stays "
          "within [0, text width - visible width] (item 140)",
          end is not None and None not in columns and all(abs(c - end) <= 1 for c in columns),
          (end, columns))
    scene.ctrl("a")
    scene.type("...")
    start = text_start(scene)
    column = one(scene.caret())
    fresh = text_start(Scene("..."))  # where an unscrolled text starts
    check("... and a text that fits again scrolls back to 0: it starts where an unscrolled one does and "
          "three periods put the caret three cells from there (item 140)",
          column is not None and abs(start - fresh) <= 0.5
          and abs(column + 0.5 - (start + mono_width("..."))) <= 1.5, (column, start, fresh))


attempt("item 140: the smallest scroll and its clamp", smallest_amount_and_clamp)


# 141. A pointer jitter on SHOW / HIDE ----------------------------------------------------------------------
def caption_jitter():
    scene = Scene("secret", masked=True)
    field = scene.field
    start = text_start(scene)
    scene.click(start + mono_width(DOT * 2))
    check("a click at boundary 2 of a masked \"secret\" puts the caret there",
          (field.caret, sel(field)) == (2, (2, 2)), (field.caret, field.selection))
    show = caption(scene, "SHOW")
    if show is None:
        check("the SHOW caption is drawn", False)
        return
    x = caption_centre(show)
    scene.down(x)
    scene.move(x + 1)
    scene.up(x + 1)
    check("SHOW pressed, moved 1 px, released: revealed, the caret still at 2, no selection (item 141)",
          (field.revealed, field.caret, sel(field)) == (True, 2, (2, 2)),
          (field.revealed, field.caret, field.selection))
    hide = caption(scene, "HIDE")
    if hide is None:
        check("the HIDE caption is drawn", False)
        return
    x = caption_centre(hide)
    scene.down(x)
    scene.move(x - 1)
    scene.up(x - 1)
    check("HIDE pressed, moved 1 px, released: hidden, the caret still at 2, no selection (item 141)",
          (field.revealed, field.caret, sel(field)) == (False, 2, (2, 2)),
          (field.revealed, field.caret, field.selection))


attempt("item 141: a jitter on the caption", caption_jitter)


# 142. Nothing runs under the caption ------------------------------------------------------------------------
def caption_box(call):
    left = int(math.ceil(caption_left(call)))
    return (left, FY + 1, FX + FW - left, FH - 2)


def under_the_caption():
    long_scene = Scene("s" * 40, masked=True)
    short_scene = Scene("ss", masked=True)
    for scene in (long_scene, short_scene):
        scene.focus()
        scene.key("home")
    show = caption(long_scene, "SHOW")
    if show is None:
        check("the SHOW caption is drawn", False)
        return
    box = caption_box(show)
    check("a long masked text at Home draws no dots under SHOW: the caption's box matches a two-dot "
          "field's (item 142)", not differs(long_scene.render(), short_scene.render(), box), box)

    for scene in (long_scene, short_scene):
        scene.key("end")
        scene.key("home", "shift")  # everything selected, the caret (and the view) back at the start
    check("... nor the selection with everything selected from the end back to Home (item 142)",
          not differs(long_scene.render(), short_scene.render(), box), box)

    for scene in (long_scene, short_scene):
        call = caption(scene, "SHOW")
        if call is not None:
            scene.click(caption_centre(call))
        scene.focus()
        scene.key("home")
    hide = caption(long_scene, "HIDE")
    check("a click on SHOW reveals both fields", long_scene.field.revealed and short_scene.field.revealed,
          (long_scene.field.revealed, short_scene.field.revealed))
    if hide is None:
        check("the HIDE caption is drawn", False)
        return
    box = caption_box(hide)
    check("revealed at Home, the long text does not run under HIDE: the caption's box matches a "
          "two-character field's (item 142)", not differs(long_scene.render(), short_scene.render(), box),
          box)


attempt("item 142: the caption's box", under_the_caption)


# 143. Measured widths, not one cell per character ---------------------------------------------------------
def measured_widths():
    scene = Scene(CJK)
    field = scene.field
    start = text_start(scene)
    widths = [mono_width(CJK[:i]) for i in range(len(CJK) + 1)]
    check("the three CJK characters measure wider than three Consolas cells (the premise)",
          widths[3] > 3 * CW + 6, (round(widths[3], 2), round(3 * CW, 2)))
    unfocused = scene.render()
    scene.focus()
    scene.key("end")
    columns = changed_columns(unfocused, scene.render(), least=5)
    expected = start + widths[3]
    check("the CJK text at its end: the caret's column is within 1.5 px of the text's start plus its "
          "measured width (item 143)",
          len(columns) == 1 and abs(columns[0] + 0.5 - expected) <= 1.5,
          (columns, round(expected, 2)))

    scene.key("home", "shift")
    image = scene.render().ConvertToImage()
    hits = sorted({px for px in range(FX, FX + FW) for py in range(FY + 1, FY + FH - 1)
                   if near(rgb(image, px, py), SELECTED, 10) or near(rgb(image, px, py), SELECTED_BARE, 10)})
    check("the selection of the whole text spans its measured width (within 2 px) (item 143)",
          bool(hits) and abs(hits[0] - start) <= 2 and abs(hits[-1] + 1 - expected) <= 2,
          (hits[:1], hits[-1:], round(start, 2), round(expected, 2)))

    left, right = start + widths[1], start + widths[2]
    for fraction, allowed, label in ((0.25, {1}, "a quarter"), (0.5, {1, 2}, "the middle"),
                                     (0.75, {2}, "three quarters")):
        x = left + fraction * (right - left)
        scene.down(x)
        got = field.caret
        scene.up(x)
        check(f"a press {label} into the second character lands on boundary "
              f"{' or '.join(str(a) for a in sorted(allowed))} by its measured edges (item 143)",
              got in allowed, (got, round(x, 2)))


attempt("item 143: measured widths", measured_widths)


# 146. A raising on_change keeps the repaint ----------------------------------------------------------------
def raising_on_change():
    def boom(text):
        raise RuntimeError("on_change failed")

    scene = Scene("ab", on_change=boom)
    scene.focus()
    scene.key("end")
    for label, act in (("a keystroke", lambda: scene.type("c")), ("a Backspace", lambda: scene.key("backspace"))):
        scene.surface.dirty = None
        try:
            act()
        except RuntimeError:
            pass
        check(f"with an on_change that raises, {label} still invalidates the field's rect (item 146)",
              covers(scene.surface.dirty, RECT), scene.surface.dirty)


attempt("item 146: a raising on_change", raising_on_change)


# 147. The placeholder face ----------------------------------------------------------------------------------
def placeholder_face():
    scene = Scene(placeholder="Search")
    calls = [call for call in drawn(scene) if call["s"] == "Search"]
    check("the placeholder is drawn once", len(calls) == 1, len(calls))
    check("... in the monospace face, face == theme.font_mono (item 147)",
          len(calls) == 1 and calls[0]["face"] == MONO, [call["face"] for call in calls])


attempt("item 147: the placeholder face", placeholder_face)


print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
