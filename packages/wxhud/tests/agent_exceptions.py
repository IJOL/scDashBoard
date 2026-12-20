r"""Edge cases of the wxhud exception paths (review of the plan 2 task 3
fixes, items 188-193) that the reviewer has no test for — protocol "Before
coding a task item", step 3. The reviewer's probes (pa_exceptions.py,
pb_window.py, pc_more.py, ph_screen_compare.py in
_archive/work/review-p2t3-fix/) are the reproductions; these checks pin
each item:

- 188: a raising blur commit still repaints the old field, gives the new
  widget its focus hook and scroll-into-view, and delivers the press.
- 189: a blur commit that moves the focus itself is not undone: the widget
  that lost the focus mid-commit gets no select-all, and the refocused
  widget stays inside the viewport.
- 190: a raising capture_lost does not skip the dropped focus's on_focus;
  the first error is re-raised after all hooks have run.
- 191: a raising "up" is not followed by a click; the states still clear.
- 192: Tabs.select fires on_change even when hiding a page raised, and the
  table's rename ends on focus loss even when on_rename raised.
- 193: the IconButton clips only when its rect is smaller than the glyph's
  measured box; at its natural size a Direct2D IconButton matches the
  unclipped render pixel for pixel (through the window's 24-bit canvas).

Nothing here shows a window. Run from the repository root:

    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_exceptions.py
"""

import contextlib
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
from wxhud import painter as painter_module  # noqa: E402
from wxhud.events import MouseEvent  # noqa: E402
from wxhud.layout import Column  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.table import Table, TableColumn  # noqa: E402
from wxhud.testing import ensure_app, paint  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.window import SurfaceWindow  # noqa: E402
from wxhud.widgets import Button, IconButton, Label  # noqa: E402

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


def mouse(s, kind, x, y):
    try:
        s.dispatch_mouse(MouseEvent(kind, float(x), float(y)))
        return None
    except Exception as exc:  # noqa: BLE001 - the checks want the error
        return exc


def type_text(s, text):
    from wxhud.events import KeyEvent
    for char in text:
        s.dispatch_key(KeyEvent("char", char=char))


def covers(dirty, rect):
    if dirty is None:
        return False
    dx, dy, dw, dh = dirty
    x, y, w, h = rect
    return dx <= x and dy <= y and dx + dw >= x + w and dy + dh >= y + h


def centre(widget):
    x, y, w, h = widget.rect
    return x + w / 2, y + h / 2


# 188. A raising blur commit keeps everything else whole -------------------------------------
def raising_blur():
    a = wxhud.TextField("alpha", on_commit=boom("commit A"))
    b = wxhud.TextField("bravo")
    s = Surface(Board((a, 10, 10, 120, 22), (b, 10, 50, 120, 22)))
    s.resize(300, 120)
    s.focus(a)
    type_text(s, "X")
    s.dirty = None
    errors = [mouse(s, "move", 60, 61), mouse(s, "down", 60, 61), mouse(s, "up", 60, 61)]
    error = next((e for e in errors if e is not None), None)
    check("a click on B with A's commit raising still raises it (the app's callback)",
          isinstance(error, ValueError), error)
    check("... A is repainted, not left stale", covers(s.dirty, a.rect), s.dirty)
    check("... B got its focus hook: focused, with the press's caret",
          s.focused is b and b.focused and 0 <= b.caret <= len(b.text),
          (s.focused, b.caret))
    check("... and the press landed: the caret is at the click's boundary",
          b.caret == 5, b.caret)
    type_text(s, "Z")
    check("... typing goes to B", "Z" in b.text, b.text)
    # the focus hook's select-all, observed with a plain focus (no press
    # overwriting the caret)
    s.focus(a)
    type_text(s, "Y")  # A changed again, so its next blur commits and raises
    error = None
    try:
        s.focus(b)
    except ValueError as exc:
        error = exc
    check("a raising blur commit still raises it on a plain focus",
          isinstance(error, ValueError), error)
    check("... B's focus hook selects all when nothing presses over it",
          s.focused is b and b.selection == (0, len(b.text)), b.selection)

    # a press on a Slider still seeks
    commits = []
    a = wxhud.TextField("alpha", on_commit=boom("commit A"))
    sl = wxhud.Slider(0.5, on_commit=commits.append)
    s = Surface(Board((a, 10, 10, 120, 22), (sl, 10, 50, 200, 22)))
    s.resize(300, 120)
    s.focus(a)
    type_text(s, "X")
    x = sl.rect[0] + 2 + 0.2 * (sl.rect[2] - 4)
    errors = [mouse(s, "move", x, 61), mouse(s, "down", x, 61), mouse(s, "up", x, 61)]
    error = next((e for e in errors if e is not None), None)
    check("a click on a Slider with the blur raising still raises it",
          isinstance(error, ValueError), error)
    check("... and the slider seeks: the press landed", abs(sl.value - 0.2) < 0.05, sl.value)

    # a field below a ScrollView's viewport is still scrolled into view
    a = wxhud.TextField("alpha", on_commit=boom("commit A"))
    fields = [wxhud.TextField(f"f{i}") for i in range(8)]
    view = ScrollView(Column(a, *fields, gap=4))
    s = Surface(view)
    s.resize(200, 60)
    s.focus(a)
    type_text(s, "X")
    target = fields[6]
    error = mouse(s, "move", 0, 0)  # no-op; the focus call is the event here
    try:
        s.focus(target)
        error = None
    except ValueError as exc:
        error = exc
    check("focusing a field below the viewport with the blur raising still raises it",
          isinstance(error, ValueError), error)
    check("... the target holds the focus and was scrolled into view",
          s.focused is target and target.focused
          and view.rect[1] <= target.rect[1]
          and target.rect[1] + target.rect[3] <= view.rect[1] + view.rect[3],
          (s.focused, target.rect, view.rect))


# 189. A blur commit that moves the focus itself ----------------------------------------------
def blur_moving_focus():
    holder = {}

    def refocus(text):
        holder["s"].focus(holder["a"])

    a = wxhud.TextField("alpha", on_commit=refocus)
    fields = [wxhud.TextField(f"f{i}") for i in range(8)]
    view = ScrollView(Column(a, *fields, gap=4))
    s = Surface(view)
    holder["s"] = s
    holder["a"] = a
    s.resize(200, 60)
    s.focus(a)
    type_text(s, "X")
    b = fields[6]
    s.focus(b)  # A's commit refocuses A mid-way
    check("a blur commit that refocuses its own field leaves that field focused",
          s.focused is a and a.focused, s.focused)
    check("... the field that lost the focus mid-commit got no select-all",
          not b.focused and b.selection[0] == b.selection[1], b.selection)
    check("... and the refocused field is inside the viewport",
          view.rect[1] <= a.rect[1] and a.rect[1] + a.rect[3] <= view.rect[1] + view.rect[3],
          (a.rect, view.rect))


# 190. A raising capture_lost does not skip the focus hook -----------------------------------
def raising_capture_lost():
    class Raiser(Widget):
        """A focusable widget that raises in capture_lost."""

        focusable = True

        def __init__(self):
            super().__init__()
            self.focus_calls = 0

        def capture_lost(self):
            raise ValueError("capture lost")

        def on_focus(self, gained):
            self.focus_calls += 1

    r = Raiser()
    s = Surface(Board((r, 10, 10, 80, 22)))
    s.resize(300, 120)
    s.focus(r)
    check("(precondition) the widget is focused", r.focus_calls == 1, r.focus_calls)
    mouse(s, "move", 50, 20)
    mouse(s, "down", 50, 20)  # captured
    error = None
    try:
        r.set_visible(False)
    except ValueError as exc:
        error = exc
    check("the raising capture_lost is re-raised after the hooks ran",
          isinstance(error, ValueError), error)
    check("... and the dropped focus's on_focus(False) ran", r.focus_calls >= 2, r.focus_calls)


# 191. A raising "up" is not followed by a click ----------------------------------------------
def raising_up():
    class UpRaiser(Widget):
        """Raises on the captured "up"."""

        def __init__(self):
            super().__init__()
            self.kinds = []

        def on_mouse(self, event):
            self.kinds.append(event.kind)
            if event.kind == "up":
                raise ValueError("up failed")
            return True

    u = UpRaiser()
    s = Surface(Board((u, 10, 10, 80, 22)))
    s.resize(300, 120)
    mouse(s, "move", 50, 20)
    mouse(s, "down", 50, 20)
    error = mouse(s, "up", 50, 20)
    check("the raising up propagates", isinstance(error, ValueError), error)
    check("... no click follows it", "click" not in u.kinds, u.kinds)
    check("... and the capture still cleared", s.captured is None and not u.pressed,
          (s.captured, u.pressed))


# 192. Two widgets keep their order when a callback raises ------------------------------------
def raising_callbacks():
    # Tabs.select: the page switches, on_change fires, the error propagates
    field = wxhud.TextField("x", on_commit=boom("field commit"))
    page1 = Column(field)
    changes = []
    tabs = wxhud.Tabs([("ONE", page1), ("TWO", Label("two"))], on_change=changes.append)
    s = Surface(tabs)
    s.resize(300, 120)
    s.focus(field)
    type_text(s, "Y")  # a change, so the blur commit fires when the page hides
    error = None
    try:
        tabs.select(1)
    except ValueError as exc:
        error = exc
    check("the raising hook of the hidden page propagates", isinstance(error, ValueError), error)
    check("... the page switched", tabs.index == 1, tabs.index)
    check("... and on_change fired anyway", changes == [1], changes)

    # the table's rename ends on focus loss even when on_rename raised
    table = Table([TableColumn("Name")], rows=[("k1", ["one"]), ("k2", ["two"])],
                  on_rename=boom("rename"))
    good = Button("GOOD")
    s = Surface(Board((table, 10, 10, 200, 80), (good, 10, 100, 80, 22)))
    s.resize(300, 140)
    table.start_rename("k1")
    field = table._rename_field
    type_text(s, "Q")
    errors = [mouse(s, "move", *centre(good)), mouse(s, "down", *centre(good)),
              mouse(s, "up", *centre(good))]
    error = next((e for e in errors if e is not None), None)
    check("the raising on_rename propagates", isinstance(error, ValueError), error)
    check("... and the rename ended", table.renaming is None, table.renaming)
    check("... the field is gone from the tree",
          not any(child is field for child in table.children), True)


# 193. The IconButton clips only when the rect is smaller than the glyph ---------------------
def iconbutton_clip():
    # structural: the clip runs only for a rect smaller than the glyph box
    clips = []
    original_clip = painter_module.Painter.clip

    @contextlib.contextmanager
    def recording_clip(self, x, y, w, h):
        clips.append((w, h))
        with original_clip(self, x, y, w, h):
            yield

    painter_module.Painter.clip = recording_clip
    try:
        for width, expected in ((22.0, False), (8.0, True), (10.0, True)):
            clips.clear()
            button = IconButton("open-folder", kind="plain")
            s = Surface(Board((button, 10, 5, width, 22)))
            s.resize(width + 40, 40)
            paint(s)
            check(f"a {width} px IconButton {'clips' if expected else 'draws unclipped'} its glyph",
                  bool(clips) == expected, clips)
    finally:
        painter_module.Painter.clip = original_clip

    # pixel check: at its natural size a Direct2D IconButton matches the
    # unclipped render pixel for pixel, through the window's 24-bit canvas
    if wx.GraphicsRenderer.GetDirect2DRenderer() is None:
        check("Direct2D is available on this machine", False)
        return

    W, H = 62, 42

    def window_canvas(root):
        """The screen-equivalent pixels of a never-shown window: the
        _render_box bitmap drawn onto a 24-bit canvas (the _on_paint call)."""
        frame = wx.Frame(None)  # never shown
        try:
            window = SurfaceWindow(frame, root, renderer="direct2d")
            window.SetSize((W, H))
            window.scale = 1.0
            bmp = window._render_box(wx.Rect(0, 0, W, H))
            canvas = wx.Bitmap(W, H, 24)
            dc = wx.MemoryDC(canvas)
            dc.SetBackground(wx.Brush(wx.Colour(255, 0, 255)))
            dc.Clear()
            dc.DrawBitmap(bmp, 0, 0)  # the _on_paint call
            dc.SelectObject(wx.NullBitmap)
            return canvas.ConvertToImage()
        finally:
            frame.Destroy()

    class Host(Widget):
        def __init__(self, body):
            super().__init__()
            self._body = body

        def paint(self, painter):
            self._body(painter, self.rect)

    def as_icon(painter, rect):
        x, y, w, h = rect
        painter.icon(x + w / 2, y + h / 2, "open-folder", 12.0, T.dim)

    def as_clipped_icon(painter, rect):
        x, y, w, h = rect
        with painter.clip(x, y, w, h):
            painter.icon(x + w / 2, y + h / 2, "open-folder", 12.0, T.dim)

    def diff_pixels(a, b):
        total = 0
        for y in range(H):
            for x in range(W):
                pa = (a.GetRed(x, y), a.GetGreen(x, y), a.GetBlue(x, y))
                pb = (b.GetRed(x, y), b.GetGreen(x, y), b.GetBlue(x, y))
                if pa != pb:
                    total += 1
        return total

    reference = window_canvas(Board((Host(as_icon), 10, 5, 22, 22)))
    button = IconButton("open-folder", kind="plain")
    drawn = window_canvas(Board((button, 10, 5, 22, 22)))
    clipped = window_canvas(Board((Host(as_clipped_icon), 10, 5, 22, 22)))
    check("a natural-size Direct2D IconButton matches the unclipped render "
          "pixel for pixel", diff_pixels(drawn, reference) == 0, diff_pixels(drawn, reference))
    check("... and a clipped render differs from it (the comparison is sensitive)",
          diff_pixels(clipped, reference) > 0, diff_pixels(clipped, reference))


section("188 the raising blur commit", raising_blur)
section("189 the blur commit that moves the focus", blur_moving_focus)
section("190 the raising capture_lost", raising_capture_lost)
section("191 the raising up", raising_up)
section("192 the raising callbacks", raising_callbacks)
section("193 the IconButton clip", iconbutton_clip)

print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
