r"""Edge cases of the wxhud exception paths (items 210-216, and the follow-up
232-236 and 242-251) that the reviewer has no test for — protocol "Before
coding a task item", step 3. The reviewer's probes (_archive/work/
review-p2t3exc/, review-exc3/) are the reproductions; these checks pin each
item:

- 210: two raising hooks on one hide — the first error reaches the caller,
  the second is attached as a note.
- 211: a rename ended with Enter whose on_rename raises ends anyway: the
  error propagates, the rename is over, the table holds the focus, the
  field is out of the tree, on_rename ran once.
- 212: two raising callbacks around a focus change — the blur error stays
  first, the new widget's error becomes a note (same for a press).
- 213: Tabs.select whose first page's hide raises still shows every page
  (244: the relayout is neutralised, so only select's own calls count).
- 214: a blur commit that moves the focus elsewhere gives the interrupted
  intended widget no focus hook at all; the D3 rename ends (232 inverts
  214's old outcome).
- 215: a press whose blur commit hides the clicked widget is not delivered.
- 216: the IconButton's glyph box is cached per glyph, size and renderer.
- 233: a dropped focus never loses what it never gained — decided at drop
  time, so an earlier hook moving the focus cannot revive it (245).
- 235: a KeyboardInterrupt in the blur leaves the state consistent and
  moves the focus back to None (247); a kept error travels with a following
  BaseException (235b, 246).
- 236: a blur commit refocusing the intended widget gives one gain.
- 242: a rename started while a commit that moves the focus raises still
  ends; 243: a nested start_rename keeps its rename.
- 248: the scroll-into-view walk skips when the gain moved the focus.
- 249: removing an unfocused widget repaints its old rect.
- 250: the dispatch_mouse BaseException handler keeps the kept error.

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
from wxhud.scroll import ScrollView  # noqa: E402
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
    # 244: the relayout a set_visible triggers re-applies every page's
    # visibility, so the end state alone does not pin the fix — neutralise
    # the relayout: before the 213 fix select stopped at the raising hide
    # and page two never showed
    s.relayout = lambda: None
    error = None
    try:
        tabs.select(1)
    except ValueError as exc:
        error = exc
    finally:
        del s.relayout
    check("213: the raising hide propagates", isinstance(error, ValueError), error)
    check("213/244: select showed the later page itself (before the fix it "
          "stopped at the raising hide)", page2.visible, page2.visible)
    check("... page one ended hidden", not page1.visible, page1.visible)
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

    # D3 (item 232 inverts 214's outcome): starting a rename while the
    # focused field's commit sends the focus elsewhere ends the rename —
    # a field that never got the focus would stay open with no keyboard
    from wxhud import table as table_module
    rows = [("k0", ["zero"]), ("k1", ["one"]), ("k2", ["two"])]
    table = Table([TableColumn("Name")], rows=rows, on_rename=None)
    a2 = TextField("alpha", on_commit=refocus)
    c2 = Button("C2")
    s2 = Surface(Board((table, 10, 10, 200, 80), (a2, 10, 100, 120, 22),
                       (c2, 10, 130, 60, 22)))
    s2.resize(300, 200)
    holder["s"] = s2
    holder["c"] = c2
    s2.focus(a2)
    type_text(s2, "X")
    hook_log = []
    real_rename_on_focus = table_module._RenameField.on_focus

    def recording_on_focus(self, gained):
        hook_log.append(gained)
        return real_rename_on_focus(self, gained)

    table_module._RenameField.on_focus = recording_on_focus
    try:
        table.start_rename("k1")
    finally:
        table_module._RenameField.on_focus = real_rename_on_focus
    check("232 (D3): the rename ends — the field never got the focus",
          table.renaming is None, table.renaming)
    check("... the field got no focus hook", hook_log == [], hook_log)
    check("... no field is left in the tree",
          not any(isinstance(c, table_module._RenameField) for c in table.children),
          [type(c).__name__ for c in table.children])
    check("... and the refocused widget holds the focus", s2.focused is c2, s2.focused)
    # the keyboard works again: a click on a row gives the table the focus,
    # and Up moves the selection (the invisible rename field used to
    # swallow it)
    s2.dispatch_mouse(MouseEvent("move", 50.0, 84.0))  # over row k2
    s2.dispatch_mouse(MouseEvent("down", 50.0, 84.0))
    s2.dispatch_mouse(MouseEvent("up", 50.0, 84.0))
    check("... a click on a row still selects it", table._selected == "k2", table._selected)
    s2.dispatch_key(KeyEvent("up"))
    check("... and Up then moves the selection", table._selected == "k1", table._selected)


# 233. A dropped focus never loses what it never gained ----------------------------------
def dropped_focus_no_lose():
    for action in ("disable", "hide", "remove"):
        holder = {}

        def act(text, action=action):
            if action == "disable":
                holder["b"].set_enabled(False)
            elif action == "hide":
                holder["b"].set_visible(False)
            else:
                holder["root"].remove(holder["b"])

        a = TextField("alpha", on_commit=act)
        b = Recorder("bravo")
        board = Board((a, 10, 10, 120, 22), (b, 10, 50, 120, 22))
        holder["b"] = b
        holder["root"] = board
        s = Surface(board)
        s.resize(300, 120)
        s.focus(a)
        type_text(s, "X")
        s.focus(b)  # the blur commits and drops b: b never gains, never loses
        check(f"233 ({action}): the dropped intended widget gets no focus hooks",
              b.focus_calls == [], b.focus_calls)


# 235. KeyboardInterrupt side effects -------------------------------------------------------
def keyboard_interrupt_paths():
    # (a) a KI in the blur: the state stays consistent, and the interrupted
    # widget never loses what it never gained
    class BlurKi(TextField):
        def on_focus(self, gained):
            if not gained:
                raise KeyboardInterrupt("blur interrupted")
            super().on_focus(gained)

    a = BlurKi("alpha")
    b = Recorder("bravo")
    c = Button("C")
    s = Surface(Board((a, 10, 10, 120, 22), (b, 10, 50, 120, 22), (c, 10, 90, 60, 22)))
    s.resize(300, 140)
    s.focus(a)
    error = None
    try:
        s.focus(b)  # the blur raises KeyboardInterrupt
    except KeyboardInterrupt as exc:
        error = exc
    check("235a: the KeyboardInterrupt propagates", isinstance(error, KeyboardInterrupt), error)
    check("... the focus goes back to None: the interrupted widget takes no "
          "keys it never earned, and its edit does not stay uncommitted "
          "(item 247)",
          s.focused is None, s.focused)
    check("... the interrupted widget is not flagged focused", not b.focused, b.focused)
    s.focus(c)  # moving on: b never loses what it never gained
    check("... and the interrupted widget never loses what it never gained",
          b.focus_calls == [], b.focus_calls)

    # (b) a kept error travels with a following BaseException
    class GainKi(TextField):
        def on_focus(self, gained):
            if gained:
                raise KeyboardInterrupt("gain interrupted")
            super().on_focus(gained)

    a2 = TextField("alpha", on_commit=boom("A lose"))
    b2 = GainKi("bravo")
    s2 = Surface(Board((a2, 10, 10, 120, 22), (b2, 10, 50, 120, 22)))
    s2.resize(300, 120)
    s2.focus(a2)
    type_text(s2, "X")  # the blur commit raises "A lose" — kept
    error = None
    try:
        s2.focus(b2)  # the gain raises KeyboardInterrupt: the kept error goes with it
    except KeyboardInterrupt as exc:
        error = exc
    check("235b: the KeyboardInterrupt propagates", isinstance(error, KeyboardInterrupt), error)
    notes = tuple(getattr(error, "__notes__", ()) or ())
    check("... the kept blur error travels with it",
          any("A lose" in note for note in notes), notes)


# 236. A blur commit refocusing the intended widget gives one gain ---------------------------
def single_gain_on_refocus():
    holder = {}

    def blur_refocus(text):
        # the commit drops the focus and takes it back to the intended
        # widget: the gain must run exactly once, with no lose between
        holder["s"].focus(None)
        holder["s"].focus(holder["b"])

    a = TextField("alpha", on_commit=blur_refocus)
    b = Recorder("bravo")
    holder["s"] = s = Surface(Board((a, 10, 10, 120, 22), (b, 10, 50, 120, 22)))
    holder["b"] = b
    s.resize(300, 120)
    s.focus(a)
    type_text(s, "X")
    s.focus(b)  # a's blur commit refocuses b mid-way
    check("236: the intended widget gains exactly once, with no lose between",
          b.focus_calls == [True], b.focus_calls)

    # the direct variant: the commit refocuses b without dropping it first
    def blur_direct(text):
        holder["s"].focus(holder["b"])

    a2 = TextField("alpha", on_commit=blur_direct)
    b2 = Recorder("bravo")
    holder["s"] = s2 = Surface(Board((a2, 10, 10, 120, 22), (b2, 10, 50, 120, 22)))
    holder["b"] = b2
    s2.resize(300, 120)
    s2.focus(a2)
    type_text(s2, "X")
    s2.focus(b2)
    check("... and the direct refocus gains exactly once too",
          b2.focus_calls == [True], b2.focus_calls)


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


# 242/243. start_rename while a commit moves the focus and raises -------------------------
def start_rename_commit_raises():
    # 242: A's on_commit calls focus(C) then raises: the rename still ends
    from wxhud import table as table_module
    holder = {}

    def refocus_then_raise(text):
        holder["s"].focus(holder["c"])
        raise ValueError("commit broke")

    table = Table([TableColumn("Name")],
                  rows=[("k1", ["one"]), ("k2", ["two"]), ("k3", ["three"])],
                  on_rename=None)
    a = TextField("alpha", on_commit=refocus_then_raise)
    c = Button("C")
    board = Board((table, 10, 10, 200, 80), (a, 10, 100, 120, 22), (c, 10, 130, 60, 22))
    holder["s"] = s = Surface(board)
    holder["c"] = c
    s.resize(300, 200)
    s.focus(a)
    type_text(s, "X")
    error = None
    try:
        table.start_rename("k1")
    except ValueError as exc:
        error = exc
    check("242: the blur's error propagates", isinstance(error, ValueError), error)
    check("... the rename ended", table.renaming is None, table.renaming)
    check("... no rename field is left in the tree",
          not any(isinstance(child, table_module._RenameField) for child in table.children),
          [type(child).__name__ for child in table.children])
    # the keyboard works again: a click on k3, then Up selects k2
    s.dispatch_mouse(MouseEvent("move", 50.0, 84.0))
    s.dispatch_mouse(MouseEvent("down", 50.0, 84.0))
    s.dispatch_mouse(MouseEvent("up", 50.0, 84.0))
    check("... a click on k3 selects it", table._selected == "k3", table._selected)
    s.dispatch_key(KeyEvent("up"))
    check("... and Up then selects k2", table._selected == "k2", table._selected)


def nested_start_rename():
    # 243: A's blur commit starts a rename of another row during
    # start_rename("k1"): the nested rename keeps its field and focus
    holder = {}
    table = Table([TableColumn("Name")], rows=[("k1", ["one"]), ("k2", ["two"])],
                  on_rename=None)
    holder["table"] = table

    def nested_rename(text):
        holder["table"].start_rename("k2")

    a = TextField("alpha", on_commit=nested_rename)
    board = Board((table, 10, 10, 200, 80), (a, 10, 100, 120, 22))
    s = Surface(board)
    s.resize(300, 200)
    s.focus(a)
    type_text(s, "X")
    table.start_rename("k1")
    check("243: after the nested call, the rename is the nested one",
          table.renaming == "k2", table.renaming)
    check("... and its field holds the focus",
          s.focused is table._rename_field, (s.focused, table._rename_field))


# 245. A capture_lost that moves the focus ------------------------------------------------
def capture_lost_moves_focus():
    holder = {}

    class LostMover(TextField):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.focus_calls = []

        def capture_lost(self):
            holder["s"].focus(holder["c"])

        def on_focus(self, gained):
            self.focus_calls.append(gained)
            super().on_focus(gained)

    b = LostMover("bravo")
    holder["b"] = b

    def disable_b(text):
        b.set_enabled(False)

    a = TextField("alpha", on_commit=disable_b)
    c = Button("C")
    holder["c"] = c
    board = Board((a, 10, 10, 120, 22), (b, 10, 50, 120, 22), (c, 10, 90, 60, 22))
    s = Surface(board)
    s.resize(300, 140)
    holder["s"] = s
    s.focus(a)
    type_text(s, "X")
    # press b: the blur's commit disables b mid-focus; its capture_lost
    # moves the focus, overwriting the pending marker
    s.dispatch_mouse(MouseEvent("move", 60.0, 61.0))
    s.dispatch_mouse(MouseEvent("down", 60.0, 61.0))
    check("245: the dropped widget never gained and never loses",
          b.focus_calls == [], b.focus_calls)
    check("... and the focus ends where capture_lost moved it",
          s.focused is c, s.focused)


# 246. A BaseException keeps the kept errors ------------------------------------------------
def base_exception_keeps_errors():
    # a hide where capture_lost raises ValueError and the lose hook raises
    # KeyboardInterrupt: the KI travels with the kept error
    class BothRaises(TextField):
        def capture_lost(self):
            raise ValueError("A lost")

        def on_focus(self, gained):
            if not gained:
                raise KeyboardInterrupt("A ki")
            super().on_focus(gained)

    a = BothRaises("alpha")
    s = Surface(Board((a, 10, 10, 120, 22)))
    s.resize(300, 120)
    s.focus(a)
    s.dispatch_mouse(MouseEvent("move", 60.0, 21.0))
    s.dispatch_mouse(MouseEvent("down", 60.0, 21.0))  # capture a
    error = None
    try:
        a.set_visible(False)
    except KeyboardInterrupt as exc:
        error = exc
    check("246: the KeyboardInterrupt propagates", isinstance(error, KeyboardInterrupt), error)
    notes = tuple(getattr(error, "__notes__", ()) or ())
    check("... the kept capture_lost error travels with it",
          any("A lost" in note for note in notes), notes)

    # a select whose hide commit raises ValueError and whose on_change
    # raises KeyboardInterrupt: the KI travels with the kept error
    field = TextField("x", on_commit=boom("commit A"))
    page1 = Column(field)
    page2 = Label("two")

    def ki_change(index):
        raise KeyboardInterrupt("change ki")

    tabs = Tabs([("ONE", page1), ("TWO", page2)], on_change=ki_change)
    s2 = Surface(tabs)
    s2.resize(300, 120)
    s2.focus(field)
    type_text(s2, "Y")
    error = None
    try:
        tabs.select(1)
    except KeyboardInterrupt as exc:
        error = exc
    check("246: the select's KeyboardInterrupt propagates",
          isinstance(error, KeyboardInterrupt), error)
    notes = tuple(getattr(error, "__notes__", ()) or ())
    check("... the kept commit error travels with it",
          any("commit A" in note for note in notes), notes)


# 248. The gain that moves the focus skips the scroll walk ---------------------------------
def gain_moves_focus_no_walk():
    holder = {}

    class GainMover(TextField):
        def on_focus(self, gained):
            super().on_focus(gained)
            if gained:
                holder["s"].focus(holder["c"])

    class SpyScroll(ScrollView):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.ensure_calls = []

        def ensure_visible(self, rect):
            self.ensure_calls.append(rect)
            super().ensure_visible(rect)

    a = TextField("alpha")
    b = GainMover("bravo")
    c = Button("C")
    inner = Column(a, b, c, gap=6, padding=4)
    view = SpyScroll(inner)
    holder["s"] = s = Surface(view)
    holder["c"] = c
    s.resize(200, 100)
    s.focus(b)  # the gain moves the focus to c: b's walk must not run
    check("248: the focus ends on the widget the gain moved it to", s.focused is c, s.focused)
    check("... and the interrupted widget's scroll walk never ran",
          len(view.ensure_calls) == 1, len(view.ensure_calls))


# 249. Removing an unfocused widget repaints its rect --------------------------------------
def remove_repaints():
    def overlaps(rect, other):
        return (rect[0] < other[0] + other[2] and other[0] < rect[0] + rect[2]
                and rect[1] < other[1] + other[3] and other[1] < rect[1] + rect[3])

    a = TextField("alpha")
    b = TextField("bravo")
    board = Board((a, 10, 10, 120, 22), (b, 10, 50, 120, 22))
    s = Surface(board)
    s.resize(300, 120)
    s.dirty = (0.0, 0.0, 0.0, 0.0)
    board.remove(b)
    check("249: removing an unfocused widget repaints its old rect",
          overlaps(s.dirty, b.rect), (s.dirty, b.rect))


# 250. The dispatch_mouse BaseException handler ------------------------------------------------
def press_base_exception():
    # the blur raises ValueError (kept), the press raises SystemExit: the
    # SystemExit travels with the kept error
    class PressExit(TextField):
        def on_mouse(self, event):
            if event.kind == "down":
                raise SystemExit("press exited")

    a = TextField("alpha", on_commit=boom("A lose"))
    b = PressExit("bravo")
    s = Surface(Board((a, 10, 10, 120, 22), (b, 10, 50, 120, 22)))
    s.resize(300, 120)
    s.focus(a)
    type_text(s, "X")
    error = None
    try:
        s.dispatch_mouse(MouseEvent("move", 60.0, 61.0))
        s.dispatch_mouse(MouseEvent("down", 60.0, 61.0))
    except SystemExit as exc:
        error = exc
    check("250: the SystemExit propagates", isinstance(error, SystemExit), error)
    notes = tuple(getattr(error, "__notes__", ()) or ())
    check("... the kept blur error travels with it",
          any("A lose" in note for note in notes), notes)


section("210 two raising hooks", two_raising_hooks)
section("211 the rename ended with Enter", rename_enter_raising)
section("212 two raising callbacks", focus_and_press_errors)
section("213 the tabs' raising hide", tabs_first_page_raises)
section("214 the blur that moves the focus", blur_moves_focus)
section("215 the press on a dropped capture", press_on_dropped_capture)
section("216 the glyph box cache", glyph_box_cached)
section("233 the dropped focus", dropped_focus_no_lose)
section("235 the KeyboardInterrupt paths", keyboard_interrupt_paths)
section("236 the single gain", single_gain_on_refocus)
section("242 the rename started into a raising commit", start_rename_commit_raises)
section("243 the nested start_rename", nested_start_rename)
section("245 the capture_lost that moves the focus", capture_lost_moves_focus)
section("246 the BaseException keeps the kept errors", base_exception_keeps_errors)
section("248 the gain that moves the focus", gain_moves_focus_no_walk)
section("249 the removed widget repaints", remove_repaints)
section("250 the press BaseException", press_base_exception)

print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
