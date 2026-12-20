r"""Acceptance tests for the second review of wxhud plan 2 task 2, the text
field (review items 156-164).

Written by the reviewer before the fixes: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong). Every field gets a fake clipboard; no
window is shown (the Direct2D checks paint a never-shown SurfaceWindow
offscreen); every width is measured with the measuring painter, never
assumed; the performance checks count Painter.text_width calls, never time.
The caret is found in the pixels: the columns that change when only the
field's `focused` flag is cleared and the same state is painted again.

Rules these checks pin:
- Replacing the text between a press and its first move, or mid-drag
  (set_text("ab"), Escape back to a shorter committed text, Ctrl+A then
  Backspace), never leaves the selection past the end: after the next
  move, while captured and after the release, both ends of `selection` lie
  in [0, len(text)] and the field paints without an error (item 156).
- Prefix widths cost no more than the characters they add: on a 10,000-
  character text, one keystroke at Home or mid-text, with the paint after
  it, calls Painter.text_width at most 4 times; set_text of a new 10,000-
  character text, or pasting one, with the paint after it, at most (its
  distinct characters + 4) times (item 157).
- A hidden masked secret is laid out as its dots, one per character: "日本語"
  and "abc" put the caret at End on the same column, the text's start plus
  three dots' measured width; select-all spans exactly three dots; a press
  two dots in lands on boundary 2; "e\u0301e\u0301" (four characters) puts
  the caret at the end of the fourth dot (item 158).
- On Direct2D the caret follows the glyphs Direct2D draws: twelve CJK
  characters, or "ab" and two emoji, at End in a never-shown SurfaceWindow
  with renderer="direct2d" (scale 1.0 and 1.5) put the caret within 3
  logical px of the right edge of the glyphs' ink (item 159).
- A click on SHOW / HIDE fits the scroll again: at End of a long masked
  text (40 periods; 30 CJK characters), after each click the caret's column
  is left of the caption's box, End (which re-fits the scroll) changes no
  pixel, and the caption's box paints as a two-character masked field's
  (item 160).
- The press that brings the focus does not scroll: a 60-character field
  left at Home, the focus elsewhere, a click at boundary 3 of what is on
  screen puts the caret at 3 and changes only the caret's columns
  (item 161).
- A press never puts the caret outside the text area: over a sweep of
  field widths (scroll phases), at Home and at End, masked and not, presses
  at the field's left edge + 0.05 px and at its right limit - 0.05 px (the
  rect's right edge; the caption's left edge when masked) keep the caret's
  column between the text's start and the rect's last column (left of the
  caption's box when masked) (item 162).
- A masked field 30-34 px wide either draws its SHOW caption (a recorded
  text call, never guessed from pixels: a dot's ClearType fringe reads as
  CYAN) and a press on it toggles `revealed`, or draws none, and then every
  press is a text press: the click that brings the focus and any later
  press leave the secret hidden, a press further right puts the caret on a
  later boundary, and a drag across the field selects (item 163; the first
  version of this check read pixels and misfired, see item 225).
- The widths follow the theme: set_text before the field is attached to a
  surface whose theme has size_small=16, and a switch of surface.theme to
  it after the first layout followed by resize, both put the caret at End
  on the text's width measured at size 16 (item 164).

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t2b.py
"""

import contextlib
import dataclasses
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


import wx  # noqa: E402

import wxhud  # noqa: E402
from wxhud import painter as painter_module  # noqa: E402
from wxhud.events import KeyEvent, MouseEvent  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, differs, ensure_app, move, paint, press  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Button  # noqa: E402

app = ensure_app()
MP = measuring_painter()
MONO = T.font_mono
DOT = "\u2022"
CJK = "\u65e5\u672c\u8a9e"  # three CJK characters, each wider than a Consolas cell

TextField = getattr(wxhud, "TextField", None)


def mono_width(s, theme=T):
    return measuring_painter(theme).text_width(s, theme.size_small, face=theme.font_mono) if s else 0.0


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
    """One field at (FX, FY, w, FH), optionally a Button below it, a fake
    clipboard, on the given theme. `prepare(field)` runs before the field
    is attached to its surface."""

    def __init__(self, text="", masked=False, w=FW, other=True, theme=T, prepare=None, clip=""):
        if TextField is None:
            raise RuntimeError("wxhud has no TextField")
        self.w = w
        self.commits = []
        self.clip = FakeClipboard(clip)
        self.field = TextField(text, on_commit=self.commits.append, masked=masked, clipboard=self.clip)
        if prepare is not None:
            prepare(self.field)
        spots = [(self.field, FX, FY, w, FH)]
        self.other = None
        if other:
            self.other = Button("OTHER")
            spots.append((self.other, FX, 46, 60, FH))
        self.board = Board(*spots)
        self.surface = Surface(self.board, theme=theme)
        self.surface.resize(260, 80)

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

    def down(self, x):
        move(self.surface, x, MID_Y)
        self.surface.dispatch_mouse(MouseEvent("down", float(x), MID_Y))

    def move(self, x):
        self.surface.dispatch_mouse(MouseEvent("move", float(x), MID_Y))

    def up(self, x):
        self.surface.dispatch_mouse(MouseEvent("up", float(x), MID_Y))

    def click(self, x):
        click(self.surface, x, MID_Y)

    def caret(self):
        """The caret's columns: those that change (in at least 5 rows) when
        only the field's focused flag is cleared and the same state is
        painted again."""
        focused = self.render()
        field = self.field
        was = field.focused
        field.focused = False
        try:
            plain = self.render()
        finally:
            field.focused = was
        return changed_columns(plain, focused, least=5, right=FX + int(math.ceil(self.w)))


def sel(field):
    return tuple(sorted(field.selection))


def changed_columns(a, b, least=1, right=FX + FW):
    """Columns inside the field (its last row, the border, left out) where
    at least `least` pixels differ between the two bitmaps."""
    one, two = a.ConvertToImage(), b.ConvertToImage()
    columns = []
    for px in range(FX, right):
        total = sum(1 for py in range(FY + 1, FY + FH - 1) if rgb(one, px, py) != rgb(two, px, py))
        if total >= least:
            columns.append(px)
    return columns


def one(columns):
    return columns[0] if len(columns) == 1 else None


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


@contextlib.contextmanager
def counting_widths():
    """Count every Painter.text_width call, on any painter."""
    counter = {"calls": 0}
    original = painter_module.Painter.text_width

    def text_width(self, s, size, weight=400, face=None):
        counter["calls"] += 1
        if face is None:
            return original(self, s, size, weight)
        return original(self, s, size, weight, face=face)

    painter_module.Painter.text_width = text_width
    try:
        yield counter
    finally:
        painter_module.Painter.text_width = original


def drawn(scene):
    with recording_text() as calls:
        scene.render()
    return calls


def text_start(scene):
    """Where the field's text (or its dots) starts: the leftmost recorded
    call in the field's rows that is not the caption, from its anchor and
    alignment (unscrolled fields only)."""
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


def caption_box(call, w=FW):
    left = int(math.ceil(caption_left(call)))
    return (left, FY + 1, FX + int(math.ceil(w)) - left, FH - 2)


def _runs(n):
    """Periods in runs of 1, 2, 3, ... separated by one space, cut at n: no
    tall strokes, and no period, so any scroll shows in the pixels."""
    out, run = "", 1
    while len(out) < n:
        out += "." * run + " "
        run += 1
    return out[:n]


LONG = _runs(60)


# 156. The text replaced under a press -------------------------------------------------------------------
def inside_and_paints(scene):
    field = scene.field
    lo, hi = sel(field)
    inside = 0 <= lo <= hi <= len(field.text) and 0 <= field.caret <= len(field.text)
    error = None
    try:
        scene.render()
    except Exception as exc:  # noqa: BLE001 - the failure is the finding
        error = f"{type(exc).__name__}: {exc}"
    return inside and error is None, (field.text, field.selection, error)


def replaced_under_a_press():
    actions = (
        ('set_text("ab")', lambda scene: scene.field.set_text("ab")),
        ("Escape back to the shorter committed \"abc\"", lambda scene: scene.key("escape")),
        ("Ctrl+A then Backspace", lambda scene: (scene.ctrl("a"), scene.key("backspace"))),
    )
    for timing in ("between the press and its first move", "mid-drag"):
        for label, act in actions:
            scene = Scene("abc")
            field = scene.field
            scene.focus()
            scene.key("end")
            scene.type("defgh")  # "abcdefgh", the committed value still "abc"
            start = text_start(scene)
            scene.down(start + mono_width("abcdefg"))
            if field.caret != 7:
                check(f"premise: a press at boundary 7 of \"abcdefgh\" puts the caret there ({label})",
                      False, field.caret)
                continue
            if timing == "mid-drag":
                scene.move(start + mono_width("abcdefgh"))  # the drag selects (7, 8)
            act(scene)
            scene.move(start + mono_width("a"))
            captured = scene.surface.captured is field
            ok, detail = inside_and_paints(scene)
            check(f"{label} {timing}, then a move while captured: the selection stays inside the text "
                  f"and the field paints (item 156)", captured and ok, (captured, detail))
            scene.up(start + mono_width("a"))
            ok, detail = inside_and_paints(scene)
            check(f"... and after the release (item 156)", ok, detail)


attempt("item 156: the text replaced under a press", replaced_under_a_press)


# 157. Prefix widths without O(n^2) measuring ---------------------------------------------------------------
BASE = "abcdefghij" * 1000  # 10,000 characters, ten distinct ones
KEYSTROKE_CALLS = 4


def prefix_cost():
    scene = Scene(BASE, other=False)
    field = scene.field
    scene.focus()
    scene.key("home")
    scene.render()
    with counting_widths() as counter:
        scene.type("y")
        scene.render()
    check(f"one keystroke at Home of a 10,000-character text, with the paint after it, calls text_width "
          f"at most {KEYSTROKE_CALLS} times (item 157)",
          field.text == "y" + BASE and counter["calls"] <= KEYSTROKE_CALLS, (counter["calls"], len(field.text)))

    scene.keys("right", 4999)  # the caret mid-text, after "y" and 4,999 characters
    scene.render()
    with counting_widths() as counter:
        scene.type("z")
        scene.render()
    check(f"one keystroke mid-text, with the paint after it, calls text_width at most {KEYSTROKE_CALLS} times "
          f"(item 157)", field.text[5000] == "z" and len(field.text) == 10002 and counter["calls"] <= KEYSTROKE_CALLS,
          (counter["calls"], field.caret))

    new = "klmnopqrst" * 1000
    with counting_widths() as counter:
        field.set_text(new)
        scene.render()
    limit = len(set(new)) + KEYSTROKE_CALLS
    check(f"set_text of a new 10,000-character text, with the paint after it, calls text_width at most "
          f"(distinct characters + {KEYSTROKE_CALLS}) = {limit} times (item 157)",
          field.text == new and counter["calls"] <= limit, counter["calls"])

    pasted = "uvwxyz0123" * 1000
    scene = Scene("", other=False, clip=pasted)
    field = scene.field
    scene.focus()
    scene.render()
    with counting_widths() as counter:
        scene.ctrl("v")
        scene.render()
    limit = len(set(pasted)) + KEYSTROKE_CALLS
    check(f"pasting a 10,000-character text, with the paint after it, calls text_width at most "
          f"(distinct characters + {KEYSTROKE_CALLS}) = {limit} times (item 157)",
          field.text == pasted and counter["calls"] <= limit, counter["calls"])


attempt("item 157: the cost of the prefix widths", prefix_cost)


# 158. A hidden secret is laid out as its dots ----------------------------------------------------------------
def dots_layout():
    columns = {}
    for secret, dots in ((CJK, 3), ("abc", 3), ("e\u0301e\u0301", 4)):
        name = secret.encode("unicode_escape").decode()
        scene = Scene(secret, masked=True)
        field = scene.field
        start = text_start(scene)
        end = start + mono_width(DOT * dots)
        scene.focus()  # selects all
        image = scene.render().ConvertToImage()
        hits = sorted({px for px in range(FX, FX + FW) for py in range(FY + 1, FY + FH - 1)
                       if near(rgb(image, px, py), SELECTED, 10) or near(rgb(image, px, py), SELECTED_BARE, 10)})
        check(f"hidden \"{name}\": select-all spans exactly {dots} dots, within 1 px (item 158)",
              bool(hits) and abs(hits[0] - start) <= 1 and abs(hits[-1] + 1 - end) <= 1,
              (hits[:1], hits[-1:], round(start, 2), round(end, 2)))
        scene.key("end")
        column = one(scene.caret())
        columns[secret] = column
        check(f"hidden \"{name}\" at End: the caret's column is the text's start plus {dots} dots' measured "
              f"width, within 1 px (item 158)", column is not None and abs(column + 0.5 - end) <= 1.0,
              (scene.caret(), round(end, 2)))
        x = start + mono_width(DOT * 2)
        scene.down(x)
        scene.up(x)
        check(f"hidden \"{name}\": a press two dots in lands on boundary 2 (item 158)",
              (field.caret, sel(field)) == (2, (2, 2)), (field.caret, field.selection))
    check("hidden \"\\u65e5\\u672c\\u8a9e\" and \"abc\" put the caret at End on the same pixel column (item 158)",
          columns.get(CJK) is not None and columns.get(CJK) == columns.get("abc"),
          (columns.get(CJK), columns.get("abc")))


attempt("item 158: a hidden secret's dots", dots_layout)


# 159. Direct2D widths ---------------------------------------------------------------------------------------
def direct2d_caret():
    if wx.GraphicsRenderer.GetDirect2DRenderer() is None:
        check("Direct2D is available on this machine", False)
        return
    from wxhud.window import SurfaceWindow

    frame = wx.Frame(None)  # never shown
    try:
        for text, label in (("\u4e2d\u6587\u5b57" * 4, "twelve CJK characters"),
                            ("ab\U0001F600\U0001F600", "\"ab\" and two emoji")):
            for scale in (1.0, 1.5):
                field = TextField(text, clipboard=FakeClipboard())
                window = SurfaceWindow(frame, Board((field, FX, FY, FW, FH)), renderer="direct2d")
                try:
                    window.SetSize(int(220 * scale), int(50 * scale))
                    window.scale = scale
                    window.surface.focus(field)
                    press(window.surface, "end")
                    focused = window.render_to_bitmap().ConvertToImage()
                    window.surface.focus(None)
                    plain = window.render_to_bitmap().ConvertToImage()
                finally:
                    window.Destroy()
                y0, y1 = int((FY + 2) * scale), int((FY + FH - 2) * scale)
                x0, x1 = int(FX * scale), int((FX + FW) * scale)
                caret = [px for px in range(x0, x1)
                         if sum(1 for py in range(y0, y1) if rgb(focused, px, py) != rgb(plain, px, py))
                         >= int(6 * scale)]
                ink = [px for px in range(x0, x1)
                       if any(sum(rgb(plain, px, py)) > sum(FIELD_BG) + 90 for py in range(y0, y1))]
                gap = (caret[0] - ink[-1] - 1) / scale if caret and ink else None
                check(f"Direct2D x{scale}: {label} at End put the caret within 3 logical px of the glyphs' "
                      f"ink right edge (item 159)", gap is not None and abs(gap) <= 3,
                      (caret, ink[-1:] if ink else None, gap))
    finally:
        frame.Destroy()


attempt("item 159: the caret on Direct2D", direct2d_caret)


# 160. The caption toggle fits the scroll ---------------------------------------------------------------------
def caption_refit():
    for text, label in (("." * 40, "40 periods"), (CJK * 10, "30 CJK characters")):
        long_scene = Scene(text, masked=True)
        short_scene = Scene("ss", masked=True)
        for scene in (long_scene, short_scene):
            scene.focus()
            scene.key("end")
        for word, after in (("SHOW", "HIDE"), ("HIDE", "SHOW")):
            for scene in (long_scene, short_scene):
                call = caption(scene, word)
                if call is None:
                    raise RuntimeError(f"the {word} caption is not drawn")
                scene.click(caption_centre(call))
            revealed = after == "HIDE"
            check(f"{label}, masked, at End: a click on {word} toggles both fields",
                  long_scene.field.revealed == revealed and short_scene.field.revealed == revealed,
                  (long_scene.field.revealed, short_scene.field.revealed))
            call = caption(long_scene, after)
            if call is None:
                check(f"the {after} caption is drawn", False)
                return
            box = caption_box(call)
            column = one(long_scene.caret())
            check(f"{label}: after the click on {word} the caret's column is left of the {after} caption's "
                  f"box (item 160)", column is not None and column < box[0], (long_scene.caret(), box[0]))
            before = long_scene.render()
            long_scene.key("end")
            check(f"{label}: after the click on {word} the scroll is already fitted: End changes no pixel "
                  f"(item 160)", not differs(before, long_scene.render(), (FX, FY + 1, FW, FH - 2)),
                  changed_columns(before, long_scene.render())[:12])
            check(f"{label}: after the click on {word} the {after} caption's box paints as a two-character "
                  f"masked field's (item 160)",
                  not differs(long_scene.render(), short_scene.render(), box), box)


attempt("item 160: the caption toggle fits the scroll", caption_refit)


# 161. The press that brings the focus ------------------------------------------------------------------------
def focusing_press():
    start = text_start(Scene("..."))  # an unscrolled text's start (a fresh long field starts at its end)
    scene = Scene(LONG)
    field = scene.field
    scene.focus()
    scene.key("home")
    scene.surface.focus(scene.other)
    check("premise: the focus moved to the other widget", not field.focused and scene.other.focused)
    before = scene.render()
    x = start + mono_width(LONG[:3])
    scene.click(x)
    check("a click at boundary 3 of what is on screen focuses the field and puts the caret at 3, with no "
          "selection (item 161)", field.focused and (field.caret, sel(field)) == (3, (3, 3)),
          (field.focused, field.caret, field.selection))
    after = scene.render()
    caret = scene.caret()
    moved = changed_columns(before, after)
    check("... and only the caret's columns change: the text did not scroll under the pointer (item 161)",
          bool(caret) and set(moved) <= set(caret), (caret, [px for px in moved if px not in caret][:12]))


attempt("item 161: the press that brings the focus", focusing_press)


# 162. A press at the very edge of a scrolled text --------------------------------------------------------------
def presses_at_the_edges():
    left_edge = math.floor(text_start(Scene("...")))
    bad = []
    total = 0
    for j in range(8):
        w = FW + j * CW / 8  # each width a different scroll phase
        for masked in (False, True):
            for where in ("home", "end"):
                scene = Scene("." * 80, masked=masked, w=w)
                field = scene.field
                scene.focus()
                scene.key(where)
                if masked:
                    call = caption(scene, "SHOW")
                    if call is None:
                        raise RuntimeError("the SHOW caption is not drawn")
                    limit = caption_left(call)
                    last = math.floor(limit + 0.5)
                else:
                    limit = FX + w
                    last = math.ceil(FX + w) - 1
                for x in (FX + 0.05, limit - 0.05):
                    scene.down(x)
                    scene.up(x)
                    total += 1
                    column = one(scene.caret())
                    if column is None or not left_edge <= column <= last or field.revealed:
                        bad.append((round(w, 2), masked, where, round(x, 2), field.caret, column, last))
    check(f"presses at the left edge + 0.05 and the right limit - 0.05 of scrolled fields keep the caret's "
          f"column inside the text area ({total} presses over 8 scroll phases) (item 162)", not bad,
          (len(bad), bad[:6]))


attempt("item 162: presses at the edges", presses_at_the_edges)


# 163. A narrow masked field's caption ---------------------------------------------------------------------------
def narrow_caption():
    for w in (30, 32, 34):
        scene = Scene("secret", masked=True, w=w)
        field = scene.field
        call = caption(scene, "SHOW")
        if call is not None:
            scene.focus()
            scene.click(caption_centre(call))
            check(f"a {w} px masked field that draws its SHOW caption toggles revealed on a press on it "
                  f"(item 163)", field.revealed, field.revealed)
            continue
        # no caption drawn: every press is a text press
        left, right = FX + 3.0, FX + w - 3.0
        scene.click(right)  # the click that brings the focus
        after_focus = (field.focused, field.revealed)
        at_right = field.caret
        scene.click(left)
        at_left = field.caret
        revealed_later = field.revealed
        scene.down(left)
        scene.move(right)
        scene.up(right)
        selection = sel(field)
        check(f"a {w} px masked field without its caption: the click that brings the focus leaves the secret "
              f"hidden (item 163)", after_focus == (True, False), after_focus)
        check(f"... and a later press leaves it hidden too (item 163)", not revealed_later, revealed_later)
        check(f"... a press further right puts the caret on a later boundary (item 163)",
              at_left < at_right, (at_left, at_right))
        check(f"... and a drag across the field selects (item 163)", selection[0] != selection[1], selection)


attempt("item 163: a narrow masked field's caption", narrow_caption)


# 164. The widths follow the theme --------------------------------------------------------------------------------
BIG = dataclasses.replace(T, size_small=16)


def theme_widths():
    text = "." * 10
    wide = mono_width(text, BIG)
    check("premise: ten periods measure wider at size 16 than at 11", wide > mono_width(text) + 10,
          (round(wide, 2), round(mono_width(text), 2)))

    scene = Scene("", theme=BIG, prepare=lambda field: field.set_text(text))
    start = text_start(scene)
    scene.focus()
    scene.key("end")
    column = one(scene.caret())
    check("set_text before attaching to a size-16 surface: the caret at End sits on the size-16 measured "
          "width, within 1.5 px (item 164)", column is not None and abs(column + 0.5 - (start + wide)) <= 1.5,
          (scene.caret(), round(start + wide, 2)))

    scene = Scene(text)
    scene.focus()
    scene.key("end")
    scene.render()
    scene.surface.theme = BIG
    scene.surface.resize(260, 80)
    start = text_start(scene)
    column = one(scene.caret())
    check("surface.theme switched to size 16 after the first layout, then resize: the caret at End sits on "
          "the size-16 measured width, within 1.5 px (item 164)",
          column is not None and abs(column + 0.5 - (start + wide)) <= 1.5,
          (scene.caret(), round(start + wide, 2)))


attempt("item 164: the widths follow the theme", theme_widths)


print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
