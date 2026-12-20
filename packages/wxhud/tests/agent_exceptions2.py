r"""Edge cases of the wxhud exception paths, second review (items 210-216)
that the reviewer has no test for — protocol "Before coding a task item",
step 3. The reviewer's probes (_archive/work/review-p2t3exc/) are the
reproductions; these checks pin each item:

- 210: two raising hooks on one hide — the first error reaches the caller,
  the second is attached as a note.
- 211: a rename ended with Enter whose on_rename raises ends anyway: the
  error propagates, the rename is over, the table holds the focus, the
  field is out of the tree, on_rename ran once.
- 212: two raising callbacks around a focus change — the blur error stays
  first, the new widget's error becomes a note (same for a press).
- 213: Tabs.select whose first page's hide raises still shows every page.
- 214: a blur commit that moves the focus elsewhere gives the interrupted
  intended widget no focus hook at all; a rename started that way stays.
- 215: a press whose blur commit hides the clicked widget is not delivered.
- 216: the IconButton's glyph box is cached per glyph, size and renderer.

Nothing here shows a window. Run from the repository root:

    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_exceptions2.py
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

import wxhud  # noqa: E402
from wxhud import (Button, IconButton, Label, Slider, TextField)  # noqa: E402
from wxhud import painter as painter_module  # noqa: E402
from wxhud.containers import Tabs  # noqa: E402
from wxhud.events import KeyEvent, MouseEvent  # noqa: E402
from wxhud.layout import Column  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.table import Table, TableColumn  # noqa: E402
from wxhud.testing import ensure_app, paint, press  # noqa: E402
from wxhud.widget import Widget  # noqa: E402

ensure_app()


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


def boom(name):
    def raiser(*args):
        raise ValueError(name)
    return raiser


def type_text(s, text):
    for char in text:
        s.dispatch_key(KeyEvent("char", char=char))


def notes_of(error):
    return tuple(getattr(error, "__notes__", ()) or ())


class Recorder(TextField):
    """A TextField that records its focus hooks and mouse kinds."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.focus_calls = []
        self.kinds = []

    def on_focus(self, gained):
        self.focus_calls.append(gained)
        super().on_focus(gained)

    def on_mouse(self, event):
        self.kinds.append(event.kind)
        return super().on_mouse(event)


# 210. Two raising hooks on one hide ----------------------------------------------------
def two_raising_hooks():
    slider_commits = []

    def slider_boom(value):
        slider_commits.append(value)
        raise ValueError("slider commit")

    field_commits = []

    def field_boom(text):
        field_commits.append(text)
        raise ValueError("field commit")

    sl = Slider(0.5, on_commit=slider_boom)
    tf = TextField("text", on_commit=field_boom)
    inner = Board((sl, 10, 10, 200, 22), (tf, 10, 50, 120, 22))
    s = Surface(inner)
    s.resize(300, 120)
    # the slider held (its press), the field focused and typed into
    s.dispatch_mouse(MouseEvent("move", 100.0, 20.0))
    s.dispatch_mouse(MouseEvent("down", 100.0, 20.0))
    s.focus(tf)
    type_text(s, "Y")
    error = None
    try:
        inner.set_visible(False)
    except ValueError as exc:
        error = exc
    check("210: the first raising hook's error reaches the caller",
          isinstance(error, ValueError) and "slider commit" in str(error), error)
    check("... and the second raising hook's error is attached as a note",
          any("field commit" in note for note in notes_of(error)), notes_of(error))


# 211. A rename ended with Enter whose on_rename raises ---------------------------------
def rename_enter_raising():
    log = {"rename": []}

    def refused(key, new):
        log["rename"].append((key, new))
        raise ValueError("rename refused")

    table = Table([TableColumn("Name")], rows=[("k1", ["one"]), ("k2", ["two"])],
                  on_rename=refused)
    s = Surface(Board((table, 10, 10, 200, 80)))
    s.resize(300, 140)
    table.start_rename("k1")
    field = table._rename_field
    type_text(s, "Q")
    error = None
    try:
        press(s, "enter")
    except ValueError as exc:
        error = exc
    check("211: a raising on_rename on Enter reaches the caller",
          isinstance(error, ValueError), error)
    check("... the rename ended anyway", table.renaming is None, table.renaming)
    check("... the table holds the focus", s.focused is table, s.focused)
    check("... the field is out of the tree",
          not any(child is field for child in table.children), True)
    check("... on_rename ran once", log["rename"] == [("k1", "Q")], log["rename"])
    # Escape after it: no stale field, no second call
    error2 = None
    try:
        press(s, "escape")
    except ValueError as exc:
        error2 = exc
    check("... a later Escape changes nothing", error2 is None and log["rename"] == [("k1", "Q")],
          (error2, log["rename"]))


# 212. Two raising callbacks around a focus change ---------------------------------------
def focus_and_press_errors():
    class GainBoom(TextField):
        def on_focus(self, gained):
            if gained:
                raise ValueError("B gain")
            super().on_focus(gained)

    a = TextField("alpha", on_commit=boom("A lose"))
    b = GainBoom("bravo")
    s = Surface(Board((a, 10, 10, 120, 22), (b, 10, 50, 120, 22)))
    s.resize(300, 120)
    s.focus(a)
    type_text(s, "X")  # a changed: its blur commits and raises
    error = None
    try:
        s.focus(b)
    except ValueError as exc:
        error = exc
    check("212: the blur error stays first when the new widget's hook raises",
          isinstance(error, ValueError) and "A lose" in str(error), error)
    check("... and the new widget's error becomes a note",
          any("B gain" in note for note in notes_of(error)), notes_of(error))

    # the press: the focus raises, the press raises too — the first stays first
    class PressBoom(TextField):
        def on_mouse(self, event):
            if event.kind == "down":
                raise ValueError("B press")

    a2 = TextField("alpha", on_commit=boom("A lose"))
    b2 = PressBoom("bravo")
    s = Surface(Board((a2, 10, 10, 120, 22), (b2, 10, 50, 120, 22)))
    s.resize(300, 120)
    s.focus(a2)
    type_text(s, "X")
    error = None
    try:
        s.dispatch_mouse(MouseEvent("move", 60.0, 61.0))
        s.dispatch_mouse(MouseEvent("down", 60.0, 61.0))
    except ValueError as exc:
        error = exc
    check("... a raising press keeps the blur error first",
          isinstance(error, ValueError) and "A lose" in str(error), error)
    check("... and the press error becomes a note",
          any("B press" in note for note in notes_of(error)), notes_of(error))


# 213. Tabs.select stops at the first raising hide ---------------------------------------
def tabs_first_page_raises():
    field = TextField("x", on_commit=boom("field commit"))
    page1 = Column(field)
    page2 = Label("two")
    changes = []
    tabs = Tabs([("ONE", page1), ("TWO", page2)], on_change=changes.append)
    s = Surface(tabs)
    s.resize(300, 120)
    s.focus(field)
    type_text(s, "Y")  # a change, so the hide commits and raises
    error = None
    try:
        tabs.select(1)
    except ValueError as exc:
        error = exc
    check("213: the raising hide propagates", isinstance(error, ValueError), error)
    check("... every page still got its set_visible: page two shown, page one hidden",
          page2.visible and not page1.visible, (page1.visible, page2.visible))
    check("... and on_change fired", changes == [1], changes)


# 214. A blur commit that moves the focus elsewhere ---------------------------------------
def blur_moves_focus():
    holder = {}

    def refocus(text):
        holder["s"].focus(holder["c"])

    a = TextField("alpha", on_commit=refocus)
    c = Button("C")
    b = Recorder("bravo")
    s = Surface(Board((a, 10, 10, 120, 22), (b, 10, 50, 120, 22), (c, 10, 90, 60, 22)))
    s.resize(300, 140)
    holder["s"] = s
    holder["c"] = c
    s.focus(a)
    type_text(s, "X")  # a changed: its blur commits and refocuses c
    s.focus(b)  # a's commit moves the focus to c mid-way
    check("214: the interrupted intended widget gets no focus hooks",
          b.focus_calls == [], b.focus_calls)
    check("... it is not flagged focused", not b.focused, b.focused)
    check("... and the refocused widget holds the focus", s.focused is c, s.focused)

    # D3: starting a rename while the focused field's commit sends the
    # focus elsewhere: the rename field gets no hooks, the rename stays
    table = Table([TableColumn("Name")], rows=[("k1", ["one"])], on_rename=None)
    a2 = TextField("alpha", on_commit=refocus)
    c2 = Button("C2")
    s2 = Surface(Board((table, 10, 10, 200, 80), (a2, 10, 100, 120, 22),
                       (c2, 10, 130, 60, 22)))
    s2.resize(300, 200)
    holder["s"] = s2
    holder["c"] = c2
    s2.focus(a2)
    type_text(s2, "X")
    table.start_rename("k1")
    field = table._rename_field
    check("214 (D3): the rename stays — the rename field gets no hooks",
          table.renaming == "k1", table.renaming)
    check("... the rename field is not flagged focused", not field.focused, field.focused)
    check("... and the refocused widget holds the focus", s2.focused is c2, s2.focused)


# 215. A press whose blur commit hides the clicked widget ---------------------------------
def press_on_dropped_capture():
    holder = {}

    def hide_b(text):
        holder["b"].set_visible(False)

    a = TextField("alpha", on_commit=hide_b)
    b = Recorder("bravo")
    holder["b"] = b
    s = Surface(Board((a, 10, 10, 120, 22), (b, 10, 50, 120, 22)))
    s.resize(300, 120)
    s.focus(a)
    type_text(s, "X")
    s.dispatch_mouse(MouseEvent("move", 60.0, 61.0))  # hover b
    s.dispatch_mouse(MouseEvent("down", 60.0, 61.0))  # a's commit hides b
    check("215: the press did not reach the widget the commit hid",
          "down" not in b.kinds, b.kinds)
    check("... the capture is gone", s.captured is None, s.captured)
    check("... and no widget stays pressed", not b.pressed, b.pressed)


# 216. The IconButton's glyph box is cached ------------------------------------------------
def glyph_box_cached():
    calls = []
    original = painter_module.Painter.glyph_box

    def counting(self, s, size, color, face=None):
        calls.append((s, size, self.renderer))
        return original(self, s, size, color, face=face)

    painter_module.Painter.glyph_box = counting
    try:
        button = IconButton("open-folder", kind="plain")
        s = Surface(Board((button, 10, 5, 22, 22)))
        s.resize(60, 40)
        paint(s)
        paint(s)  # the second paint must not measure the glyph again
        check("216: the glyph box is cached: the second paint measures nothing",
              len(calls) == 1, calls)
        # a different renderer measures its own box
        frame = wx.Frame(None)  # never shown
        try:
            from wxhud.window import SurfaceWindow
            window = SurfaceWindow(frame, Board((button, 10, 5, 22, 22)),
                                   renderer="direct2d")
            window.SetSize((60, 40))
            window.scale = 1.0
            window.render_to_bitmap()
            window.Destroy()
        finally:
            frame.Destroy()
        check("... each renderer caches its own box", len(calls) == 2, calls)
    finally:
        painter_module.Painter.glyph_box = original


section("210 two raising hooks", two_raising_hooks)
section("211 the rename ended with Enter", rename_enter_raising)
section("212 two raising callbacks", focus_and_press_errors)
section("213 the tabs' raising hide", tabs_first_page_raises)
section("214 the blur that moves the focus", blur_moves_focus)
section("215 the press on a dropped capture", press_on_dropped_capture)
section("216 the glyph box cache", glyph_box_cached)

print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
