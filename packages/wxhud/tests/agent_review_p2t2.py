r"""Edge cases of the wxhud text field review fixes (plan 2 task 2 review,
items 144, 145 and 148) that the reviewer's test leaves open — protocol
"Before coding a task item", step 3.

The reviewer's `test_review_p2t2.py` pins items 139-143, 146 and 147. These
checks pin the three items without a test from the reviewer, plus two scroll
invariants:

- 144: a long text draws only its visible slice, placed at its measured x;
  the slice contains the caret's character; a short text draws whole.
- 145: a masked field narrower than the caption gives it no room, so no
  press toggles SHOW; the caption never starts left of the text's first
  cell; no ink lands outside the rect.
- 148: SystemClipboard.set_text Flushes after SetData — a recording fake in
  place of the module's wx, never the real clipboard — in the order Open,
  SetData, Flush, Close; an already-open clipboard SetData + Flush and no
  Close; a clipboard that cannot open does nothing.
- The scroll state stays within [0, text width - visible width] after any
  key sequence, and a press never changes it.

Run from the repository root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_review_p2t2.py
"""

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


import wxhud  # noqa: E402
import wxhud.clipboard as clipboard_module  # noqa: E402
import wxhud.painter as painter_module  # noqa: E402
from wxhud.events import KeyEvent, MouseEvent  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import ensure_app, paint, press  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402

ensure_app()
MP = measuring_painter()
MONO = T.font_mono
FX, FY, FW, FH = 20, 10, 120, int(T.row_h)
MID_Y = FY + FH / 2
CW = MP.text_width(".", T.size_small, face=MONO)  # one Consolas cell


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
    """One field at (FX, FY, FW, FH), a fake clipboard, the callbacks' logs."""

    def __init__(self, text="", masked=False, w=FW):
        self.clip = FakeClipboard()
        self.field = wxhud.TextField(text, masked=masked, clipboard=self.clip)
        self.board = Board((self.field, FX, FY, w, FH))
        self.surface = Surface(self.board)
        self.surface.resize(220, 80)

    def focus(self):
        self.surface.focus(self.field)

    def key(self, key, *mods):
        press(self.surface, key, *mods)

    def render(self):
        return paint(self.surface)


def mono_width(s):
    return MP.text_width(s, T.size_small, face=MONO) if s else 0.0


class RecordingText:
    """Records every Painter.text call as a dict (like the reviewer's test)."""

    def __enter__(self):
        calls = []
        original = painter_module.Painter.text

        def text(self, x, y, s, size, color, weight=400, align="l", face=None):
            calls.append({"x": x, "y": y, "s": s, "size": size, "weight": weight,
                          "align": align, "face": face})
            if face is None:
                return original(self, x, y, s, size, color, weight, align)
            return original(self, x, y, s, size, color, weight, align, face=face)

        painter_module.Painter.text = text
        self._original = original
        return calls

    def __exit__(self, *exc):
        painter_module.Painter.text = self._original
        return False


def drawn(scene):
    with RecordingText() as calls:
        scene.render()
    return calls


def near(a, b, tol):
    return all(abs(a[i] - b[i]) <= tol for i in range(3))


def rgb(image, x, y):
    return (image.GetRed(x, y), image.GetGreen(x, y), image.GetBlue(x, y))


# 144. A long text draws only its visible slice, at its measured x -----------
def visible_slice():
    LONG = "W" * 5000
    scene = Scene(LONG)
    scene.focus()
    scene.key("end")
    field = scene.field
    calls = [call for call in drawn(scene) if call["s"] not in ("SHOW", "HIDE")]
    check("a 5,000-character field draws exactly one text call", len(calls) == 1, len(calls))
    if len(calls) != 1:
        return
    call = calls[0]
    check("... a slice, not the whole text", 0 < len(call["s"]) < len(LONG), len(call["s"]))
    # the slice sits at its measured x: a whole number of cells from the
    # text's left edge, the scroll included
    cells = (call["x"] - (FX + 2.0 - field._scroll_x)) / CW
    check("... placed at its measured x (a whole number of cells from the "
          "text's left edge, the scroll included)",
          abs(cells - round(cells)) <= 0.01 and round(cells) >= 0, round(cells, 3))
    lo = round(cells)
    check("... the slice starts within the text", 0 <= lo <= len(LONG) - len(call["s"]), lo)
    check("... the slice ends within the text",
          lo + len(call["s"]) <= len(LONG), lo + len(call["s"]))
    # the caret's character is inside the slice: the caret's column between
    # the slice's left edge and its right edge
    widths = field._prefix_widths(T, "default")
    caret_col = FX + 2.0 + widths[len(LONG)] - field._scroll_x
    slice_right = call["x"] + mono_width(call["s"])
    check("... and the slice contains the caret's character (End)",
          call["x"] - 1 <= caret_col <= slice_right + 1, (round(caret_col, 1),
                                                          round(call["x"], 1), round(slice_right, 1)))
    # nothing is drawn past the text area, with one cell of slack
    check("... and the slice stops at the text area (one cell of slack)",
          slice_right <= FX + FW - 2.0 + CW + 1, round(slice_right, 1))

    short = Scene("abcdef")
    short.focus()
    short.key("end")
    short_calls = [call for call in drawn(short) if call["s"] not in ("SHOW", "HIDE")]
    check("a short text draws whole", len(short_calls) == 1 and short_calls[0]["s"] == "abcdef",
          [call["s"] for call in short_calls])


# 145. A masked field narrower than the caption --------------------------------
def narrow_masked():
    for w in (10, 20, 30):
        scene = Scene("secret", masked=True, w=w)
        field = scene.field
        check(f"a masked field {w} px wide: the caption never starts left of "
              f"the text's first cell", field._caption_left(T) >= FX + 2.0,
              round(field._caption_left(T), 2))
        check(f"... it has no room of its own, so no press toggles SHOW "
              f"(item 225: the behaviour bends to no check that guesses "
              f"the caption from pixels)",
              not field._caption_has_room(T), field._caption_has_room(T))
        scene.focus()
        for x in (FX + 1, FX + w / 2, FX + w - 2):
            scene.surface.dispatch_mouse(MouseEvent("down", x, MID_Y))
            scene.surface.dispatch_mouse(MouseEvent("up", x, MID_Y))
        check(f"... and presses across the rect never reveal ({w})",
              field.revealed is False, field.revealed)
        check(f"... the caret still works ({w})", field.caret == len("secret"), field.caret)
        scene.render()  # paints without an error

    # no ink outside the rect: the caret and the caption stay inside
    scene = Scene("secret", masked=True, w=20)
    scene.focus()
    scene.key("end")
    image = scene.render().ConvertToImage()
    outside = 0
    for px in range(FX - 6, FX + 20 + 6):
        for py in range(FY - 3, FY + FH + 3):
            inside = FX <= px < FX + 20 and FY <= py < FY + FH
            if near(rgb(image, px, py), T.text, 48) and not inside:
                outside += 1
    check("a masked field 20 px wide draws no ink outside its rect", outside == 0, outside)

    # 231: the caption yields entirely when the text area cannot hold one
    # dot — a drawn caption must be a pressable one (item 225's invariant);
    # at 40 px the caption leaves 5.1 px, so it yields and every press is
    # a text press. A wider field keeps the caption: a press on it toggles.
    scene = Scene("secret", masked=True, w=40)
    field = scene.field
    check("a masked field 40 px wide yields its caption: the text area "
          "cannot hold one dot (item 231)", not field._caption_has_room(T),
          field._caption_has_room(T))
    scene.focus()
    scene.surface.dispatch_mouse(MouseEvent("down", FX + 4, MID_Y))
    scene.surface.dispatch_mouse(MouseEvent("up", FX + 4, MID_Y))
    check("... a press left of the caption does not reveal", field.revealed is False, field.revealed)
    check("... and it places the caret", 0 <= field.caret <= len("secret"), field.caret)
    scene.surface.dispatch_mouse(MouseEvent("down", FX + 30, MID_Y))
    scene.surface.dispatch_mouse(MouseEvent("up", FX + 30, MID_Y))
    check("... a press on the yielded caption stays a text press (item 231)",
          field.revealed is False, field.revealed)

    scene = Scene("secret", masked=True, w=50)
    field = scene.field
    check("a masked field 50 px wide keeps its caption", field._caption_has_room(T),
          field._caption_has_room(T))
    scene.focus()
    scene.surface.dispatch_mouse(MouseEvent("down", FX + 30, MID_Y))
    scene.surface.dispatch_mouse(MouseEvent("up", FX + 30, MID_Y))
    check("... a press on the caption reveals once", field.revealed is True, field.revealed)


# 148. SystemClipboard.set_text Flushes ----------------------------------------
class RecordingClipboard:
    """Replaces wxhud.clipboard.wx.TheClipboard: records every call."""

    def __init__(self, can_open=True, already_open=False):
        self.calls = []
        self.can_open = can_open
        self._opened = already_open

    def IsOpened(self):
        self.calls.append("IsOpened")
        return self._opened

    def Open(self):
        self.calls.append("Open")
        self._opened = self.can_open
        return self.can_open

    def SetData(self, data):
        self.calls.append("SetData")

    def Flush(self):
        self.calls.append("Flush")

    def Close(self):
        self.calls.append("Close")
        self._opened = False

    def GetData(self, data):
        self.calls.append("GetData")
        return False


class FakeWx:
    """Stands in for the wx module inside wxhud.clipboard: the real
    clipboard is never touched."""

    def __init__(self, clip):
        self.TheClipboard = clip

    @staticmethod
    def TextDataObject(text=""):
        return ("data", text)


def clipboard_flush():
    real_wx = clipboard_module.wx
    try:
        clip = RecordingClipboard()
        clipboard_module.wx = FakeWx(clip)
        clipboard_module.SystemClipboard().set_text("hi")
        order = [call for call in clip.calls if call in ("Open", "SetData", "Flush", "Close")]
        check("set_text opens, sets, Flushes and closes, in that order",
              order == ["Open", "SetData", "Flush", "Close"], order)

        clip = RecordingClipboard(already_open=True)
        clipboard_module.wx = FakeWx(clip)
        clipboard_module.SystemClipboard().set_text("hi")
        order = [call for call in clip.calls if call in ("Open", "SetData", "Flush", "Close")]
        check("... an already-open clipboard sets and Flushes, closing nothing "
              "it did not open", order == ["SetData", "Flush"], order)

        clip = RecordingClipboard(can_open=False)
        clipboard_module.wx = FakeWx(clip)
        clipboard_module.SystemClipboard().set_text("hi")  # must not raise
        order = [call for call in clip.calls if call in ("Open", "SetData", "Flush", "Close")]
        check("... a clipboard that cannot open does nothing and does not raise",
              order == ["Open"], order)
    finally:
        clipboard_module.wx = real_wx


# The scroll state: its bounds, and a press never changes it -------------------
def scroll_state():
    scene = Scene("." * 60)
    field = scene.field
    scene.focus()
    visible = (FX + FW - 2.0) - (FX + 2.0)

    def within_bounds():
        widths = field._prefix_widths(T, "default")
        max_scroll = max(0.0, widths[len(field.text)] - visible)
        return -1e-9 <= field._scroll_x <= max_scroll + 1e-9

    scene.key("end")
    check("at the end of a long text the scroll is within [0, text width - visible width]",
          within_bounds(), round(field._scroll_x, 2))
    for key, times in (("left", 10), ("right", 25), ("home", 1), ("end", 1), ("left", 3)):
        for _ in range(times):
            scene.key(key)
    check("... after Lefts, Rights, Home and End it stays within bounds",
          within_bounds(), round(field._scroll_x, 2))
    scene.key("backspace")
    check("... after a Backspace it stays within bounds", within_bounds(),
          round(field._scroll_x, 2))
    before = field._scroll_x
    scene.surface.dispatch_mouse(MouseEvent("move", FX + 6, MID_Y))
    scene.surface.dispatch_mouse(MouseEvent("down", FX + 6, MID_Y))
    scene.surface.dispatch_mouse(MouseEvent("up", FX + 6, MID_Y))
    check("a press never changes the scroll", field._scroll_x == before,
          (before, field._scroll_x))
    check("... and the caret moved to the press", 0 <= field.caret <= 60, field.caret)


visible_slice()
narrow_masked()
clipboard_flush()
scroll_state()

print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
