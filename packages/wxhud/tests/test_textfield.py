r"""Acceptance tests for wxhud plan 2, task 2: the text field (review item 129).

Written by the reviewer before the code: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong). The plan's task 2 Interfaces block and its
"Rules the tests pin" are binding:
docs/superpowers/plans/2026-12-20-wxhud-input-window.md.

Rules these checks pin:
- TextField(text="", on_commit=None, on_change=None, masked=False,
  placeholder="", clipboard=None), in that order: focusable; `text`,
  `caret`, `selection` (start == end: none; compared here sorted), `revealed`;
  `set_text(text)` replaces the text and the committed value with no
  callback, the caret at the end and no selection; `select_all()`; natural
  size (120, row_h). `clipboard.SystemClipboard` has get_text and set_text
  over wx.TheClipboard (never called here); any object with those two
  methods is a clipboard, and every field here gets a fake one.
- Look (the mockup's `.field`): CYAN at 5 % inside, a 1 px bottom border in
  the last row, CYAN at 45 % and full CYAN while focused; the text in
  Consolas (theme.font_mono) 11 px in TEXT; the selection CYAN at 30 % over
  exactly the selected characters; a 1 px TEXT caret (one pixel column)
  only while focused, steady between paints, at the x the text starts when
  it is at 0 and moving by the text's measured width; the placeholder in
  DIM only while empty and unfocused; no ink outside the rect; a long text
  scrolls so the caret stays inside. The caret's x is a whole pixel: wx
  draws a 1 px line or a 1 px wide rect at a whole x crisp, and at x + 0.5
  spreads it over two half-bright columns, which is not a 1 px caret.
- Keys while focused: a "char" without ctrl or alt inserts (Shift allowed,
  IME text included), replacing the selection; Left / Right / Home / End
  move, Shift extends, Left / Right without Shift collapse a selection to
  its edge; Backspace / Delete remove the selection or one character;
  Ctrl+A / C / X / V; paste drops line breaks at the ends and turns each
  inner one into a space; a char with ctrl (other than a, c, x, v) or alt
  inserts nothing. Tab, Up and Down are not taken; Left, Right, Home, End,
  Backspace, Delete and typed characters are, even when they change nothing
  (they never reach the parent: the Table of task 4 acts on Home / End).
- Beyond the plan's list: the window sends the space bar as the named key
  "space" (window.py, NAMED_KEYS), never as a "char": the field inserts a
  space for it.
- Mouse: the press (the "down", before any release) puts the caret on the
  nearest character boundary, the horizontal scroll included; moves while
  pressed extend the selection; a plain move after the release changes
  nothing; the click that follows the release does not undo the selection.
- Focus: gaining it selects all (Tab); a press that brings it then places
  the caret. Losing it commits.
- Commit: on_commit(text) on Enter or focus loss (Tab, a click on another
  widget, an ancestor hidden) only when the text differs from the last
  committed value, which it then becomes: Enter then the blur commits once.
  on_change(text) after every edit that changes the text, never otherwise.
  Escape restores the last committed text and calls neither callback.
- Masked: one "•" per character in the monospace face, nothing of the
  secret drawn (two secrets of the same length and different shapes paint
  the same pixels); a "SHOW" / "HIDE" caption (10 px bold) at the right end
  toggles `revealed` on a click; copy and cut do nothing (the fake
  clipboard untouched, the text kept) unless revealed; paste works; a long
  secret keeps its caret left of the caption. The field may draw the
  caption itself or hold a child Button(small=True): after the click the
  checks give the focus back to the field before they copy.
- Left free: which end of a select-all holds the caret, where the caret
  sits at construction, whether Enter and Escape bubble, and what a click on
  SHOW does to the focus.
- A disabled field takes no keys.
- Every change of look invalidates the field's rect; typing lays nothing
  out (the natural size never changes).

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_textfield.py
"""

import contextlib
import inspect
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
from wxhud import testing  # noqa: E402
from wxhud.events import KeyEvent, MouseEvent  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, ensure_app, move, paint, press  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Button  # noqa: E402

ensure_app()
MP = measuring_painter()
MONO = getattr(T, "font_mono", "Consolas")
DOT = "\u2022"

TextField = getattr(wxhud, "TextField", None)
try:
    from wxhud import textfield as textfield_module
except ImportError:
    textfield_module = None
try:
    from wxhud import clipboard as clipboard_module
except ImportError:
    clipboard_module = None


def _type_text(surface, text):
    for char in text:
        surface.dispatch_key(KeyEvent("char", char=char))


def _shortcut(surface, char, *mods):
    surface.dispatch_key(KeyEvent("char", mods=frozenset(mods), char=char))


# task 1's helpers when they exist; the same events otherwise
type_text = getattr(testing, "type_text", None) or _type_text
shortcut = getattr(testing, "shortcut", None) or _shortcut


def mono_width(s):
    try:
        return MP.text_width(s, T.size_small, face=MONO)
    except TypeError:  # a painter without face= (main before task 1)
        return MP.text_width(s, T.size_small)


CW = mono_width(".")  # one Consolas character at 11 px


def blend(colour, alpha, under=T.background):
    return tuple(round(colour[i] * alpha + under[i] * (1 - alpha)) for i in range(3))


FIELD_BG = blend(T.cyan, 0.05)
BORDER = blend(T.cyan, 0.45, FIELD_BG)
SELECTED = blend(T.cyan, 0.30, FIELD_BG)
SELECTED_BARE = blend(T.cyan, 0.30)


def near(a, b, tol):
    return all(abs(a[i] - b[i]) <= tol for i in range(3))


def rgb(image, x, y):
    return (image.GetRed(x, y), image.GetGreen(x, y), image.GetBlue(x, y))


# -- scenes ------------------------------------------------------------------------------------------

FX, FY, FW, FH = 20, 10, 120, int(T.row_h)
RECT = (FX, FY, FW, FH)
MID_Y = FY + FH / 2


class Board(Widget):
    """Places each (widget, x, y, w, h) at that rect and logs the keys that
    reach it (it takes them all)."""

    def __init__(self, *spots):
        super().__init__()
        self.spots = spots
        self.keys = []
        for spot in spots:
            self.add(spot[0])

    def layout(self, x, y, w, h):
        self.rect = (x, y, w, h)
        for widget, sx, sy, sw, sh in self.spots:
            widget.layout(sx, sy, sw, sh)

    def on_key(self, event):
        self.keys.append(event.key)
        return True


class FakeClipboard:
    def __init__(self, text=""):
        self.text = text
        self.sets = []
        self.gets = 0

    def get_text(self):
        self.gets += 1
        return self.text

    def set_text(self, s):
        self.sets.append(s)
        self.text = s


class Scene:
    """One field at RECT (and, with `other`, a Button below it to click or
    tab to), a fake clipboard and the callbacks' logs."""

    def __init__(self, text="", masked=False, placeholder="", clip="", other=True):
        if TextField is None:
            raise RuntimeError("wxhud has no TextField")
        self.commits, self.changes = [], []
        self.clip = FakeClipboard(clip)
        self.field = TextField(text, on_commit=self.commits.append, on_change=self.changes.append,
                               masked=masked, placeholder=placeholder, clipboard=self.clip)
        spots = [(self.field, FX, FY, FW, FH)]
        self.other = None
        if other:
            self.other = Button("OTHER")
            spots.append((self.other, FX, 46, 60, FH))
        self.board = Board(*spots)
        self.surface = Surface(self.board)
        self.surface.resize(220, 80)

    def focus(self):
        self.surface.focus(self.field)

    def blur(self):
        self.surface.focus(self.other)

    def key(self, key, *mods):
        press(self.surface, key, *mods)

    def keys(self, key, times, *mods):
        for _ in range(times):
            press(self.surface, key, *mods)

    def type(self, text):
        type_text(self.surface, text)

    def ctrl(self, char):
        shortcut(self.surface, char, "ctrl")

    def render(self):
        return paint(self.surface)

    def caret(self):
        """The caret's pixel columns inside the field (see caret_columns)."""
        return caret_columns(self.render(), RECT)

    def down(self, x):
        move(self.surface, x, MID_Y)
        self.surface.dispatch_mouse(MouseEvent("down", float(x), MID_Y))

    def move(self, x):
        self.surface.dispatch_mouse(MouseEvent("move", float(x), MID_Y))

    def up(self, x):
        self.surface.dispatch_mouse(MouseEvent("up", float(x), MID_Y))


def sel(field):
    return tuple(sorted(field.selection))


def caret_columns(bmp, rect):
    """Columns inside `rect` holding at least 5 pixels within 48 of TEXT: the
    1 px caret. Only texts without tall strokes (periods, spaces, dots) are
    measured this way: their own ink never makes such a column."""
    x, y, w, h = (int(v) for v in rect)
    image = bmp.ConvertToImage()
    columns = []
    for px in range(x, x + w):
        total = sum(1 for py in range(y + 1, y + h - 1) if near(rgb(image, px, py), T.text, 48))
        if total >= 5:
            columns.append(px)
    return columns


def ink_outside(bmp, rect):
    """Pixels outside `rect` that differ from the window background."""
    image = bmp.ConvertToImage()
    x, y, w, h = rect
    total = 0
    for py in range(image.GetHeight()):
        for px in range(image.GetWidth()):
            if x <= px < x + w and y <= py < y + h:
                continue
            if rgb(image, px, py) != T.background:
                total += 1
    return total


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


def text_calls(calls):
    """The calls that draw the field's text (or dots): every call with its
    baseline in the field's rows but the SHOW / HIDE caption, in x order."""
    return sorted((call for call in calls
                   if call["s"] not in ("SHOW", "HIDE") and FY <= call["y"] <= FY + FH),
                  key=lambda call: call["x"])


def caption_centre(call):
    """The centre x of a recorded caption, from its anchor and alignment."""
    width = MP.text_width(call["s"], call["size"], call["weight"])
    if call["align"] == "c":
        return call["x"]
    if call["align"] == "r":
        return call["x"] - width / 2
    return call["x"] + width / 2


def caption_left(call):
    width = MP.text_width(call["s"], call["size"], call["weight"])
    if call["align"] == "c":
        return call["x"] - width / 2
    if call["align"] == "r":
        return call["x"] - width
    return call["x"]


def caret_positions(scene, count):
    """Focus, Home, then the caret column at every index 0..count (one Right
    between reads). None where the caret is not exactly one column."""
    scene.focus()
    scene.key("home")
    positions = []
    for index in range(count + 1):
        if index:
            scene.key("right")
        columns = scene.caret()
        positions.append(columns[0] if len(columns) == 1 else None)
    return positions


# 1. The interfaces -----------------------------------------------------------------------------------
def interfaces():
    check("wxhud exports TextField", TextField is not None)
    check("wxhud.textfield holds the same TextField",
          textfield_module is not None and getattr(textfield_module, "TextField", None) is TextField)
    if TextField is None:
        raise RuntimeError("wxhud has no TextField")
    check("TextField is a Widget", issubclass(TextField, Widget))
    params = inspect.signature(TextField).parameters
    names = list(params)
    check("TextField(text, on_commit, on_change, masked, placeholder, clipboard, on_enter, on_escape)",
          names == ["text", "on_commit", "on_change", "masked", "placeholder", "clipboard", "on_enter", "on_escape"], names)
    defaults = tuple(params[name].default for name in names)
    check("... with the defaults \"\", None, None, False, \"\", None, None, None",
          defaults == ("", None, None, False, "", None, None, None), defaults)
    field = TextField("abc", clipboard=FakeClipboard())
    check("a TextField is focusable", field.focusable is True)
    check("text and an int caret, no selection and not revealed at first",
          (field.text, isinstance(field.caret, int), field.selection[0] == field.selection[1], field.revealed)
          == ("abc", True, True, False),
          (field.text, field.caret, field.selection, field.revealed))
    check("set_text and select_all exist",
          callable(getattr(field, "set_text", None)) and callable(getattr(field, "select_all", None)))
    field.select_all()
    check("select_all selects every character", sel(field) == (0, 3), field.selection)
    check("the natural size is (120, row_h)", tuple(field.measure(MP, 1e9)) == (120, T.row_h),
          field.measure(MP, 1e9))
    masked = TextField("abc", masked=True, clipboard=FakeClipboard())
    check("... masked too", tuple(masked.measure(MP, 1e9)) == (120, T.row_h), masked.measure(MP, 1e9))
    system = getattr(clipboard_module, "SystemClipboard", None)
    check("wxhud.clipboard.SystemClipboard exists", system is not None)
    if system is not None:
        check("... with get_text and set_text methods",
              callable(getattr(system, "get_text", None)) and callable(getattr(system, "set_text", None)))
        source = inspect.getsource(clipboard_module)
        check("... over wx.TheClipboard and a wx.TextDataObject",
              "TheClipboard" in source and "TextDataObject" in source)


attempt("the interfaces", interfaces)


# 2. Typing and editing -----------------------------------------------------------------------------
def typing():
    scene = Scene()
    scene.focus()
    scene.type("abc")
    field = scene.field
    check("typing inserts at the caret", (field.text, field.caret) == ("abc", 3), (field.text, field.caret))
    check("on_change runs after every keystroke with the new text", scene.changes == ["a", "ab", "abc"],
          scene.changes)
    scene.key("home")
    scene.key("right")
    scene.type("X")
    check("typing in the middle inserts there", (field.text, field.caret) == ("aXbc", 2),
          (field.text, field.caret))
    scene.key("end")
    shortcut(scene.surface, "Q", "shift")
    check("a char with Shift inserts", field.text == "aXbcQ", field.text)
    scene.type("\u20ac\u65e5\u672c")
    check("committed IME text (char events) inserts like typing", field.text == "aXbcQ\u20ac\u65e5\u672c",
          field.text)
    scene.key("space")
    check("the space bar (the named key \"space\") inserts a space", field.text.endswith("\u672c "),
          field.text)
    before = (field.text, len(scene.changes))
    shortcut(scene.surface, "b", "ctrl")
    shortcut(scene.surface, "b", "alt")
    shortcut(scene.surface, "q", "ctrl", "shift")
    check("a char with ctrl (not a / c / x / v) or alt inserts nothing",
          (field.text, len(scene.changes)) == before, field.text)


attempt("typing", typing)


def selecting():
    scene = Scene("hello")
    field = scene.field
    scene.focus()
    scene.key("end")
    scene.keys("left", 2, "shift")
    check("Shift+Left extends the selection from the caret", (sel(field), field.caret) == ((3, 5), 3),
          (field.selection, field.caret))
    scene.key("right", "shift")
    check("Shift+Right shrinks it back", (sel(field), field.caret) == ((4, 5), 4),
          (field.selection, field.caret))
    scene.key("left", "shift")
    scene.type("p")
    check("typing replaces the selection", (field.text, field.caret, sel(field)) == ("help", 4, (4, 4)),
          (field.text, field.caret, field.selection))
    scene.key("home", "shift")
    check("Shift+Home selects to the start", (sel(field), field.caret) == ((0, 4), 0),
          (field.selection, field.caret))
    scene.key("right")
    check("Right without Shift collapses the selection to its end",
          (sel(field), field.caret) == ((4, 4), 4), (field.selection, field.caret))
    scene.key("home")
    scene.key("end", "shift")
    check("Shift+End selects to the end", (sel(field), field.caret) == ((0, 4), 4),
          (field.selection, field.caret))
    scene.key("left")
    check("Left without Shift collapses the selection to its start",
          (sel(field), field.caret) == ((0, 0), 0), (field.selection, field.caret))
    scene.key("end")
    check("End moves the caret to the end", (field.caret, sel(field)) == (4, (4, 4)),
          (field.caret, field.selection))
    scene.key("home")
    check("Home moves it to the start", (field.caret, sel(field)) == (0, (0, 0)),
          (field.caret, field.selection))
    changes = len(scene.changes)
    for key in ("left", "right", "home", "end"):
        scene.key(key)
    check("moving the caret calls no on_change", len(scene.changes) == changes, scene.changes[changes:])


attempt("selecting", selecting)


def deleting():
    scene = Scene("abcdef")
    field = scene.field
    scene.focus()
    scene.key("end")
    scene.key("left")
    scene.key("backspace")
    check("Backspace removes the character before the caret", (field.text, field.caret) == ("abcdf", 4),
          (field.text, field.caret))
    scene.key("delete")
    check("Delete removes the character after it", (field.text, field.caret) == ("abcd", 4),
          (field.text, field.caret))
    changes = list(scene.changes)
    scene.key("delete")
    scene.key("home")
    scene.key("backspace")
    check("Delete at the end and Backspace at the start change nothing and call nothing",
          (field.text, scene.changes) == ("abcd", changes), (field.text, scene.changes))
    scene.key("right")
    scene.keys("right", 2, "shift")
    scene.key("backspace")
    check("Backspace removes the selection", (field.text, field.caret) == ("ad", 1), (field.text, field.caret))
    scene.key("home")
    scene.key("end", "shift")
    scene.key("delete")
    check("Delete removes the selection", (field.text, field.caret) == ("", 0), (field.text, field.caret))
    check("each removal called on_change once with the new text",
          scene.changes == ["abcdf", "abcd", "ad", ""], scene.changes)


attempt("deleting", deleting)


def clipboard_keys():
    scene = Scene("hello", clip="ZZ")
    field = scene.field
    scene.focus()
    scene.key("home")
    scene.ctrl("a")
    check("Ctrl+A selects all", sel(field) == (0, 5), field.selection)
    scene.key("home")
    scene.key("right")
    scene.keys("right", 3, "shift")
    scene.ctrl("c")
    check("Ctrl+C copies the selection to the clipboard", scene.clip.sets == ["ell"], scene.clip.sets)
    check("... and changes nothing", (field.text, scene.changes) == ("hello", []), (field.text, scene.changes))
    scene.ctrl("x")
    check("Ctrl+X cuts it", (scene.clip.sets, field.text, field.caret) == (["ell", "ell"], "ho", 1),
          (scene.clip.sets, field.text, field.caret))
    check("... with one on_change", scene.changes == ["ho"], scene.changes)
    scene.clip.text = "ELL"
    scene.ctrl("v")
    check("Ctrl+V pastes at the caret", (field.text, field.caret) == ("hELLo", 4), (field.text, field.caret))
    scene.key("home", "shift")
    scene.clip.text = "J"
    scene.ctrl("v")
    check("Ctrl+V replaces the selection", (field.text, field.caret) == ("Jo", 1), (field.text, field.caret))
    check("each paste called on_change once", scene.changes == ["ho", "hELLo", "Jo"], scene.changes)

    for pasted, expected in (("a\r\nb\n", "a b"), ("\r\nkey\r\n", "key"), ("x\ny", "x y"),
                             ("p\rq", "p q"), (" k \n", " k ")):
        scene = Scene()
        scene.focus()
        scene.clip.text = pasted
        scene.ctrl("v")
        check(f"pasting {pasted!r} gives {expected!r}", scene.field.text == expected, scene.field.text)
    scene = Scene("same")
    scene.focus()
    scene.key("end")
    scene.clip.text = ""
    scene.ctrl("v")
    scene.clip.text = "\r\n"
    scene.ctrl("v")
    check("pasting nothing (or only line breaks) changes nothing and calls nothing",
          (scene.field.text, scene.changes) == ("same", []), (scene.field.text, scene.changes))


attempt("the clipboard keys", clipboard_keys)


def keys_taken():
    scene = Scene("abc")
    field = scene.field
    scene.focus()
    scene.key("end")
    scene.key("left")
    for key in ("up", "down"):
        scene.key(key)
    check("Up and Down are not taken: they reach the parent", scene.board.keys == ["up", "down"],
          scene.board.keys)
    check("... and leave the caret and the text", (field.text, field.caret) == ("abc", 2), (field.text, field.caret))
    check("the field does not take Tab", not field.on_key(KeyEvent("tab")))
    scene.board.keys.clear()
    # caret at 2 of "abc": every key below changes something
    for key in ("left", "right", "home", "end", "left", "backspace", "delete"):
        scene.key(key)
    scene.type("z")
    scene.key("space")
    check("Left, Right, Home, End, Backspace, Delete, chars and Space never reach the parent",
          (scene.board.keys, field.text) == ([], "az "), (scene.board.keys, field.text))
    scene.key("home")
    scene.board.keys.clear()
    for key in ("left", "home", "backspace"):
        scene.key(key)
    scene.key("end")
    for key in ("right", "end", "delete"):
        scene.key(key)
    check("... even when they change nothing (Left, Home, Backspace at the start; Right, End, Delete at "
          "the end): a parent such as the Table must never act on them", scene.board.keys == [],
          scene.board.keys)


attempt("the keys the field takes", keys_taken)


def repaints():
    scene = Scene("abc")
    scene.focus()
    relayouts = []
    original = scene.surface.relayout
    scene.surface.relayout = lambda: (relayouts.append(1), original())
    scene.surface.dirty = None
    scene.type("x")
    check("typing invalidates the field's rect", covers(scene.surface.dirty, RECT), scene.surface.dirty)
    check("... and lays nothing out", relayouts == [], len(relayouts))
    scene.surface.dirty = None
    scene.key("left")
    check("moving the caret invalidates the field's rect", covers(scene.surface.dirty, RECT),
          scene.surface.dirty)
    scene.surface.dirty = None
    scene.key("right", "shift")  # the caret just moved left: this selects a character
    check("extending the selection invalidates it",
          covers(scene.surface.dirty, RECT) and scene.field.selection[0] != scene.field.selection[1],
          (scene.surface.dirty, scene.field.selection))
    scene.surface.dirty = None
    scene.blur()
    check("losing the focus invalidates it", covers(scene.surface.dirty, RECT), scene.surface.dirty)
    scene.surface.dirty = None
    scene.focus()
    check("gaining the focus invalidates it", covers(scene.surface.dirty, RECT), scene.surface.dirty)


attempt("repaints", repaints)


# 3. Commit ---------------------------------------------------------------------------------------------
def commit_enter():
    scene = Scene()
    scene.focus()
    scene.type("abc")
    check("nothing commits while typing", scene.commits == [], scene.commits)
    scene.key("enter")
    check("Enter commits the text once", scene.commits == ["abc"], scene.commits)
    scene.key("enter")
    scene.blur()
    check("... and a second Enter or the blur after it does not commit again", scene.commits == ["abc"],
          scene.commits)
    scene.focus()
    scene.key("end")
    scene.type("d")
    scene.blur()
    check("an edit after the Enter commits again on the blur", scene.commits == ["abc", "abcd"],
          scene.commits)

    scene = Scene("same")
    scene.focus()
    scene.key("end")
    scene.type("!")
    scene.key("backspace")
    scene.key("enter")
    scene.blur()
    check("Enter or a blur with the committed text calls nothing", scene.commits == [], scene.commits)

    scene = Scene("keep")
    scene.focus()
    scene.blur()
    check("focus in and out without an edit commits nothing", scene.commits == [], scene.commits)


attempt("commit on Enter", commit_enter)


def commit_blur():
    scene = Scene()
    scene.focus()
    scene.type("abc")
    scene.key("tab")
    check("Tab moves the focus on", scene.surface.focused is scene.other, scene.surface.focused)
    check("... and commits the edit once", scene.commits == ["abc"], scene.commits)

    scene = Scene()
    scene.focus()
    scene.type("abc")
    click(scene.surface, FX + 10, 46 + FH / 2)
    check("a click on another widget commits the edit once", scene.commits == ["abc"], scene.commits)

    if TextField is None:
        raise RuntimeError("wxhud has no TextField")
    commits = []
    field = TextField(on_commit=commits.append, clipboard=FakeClipboard())
    holder = Widget()
    holder.add(field)
    board = Board((holder, FX, FY, FW, FH))
    surface = Surface(board)
    surface.resize(220, 80)
    surface.focus(field)
    type_text(surface, "abc")
    holder.set_visible(False)
    check("hiding an ancestor (a tab switch, the window to the tray) commits once",
          (commits, surface.focused) == (["abc"], None), (commits, surface.focused))


attempt("commit on focus loss", commit_blur)


def escape_and_set_text():
    scene = Scene("start")
    field = scene.field
    scene.focus()
    scene.type("xyz")
    changes = list(scene.changes)
    scene.key("escape")
    check("Escape restores the last committed text", field.text == "start", field.text)
    check("... silently: no on_commit, no on_change", (scene.commits, scene.changes) == ([], changes),
          (scene.commits, scene.changes))
    scene.blur()
    check("... and the blur after it commits nothing", scene.commits == [], scene.commits)

    scene.focus()
    scene.key("end")
    scene.type("2")
    scene.key("enter")
    scene.type("3")
    scene.key("escape")
    check("Escape restores the text of the last Enter", field.text == "start2", field.text)

    scene = Scene("old")
    field = scene.field
    scene.focus()
    scene.type("typed")
    changes = list(scene.changes)
    field.set_text("live")
    check("set_text replaces the text with the caret at the end and no selection",
          (field.text, field.caret, sel(field)) == ("live", 4, (4, 4)),
          (field.text, field.caret, field.selection))
    check("... with no callback", (scene.commits, scene.changes) == ([], changes),
          (scene.commits, scene.changes))
    scene.blur()
    check("... and it is the committed value: the blur commits nothing", scene.commits == [], scene.commits)
    scene.focus()
    scene.key("end")
    scene.type("!")
    scene.key("escape")
    check("... which Escape restores", field.text == "live", field.text)


attempt("Escape and set_text", escape_and_set_text)


# 4. Focus and the mouse --------------------------------------------------------------------------------
def focus_rules():
    if TextField is None:
        raise RuntimeError("wxhud has no TextField")
    first = TextField("first", clipboard=FakeClipboard())
    second = TextField("hello", clipboard=FakeClipboard())
    board = Board((first, FX, FY, FW, FH), (second, FX, 46, FW, FH))
    surface = Surface(board)
    surface.resize(220, 80)
    surface.focus(first)
    press(surface, "tab")
    check("Tab into a field selects all its text", (surface.focused is second, sel(second)) == (True, (0, 5)),
          (surface.focused, second.selection))
    press(surface, "tab", "shift")
    check("... Shift+Tab too", (surface.focused is first, sel(first)) == (True, (0, 5)),
          (surface.focused, first.selection))

    scene = Scene("........")
    positions = caret_positions(scene, 8)
    check("the caret is one pixel column at every index of a short text", None not in positions, positions)
    if None in positions:
        return
    scene.blur()
    x = positions[3] + 0.5
    scene.down(x)
    check("a press on an unfocused field focuses it and places the caret there (no selection)",
          (scene.surface.focused is scene.field, scene.field.caret, sel(scene.field)) == (True, 3, (3, 3)),
          (scene.surface.focused, scene.field.caret, scene.field.selection))
    scene.up(x)
    check("... and the click after the release keeps it", (scene.field.caret, sel(scene.field)) == (3, (3, 3)),
          (scene.field.caret, scene.field.selection))


attempt("focus", focus_rules)


def nearest_boundary():
    scene = Scene("........")
    positions = caret_positions(scene, 8)
    if None in positions:
        check("the caret is measurable for the press checks", False, positions)
        return
    for index in (2, 5):
        for fraction, expected in ((0.25, index), (0.75, index + 1)):
            x = positions[index] + 0.5 + fraction * CW
            scene.down(x)
            got = scene.field.caret
            scene.up(x)
            check(f"a press {int(fraction * 100)} % into character {index} lands on boundary {expected}",
                  got == expected, got)
    scene.down(FX + 1)
    got = scene.field.caret
    scene.up(FX + 1)
    check("a press left of the text lands on 0", got == 0, got)
    scene.down(FX + FW - 2)
    got = scene.field.caret
    scene.up(FX + FW - 2)
    check("a press right of the text lands on its end", got == 8, got)


attempt("the press lands on the nearest boundary", nearest_boundary)


def dragging():
    scene = Scene("........")
    positions = caret_positions(scene, 8)
    if None in positions:
        check("the caret is measurable for the drag checks", False, positions)
        return
    field = scene.field
    start, end = positions[2] + 0.5, positions[6] + 0.5
    scene.down(start)
    scene.move(end)
    check("a drag extends the selection while the button is held",
          (sel(field), field.caret) == ((2, 6), 6), (field.selection, field.caret))
    scene.up(end)
    check("... and the release and its click keep it", (sel(field), field.caret) == ((2, 6), 6),
          (field.selection, field.caret))
    move(scene.surface, positions[1] + 0.5, MID_Y)
    check("a plain move after the release changes nothing", sel(field) == (2, 6), field.selection)
    scene.down(end)
    scene.move(start)
    scene.up(start)
    check("a drag backwards selects the same span with the caret at its start",
          (sel(field), field.caret) == ((2, 6), 2), (field.selection, field.caret))
    scene.down(start)
    scene.move(FX + FW - 2)
    scene.up(FX + FW - 2)
    check("a drag past the end of the text selects to the end", sel(field) == (2, 8), field.selection)


attempt("dragging", dragging)


def scrolled_presses():
    scene = Scene("." * 60)
    field = scene.field
    scene.focus()
    scene.key("end")
    columns = scene.caret()
    check("at the end of a long text the caret is one pixel column inside the rect",
          len(columns) == 1 and FX <= columns[0] < FX + FW, columns)
    if len(columns) != 1:
        return
    end = columns[0]
    x = end + 0.5 - 0.25 * CW
    scene.down(x)
    got_end = field.caret
    scene.up(x)
    x = end + 0.5 - 0.75 * CW
    scene.down(x)
    got_before = field.caret
    scene.up(x)
    check("scrolled: a press a quarter of a character left of the caret lands on the end", got_end == 60,
          got_end)
    check("scrolled: a press three quarters left of it lands one character before", got_before == 59,
          got_before)
    scene.down(FX + 6)
    got_left = field.caret
    scene.up(FX + 6)
    visible = FW / CW
    check("scrolled: a press at the left edge lands on the first visible character, not near 0",
          60 - visible - 2 <= got_left <= 60 - visible / 2, (got_left, round(visible, 1)))


attempt("presses on a scrolled text", scrolled_presses)


# 5. The look -------------------------------------------------------------------------------------------
def look_frame():
    scene = Scene(other=False)
    bmp = scene.render()
    inside = testing.pixel(bmp, FX + 60, FY + 3)
    bottom = testing.pixel(bmp, FX + 60, FY + FH - 1)
    above = testing.pixel(bmp, FX + 60, FY + FH - 2)
    check("inside the field: CYAN at 5 % over the background", near(inside, FIELD_BG, 4), (inside, FIELD_BG))
    check("the last row is the bottom border, CYAN at 45 %", near(bottom, BORDER, 12), (bottom, BORDER))
    check("... one pixel tall", near(above, FIELD_BG, 4), (above, FIELD_BG))
    scene.focus()
    bmp = scene.render()
    bottom = testing.pixel(bmp, FX + 60, FY + FH - 1)
    check("focused, the bottom border is full CYAN", near(bottom, T.cyan, 12), (bottom, T.cyan))

    scene = Scene("hello", other=False)
    calls = text_calls(drawn(scene))
    check("the text is drawn", "".join(call["s"] for call in calls) == "hello", [call["s"] for call in calls])
    check("... in the monospace face at 11 px in TEXT",
          bool(calls) and all((call["face"], call["size"], call["color"]) == (MONO, T.size_small, T.text)
                              for call in calls),
          [(call["face"], call["size"], call["color"]) for call in calls])


attempt("the field's look", look_frame)


def look_caret():
    scene = Scene("........", other=False)
    check("no caret while unfocused", scene.caret() == [], scene.caret())
    scene.focus()
    scene.key("end")
    first = scene.render()
    columns = caret_columns(first, RECT)
    check("focused: a 1 px TEXT caret (one pixel column)", len(columns) == 1, columns)
    check("... steady: two paints are the same pixels (no blinking)",
          not testing.differs(first, scene.render(), (0, 0, 220, 80)))
    scene.surface.focus(None)
    check("the caret goes with the focus", scene.caret() == [], scene.caret())

    scene = Scene("........", other=False)
    positions = caret_positions(scene, 8)
    check("the caret is measurable at every index", None not in positions, positions)
    if None in positions:
        return
    steps = [round(positions[i] - positions[0] - mono_width("." * i), 2) for i in range(9)]
    check("the caret moves by the measured width of the text before it (within 1.5 px)",
          all(abs(step) <= 1.5 for step in steps), steps)
    scene.surface.focus(None)
    calls = text_calls(drawn(scene))
    if calls:
        first = calls[0]
        shift = {"l": 0.0, "c": 0.5, "r": 1.0}.get(first["align"], 0.0)
        start = first["x"] - shift * mono_width(first["s"])
        check("at index 0 the caret sits where the text starts (within 1.5 px)",
              abs(positions[0] + 0.5 - start) <= 1.5, (positions[0], start))
    else:
        check("the unscrolled text is drawn", False)


attempt("the caret", look_caret)


def look_selection():
    scene = Scene("........", other=False)
    positions = caret_positions(scene, 8)
    if None in positions:
        check("the caret is measurable for the selection checks", False, positions)
        return
    scene.key("home")
    scene.keys("right", 2)
    scene.keys("right", 3, "shift")
    image = scene.render().ConvertToImage()
    row = int(MID_Y)
    hits = [px for px in range(FX, FX + FW)
            if near(rgb(image, px, row), SELECTED, 10) or near(rgb(image, px, row), SELECTED_BARE, 10)]
    check("a selection is drawn in CYAN at 30 %", len(hits) >= 3 * CW - 4, (len(hits), SELECTED))
    if hits:
        check("... over exactly the selected characters (within 2 px)",
              abs(hits[0] - positions[2]) <= 2 and abs(hits[-1] + 1 - positions[5]) <= 2
              and len(hits) >= hits[-1] - hits[0] - 2,
              (hits[0], hits[-1], positions[2], positions[5]))
    scene.key("right")
    image = scene.render().ConvertToImage()
    left = [px for px in range(FX, FX + FW)
            if near(rgb(image, px, row), SELECTED, 10) or near(rgb(image, px, row), SELECTED_BARE, 10)]
    check("no selection colour once the selection collapses", left == [], left[:5])


attempt("the selection", look_selection)


def look_placeholder():
    scene = Scene(placeholder="Search", other=False)
    calls = [call for call in drawn(scene) if call["s"] == "Search"]
    check("the placeholder is drawn while empty and unfocused", len(calls) == 1, len(calls))
    if calls:
        check("... in DIM", calls[0]["color"] == T.dim, calls[0]["color"])
    scene.focus()
    check("... not while focused", not [c for c in drawn(scene) if "Search" in c["s"]])
    scene.surface.focus(None)
    scene.field.set_text("x")
    check("... nor when there is text", not [c for c in drawn(scene) if "Search" in c["s"]])
    for masked in (False, True):
        scene = Scene(placeholder="password (private only), six letters at least", masked=masked, other=False)
        calls = [call for call in drawn(scene) if call["s"].startswith("password")]
        end = scene.field._text_right(T)
        check(f"a placeholder longer than its field ends in an ellipsis, not in half a letter (masked: {masked})",
              len(calls) == 1 and calls[0]["s"].endswith("\u2026") and calls[0]["x"] + measuring_painter().text_width(
                  calls[0]["s"], calls[0]["size"], 400, T.font_mono) <= end, ([call["s"] for call in calls], end))


attempt("the placeholder", look_placeholder)


def look_staying_placeholder():
    """A field that is emptied while one writes in it, as a chat's, may go on saying what it is for."""
    scene = Scene(placeholder="Write to Everyone", other=False)
    scene.field.placeholder_stays = True
    said = lambda: sum("Write to" in call["s"] for call in drawn(scene))  # noqa: E731
    before = said()
    scene.focus()
    focused = said()
    scene.field.set_text("x")
    check("a placeholder that stays is there while focused too, until there is text", (before, focused, said()) == (1, 1, 0), (before, focused, said()))


attempt("the placeholder that stays", look_staying_placeholder)


def look_long():
    for text in ("W" * 80, "." * 60):
        scene = Scene(text, other=False)
        check(f"an unfocused long text ({text[0]!r} x {len(text)}) draws no ink outside the rect",
              ink_outside(scene.render(), RECT) == 0, ink_outside(scene.render(), RECT))
        scene.focus()
        scene.key("end")
        check("... nor focused at its end", ink_outside(scene.render(), RECT) == 0,
              ink_outside(scene.render(), RECT))
        scene.key("home")
        check("... nor at its start", ink_outside(scene.render(), RECT) == 0, ink_outside(scene.render(), RECT))
    scene = Scene("." * 60, other=False)
    scene.focus()
    scene.key("home")
    columns = scene.caret()
    check("Home on a long text: the caret at the left end of the field",
          len(columns) == 1 and FX <= columns[0] <= FX + 8, columns)
    scene.key("end")
    scene.type("." * 30)
    columns = scene.caret()
    check("typing past the right end keeps the caret's pixel inside the rect",
          len(columns) == 1 and FX <= columns[0] < FX + FW, columns)
    check("... and draws no ink outside it", ink_outside(scene.render(), RECT) == 0)


attempt("a long text", look_long)


# 6. Masked ------------------------------------------------------------------------------------------------
SECRET = "k3y-9z"


def masked_dots():
    scene = Scene(SECRET, masked=True, other=False)
    for state in ("unfocused", "focused, all selected"):
        if state != "unfocused":
            scene.focus()
        calls = drawn(scene)
        texts = [call for call in calls if call["s"] not in ("SHOW", "HIDE")]
        dots = sum(call["s"].count(DOT) for call in texts)
        check(f"masked ({state}): only dots are drawn", all(set(call["s"]) <= {DOT} for call in texts),
              [call["s"] for call in texts])
        check(f"... one per character ({state})", dots == len(SECRET), dots)
        check(f"... in the monospace face ({state})", all(call["face"] == MONO for call in texts),
              [call["face"] for call in texts])
        leaked = [call["s"] for call in calls if set(call["s"]) & set(SECRET)]
        check(f"... and no character of the secret anywhere ({state})", leaked == [], leaked)
        check(f"... with a SHOW caption ({state})", [call["s"] for call in calls if call["s"] == "SHOW"] == ["SHOW"],
              [call["s"] for call in calls])

    for state in ("unfocused", "focused at the end", "all selected"):
        thin = Scene("iiiiii", masked=True, other=False)
        wide = Scene("WWWWWW", masked=True, other=False)
        for scene in (thin, wide):
            if state != "unfocused":
                scene.focus()
            if state == "focused at the end":
                scene.key("end")
        check(f"two secrets of one length but different shapes paint the same pixels ({state})",
              not testing.differs(thin.render(), wide.render(), (0, 0, 220, 80)))

    scene = Scene("plain", other=False)
    check("an unmasked field has no SHOW caption", not [c for c in drawn(scene) if c["s"] in ("SHOW", "HIDE")])


attempt("masked dots", masked_dots)


def masked_clipboard():
    scene = Scene(SECRET, masked=True, other=False)
    field = scene.field
    scene.focus()
    scene.ctrl("a")
    scene.ctrl("c")
    scene.ctrl("x")
    check("masked: Ctrl+C and Ctrl+X leave the clipboard untouched", scene.clip.sets == [], scene.clip.sets)
    check("... and Ctrl+X keeps the text", (field.text, scene.changes) == (SECRET, []),
          (field.text, scene.changes))
    scene.key("end")
    scene.clip.text = "pa55"
    scene.ctrl("v")
    check("masked: Ctrl+V pastes", field.text == SECRET + "pa55", field.text)

    show = [call for call in drawn(scene) if call["s"] == "SHOW"]
    check("the SHOW caption is a small button: 10 px bold",
          [(call["size"], call["weight"]) for call in show] == [(T.size_label, 700)],
          [(call["size"], call["weight"]) for call in show])
    if not show:
        return
    x = caption_centre(show[0])
    check("... inside the right end of the field", FX + FW / 2 < x < FX + FW, x)
    scene.surface.dirty = None
    click(scene.surface, x, MID_Y)
    check("a click on SHOW reveals the text", field.revealed is True, field.revealed)
    check("... and invalidates the field", covers(scene.surface.dirty, RECT), scene.surface.dirty)
    calls = drawn(scene)
    check("revealed: the text is drawn and the caption reads HIDE",
          "".join(call["s"] for call in text_calls(calls)) == SECRET + "pa55"
          and any(call["s"] == "HIDE" for call in calls),
          [call["s"] for call in calls])
    scene.surface.focus(field)
    scene.ctrl("a")
    scene.ctrl("c")
    check("revealed: Ctrl+C copies", scene.clip.sets == [SECRET + "pa55"], scene.clip.sets)
    scene.ctrl("x")
    check("revealed: Ctrl+X cuts", (scene.clip.sets[-1:], field.text) == ([SECRET + "pa55"], ""),
          (scene.clip.sets, field.text))
    hide = [call for call in drawn(scene) if call["s"] == "HIDE"]
    if hide:
        click(scene.surface, caption_centre(hide[0]), MID_Y)
    check("a click on HIDE masks it again", field.revealed is False, field.revealed)


attempt("masked clipboard", masked_clipboard)


def masked_long():
    scene = Scene("s" * 40, masked=True, other=False)
    scene.focus()
    scene.key("end")
    columns = scene.caret()
    show = [call for call in drawn(scene) if call["s"] == "SHOW"]
    check("a long masked text keeps its caret left of the SHOW caption",
          len(columns) == 1 and bool(show) and FX <= columns[0] < caption_left(show[0]),
          (columns, [caption_left(call) for call in show]))
    check("... and draws no ink outside the rect", ink_outside(scene.render(), RECT) == 0,
          ink_outside(scene.render(), RECT))


attempt("a long masked text", masked_long)


# 7. Disabled ------------------------------------------------------------------------------------------------
def disabled():
    scene = Scene("abc", clip="ZZ")
    field = scene.field
    scene.focus()
    scene.key("end")
    field.set_enabled(False)
    check("disabling the focused field drops the focus", scene.surface.focused is None, scene.surface.focused)
    scene.type("x")
    scene.key("backspace")
    scene.ctrl("v")
    taken = [field.on_key(event) for event in (KeyEvent("char", char="x"), KeyEvent("backspace"),
                                               KeyEvent("char", frozenset({"ctrl"}), "v"),
                                               KeyEvent("left"))]
    check("a disabled field takes no keys", not any(taken), taken)
    check("... and nothing changes", (field.text, scene.changes, scene.clip.gets) == ("abc", [], 0),
          (field.text, scene.changes, scene.clip.gets))
    click(scene.surface, FX + 30, MID_Y)
    check("a click on a disabled field neither focuses it nor moves its caret",
          (scene.surface.focused, field.caret) == (None, 3), (scene.surface.focused, field.caret))


attempt("disabled", disabled)


print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
