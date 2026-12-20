r"""Edge cases of the wxhud text field's cluster width model that the
reviewer has no test for — item 231's nit bundle, pinned one by one.
Item 226-230's test is the reviewer's `test_review_p2t2d.py`. These checks
pin:

- keycap: typed one code point at a time ("a", "b", "1", VS16, U+20E3),
  the caret at End sits on the column the same text set at once puts it,
  and the keycap is measured as one whole cluster — the old incremental
  model measured its pieces apart, and on Direct2D left the caret 6 px
  past the text's end, inside the glyph's ink. The keycap's ink overhangs
  its advance by a few px on GDI+ (the enclosing box is wider than the
  cell); the width model chases advances, so the pin is the column, not
  the ink.
- consecutive flags: two regional-indicator pairs are two clusters — the
  caret stops between them (arrows step over one flag at a time), a press
  inside the second flag maps to its start or end, Backspace and Delete
  remove one flag, Shift+Right and a drag select one flag whole.
- Mongolian (U+1800-U+18AF) is in _SHAPED_RANGES: its text goes through
  the shaped-run path — the caret at End is within 3 px of the ink and on
  the column the same text set at once puts it, and a keystroke at Home
  of a long Mongolian text stays cheap.
- a keystroke at Home on a 10,000-character Latin, CJK or emoji text
  calls text_width at most 4 times with the paint after it (item 157's
  budget holds for every kind, both renderers).
- a press in the 2 px left padding of a scrolled field followed by a
  motion at the same point selects no character and scrolls nothing —
  the scenario is one where the press and a drag move map the same point
  differently, which is what made the old code select one character.
- masked fields 35-40 px wide draw their dots: the caption is kept only
  when the text area holds one dot's width, so at 35-40 px it yields,
  every press is a text press and the field still takes typing; a 41 px
  field keeps its caption and a 30 px field is unchanged.
- the stale cache comment at textfield.py's __init__ (which still listed
  "advances") is gone.

Renderers and scales without a window, as test_review_p2t2d.py does: the
surface's `renderer` is set to "default" (GDI+) or "direct2d", every
pointer position is a whole physical pixel divided by the scale, and the
surface is painted the way SurfaceWindow paints it. No window or frame is
created or shown. Run from the repository root:

    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_review_p2t2d.py
"""

import bisect
import contextlib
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
from wxhud.painter import Painter, context_for, measuring_painter_for  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import ensure_app, press  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.textfield import _cluster_end, _is_shaped, _script_of  # noqa: E402

app = ensure_app()
TextField = getattr(wxhud, "TextField", None)

RENDERERS = ("default", "direct2d")
SCALES = (1.0, 1.5)
FX, FY, FW, FH = 20, 10, 120, int(T.row_h)
MID_Y = FY + FH / 2
SURFACE_W, SURFACE_H = 260, 80
TOLERANCE = 3.0  # item 159: the caret within 3 logical px of the ink

KEYCAP = "1\ufe0f\u20e3"  # keycap one
ES = "\U0001F1EA\U0001F1F8"  # flag Spain
FR = "\U0001F1EB\U0001F1F7"  # flag France
MONG = "\u182e\u1823\u1829\u182d\u1823\u182f"  # a Mongolian word


def esc(s):
    return s.encode("unicode_escape").decode("ascii")


def blend(colour, alpha, under=T.background):
    return tuple(round(colour[i] * alpha + under[i] * (1 - alpha)) for i in range(3))


FIELD_BG = blend(T.cyan, 0.05)
INK_FLOOR = sum(FIELD_BG) + 90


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

    def get_text(self):
        return self.text

    def set_text(self, s):
        self.text = s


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


class Scene:
    """One field at (FX, FY, w, FH) on a bare Surface measuring with
    `renderer`, laid out, pointed at and painted as SurfaceWindow does at
    `scale`."""

    def __init__(self, text="", masked=False, w=FW, renderer="default", scale=1.0, clip=""):
        if TextField is None:
            raise RuntimeError("wxhud has no TextField")
        self.w = w
        self.renderer = renderer
        self.scale = scale
        self.clip = FakeClipboard(clip)
        self.field = TextField(text, masked=masked, clipboard=self.clip)
        self.surface = Surface(Board((self.field, FX, FY, w, FH)))
        self.surface.renderer = renderer
        self.surface.resize(round(SURFACE_W * scale) / scale, round(SURFACE_H * scale) / scale)

    def snap(self, v):
        """A logical coordinate as the window delivers it: a whole physical pixel / scale."""
        return round(v * self.scale) / self.scale

    def mouse(self, kind, x):
        self.surface.dispatch_mouse(MouseEvent(kind, self.snap(x), self.snap(MID_Y)))

    def down(self, x):
        self.mouse("move", x)  # the hover first, as a real pointer
        self.mouse("down", x)

    def click(self, x):
        self.down(x)
        self.mouse("up", x)

    def focus(self):
        self.surface.focus(self.field)

    def key(self, key, *mods):
        press(self.surface, key, *mods)

    def type(self, text):
        """One char event per code point."""
        for char in text:
            self.surface.dispatch_key(KeyEvent("char", char=char))

    def ctrl(self, char):
        self.surface.dispatch_key(KeyEvent("char", frozenset({"ctrl"}), char))

    def render(self):
        """The surface painted as SurfaceWindow paints it: a bitmap of the
        physical size, the renderer's context scaled by the scale."""
        scale = self.scale
        bitmap = wx.Bitmap(round(SURFACE_W * scale), round(SURFACE_H * scale), 32)
        dc = wx.MemoryDC(bitmap)
        gc = context_for(dc, self.renderer)
        painter = Painter(gc, self.surface.theme, self.renderer)
        try:
            gc.Scale(scale, scale)
            self.surface.paint(painter)
        finally:
            painter.release()
            del gc
            dc.SelectObject(wx.NullBitmap)
        return bitmap

    def look(self):
        """(caret columns, ink columns), physical pixels inside the field."""
        field = self.field
        focused = self.render()
        was = field.focused
        field.focused = False
        try:
            plain = self.render()
        finally:
            field.focused = was
        one, two = focused.ConvertToImage(), plain.ConvertToImage()
        width = one.GetWidth()
        lit, dark = bytes(one.GetData()), bytes(two.GetData())
        scale = self.scale
        y0, y1 = int((FY + 2) * scale), int((FY + FH - 2) * scale)
        x0, x1 = int(FX * scale), int((FX + self.w) * scale)
        least = int(6 * scale)
        caret, ink = [], []
        for px in range(x0, x1):
            changed, inked = 0, False
            for py in range(y0, y1):
                i = (py * width + px) * 3
                if lit[i:i + 3] != dark[i:i + 3]:
                    changed += 1
                if not inked and dark[i] + dark[i + 1] + dark[i + 2] > INK_FLOOR:
                    inked = True
            if changed >= least:
                caret.append(px)
            if inked:
                ink.append(px)
        return caret, ink

    def gap(self):
        """(caret - ink right edge in logical px or None, first caret column or None)."""
        caret, ink = self.look()
        if not caret or not ink:
            return None, (caret[0] if caret else None)
        return round((caret[0] - ink[-1] - 1) / self.scale, 2), caret[0]


def mono(s, renderer="default"):
    """The measured width of `s` in the field's face, on the renderer."""
    return measuring_painter_for(T, renderer).text_width(s, T.size_small, face=T.font_mono) if s else 0.0


def same_column(a, b, scale):
    return a is not None and b is not None and abs(a - b) <= round(scale)


# 231: the keycap's caret at End --------------------------------------------------
def keycap_end():
    if wx.GraphicsRenderer.GetDirect2DRenderer() is None:
        check("Direct2D is available on this machine", False)
    text = "ab" + KEYCAP
    # the old incremental model's End width: every piece of the keycap
    # measured apart, the lone VS16 and U+20E3 near zero
    for renderer in RENDERERS:
        for scale in SCALES:
            tag = f"[{renderer} x{scale:g}]"
            stale = mono("ab", renderer) + mono("1", renderer) \
                + mono("\ufe0f", renderer) + mono("\u20e3", renderer)
            once = Scene(text, renderer=renderer, scale=scale)
            once.focus()
            once.key("end")
            _gap, want_column = once.gap()
            widths = once.field._prefix_widths(T, renderer)
            typed = Scene("", renderer=renderer, scale=scale)
            typed.focus()
            typed.type(text)
            _gap, got_column = typed.gap()
            field = typed.field
            model_column = FX + 2.0 + widths[len(text)] - field._scroll_x
            check(f"{tag} 231 keycap: typed one code point at a time, the caret at End is on the column "
                  f"the same text set at once puts it (within 1 logical px)",
                  field.text == text and field.caret == len(text)
                  and same_column(got_column, want_column, scale),
                  (esc(text), got_column, want_column))
            check(f"{tag} 231 keycap: ... and the caret sits on the cluster's measured end",
                  got_column is not None and abs((got_column + 0.5) / scale - model_column) <= 1.0,
                  (got_column, round(model_column, 2)))
            # the old incremental model measured the keycap's pieces apart —
            # on Direct2D the lone VS16 and U+20E3 came out far wider than
            # the whole keycap glyph (12.10 vs 6.05 px) and the caret sat
            # 6 px past the text's end, inside the glyph's ink
            keycap_width = widths[len(text)] - widths[2]
            whole = mono("1\ufe0f\u20e3", renderer)
            check(f"{tag} 231 keycap: ... and the keycap is one cluster, measured whole — not its "
                  f"pieces apart",
                  abs(keycap_width - whole) <= 0.05,
                  (round(keycap_width, 2), round(whole, 2)))
            check(f"{tag} 231 keycap: ... and where the pieces measure far from the whole, the caret "
                  f"is not at the stale cluster-pieces column",
                  abs(stale - mono("ab", renderer) - whole) <= 1.0
                  or (got_column is not None
                      and abs((got_column + 0.5) / scale - (FX + 2.0 + stale)) > 1.0),
                  (got_column, round(FX + 2.0 + stale, 2), round(whole, 2)))


# 231: consecutive flags are two clusters -----------------------------------------
def consecutive_flags():
    for renderer in RENDERERS:
        tag = f"[{renderer}]"
        text = "ab" + ES + FR
        ends, i = [0], 0
        while i < len(text):
            i = _cluster_end(text, i)
            ends.append(i)
        check(f"{tag} 231 flags: the cluster boundaries of \"ab\" + ES + FR are 0, 1, 2, 4, 6 — each "
              f"flag its own cluster (2, 4 and 4, 6), not one merged 2-6 cluster",
              ends == [0, 1, 2, 4, 6], ends)

        scene = Scene(text, renderer=renderer)
        scene.focus()
        scene.key("home")
        scene.key("right")
        at1 = scene.field.caret
        scene.key("right")
        at2 = scene.field.caret
        scene.key("right")
        at3 = scene.field.caret
        scene.key("left")
        back = scene.field.caret
        check(f"{tag} 231 flags: from Home, Right steps over a to 1, over b to 2 — the ES flag's "
              f"start — over the whole flag to 4, the stop between the flags, and Left back to 2",
              (at1, at2, at3, back) == (1, 2, 4, 2), (at1, at2, at3, back))

        scene = Scene(text, renderer=renderer)
        scene.focus()
        scene.key("end")
        scene.key("backspace")
        check(f"{tag} 231 flags: Backspace at End removes the whole FR flag and lands between the flags",
              (scene.field.text, scene.field.caret) == ("ab" + ES, 4),
              (esc(scene.field.text), scene.field.caret))

        scene = Scene(text, renderer=renderer)
        scene.focus()
        scene.key("home")
        scene.key("right")
        scene.key("right")  # caret on 2: the start of the ES flag
        scene.key("delete")
        check(f"{tag} 231 flags: Delete at 2 removes the whole ES flag, the FR flag stays",
              (scene.field.text, scene.field.caret) == ("ab" + FR, 2),
              (esc(scene.field.text), scene.field.caret))

        scene = Scene(text, renderer=renderer)
        scene.focus()
        widths = scene.field._prefix_widths(T, renderer)
        start = FX + 2.0 - scene.field._scroll_x
        x = start + widths[4] + 0.75 * (widths[6] - widths[4])
        scene.click(x)
        check(f"{tag} 231 flags: a click at 75 % of the FR flag's width lands on 4 or 6, never inside "
              f"the flag", scene.field.caret in (4, 6), scene.field.caret)

        scene = Scene(text, renderer=renderer)
        scene.focus()
        scene.key("home")
        scene.key("right")
        scene.key("right")
        scene.key("right", "shift")
        selection = scene.field.selection
        scene.ctrl("c")
        check(f"{tag} 231 flags: Shift+Right from 2 selects the whole ES flag and Ctrl+C copies it",
              selection == (2, 4) and scene.clip.text == ES, (selection, esc(scene.clip.text)))

        scene = Scene(text, renderer=renderer)
        scene.focus()
        scene.down(start + widths[2])
        pressed = scene.field.caret
        end_x = start + widths[4] + 0.75 * (widths[6] - widths[4])
        scene.mouse("move", end_x)
        scene.mouse("up", end_x)
        scene.ctrl("c")
        check(f"{tag} 231 flags: a drag from 2 into the FR flag selects (2, 6) and Ctrl+C copies "
              f"ES + FR whole",
              pressed == 2 and scene.field.selection == (2, 6)
              and scene.clip.text == ES + FR,
              (pressed, scene.field.selection, esc(scene.clip.text)))


# 231: Mongolian is shaped ---------------------------------------------------------
def mongolian():
    check("231 Mongolian: U+1800-U+18AF is in _SHAPED_RANGES (the ends are shaped, U+18B0 is not)",
          _is_shaped(0x1800) and _is_shaped(0x1820) and _is_shaped(0x18AF)
          and not _is_shaped(0x18B0) and _script_of(0x1820) is not None,
          [_is_shaped(c) for c in (0x1800, 0x1820, 0x18AF, 0x18B0)])

    text = "ab" + MONG
    for renderer in RENDERERS:
        tag = f"[{renderer}]"
        scene = Scene(text, renderer=renderer)
        scene.focus()
        scene.key("end")
        gap, _column = scene.gap()
        check(f"{tag} 231 Mongolian: \"ab\" + a Mongolian word set at once, the caret at End within "
              f"{TOLERANCE:g} px of the ink — the run path measures it, not per-character sums",
              scene.field.caret == len(text) and gap is not None and abs(gap) <= TOLERANCE,
              (scene.field.caret, gap))
        typed = Scene("", renderer=renderer)
        typed.focus()
        typed.type(text)
        _gap, got = typed.gap()
        _g2, want = scene.gap()
        check(f"{tag} 231 Mongolian: typed one code point at a time, the caret at End is on the column "
              f"the same text set at once puts it (within 1 logical px)",
              same_column(got, want, 1.0), (got, want))

        long_text = ("ok " + MONG + " ") * 120  # 1080 code points, one run per word
        scene = Scene(long_text, renderer=renderer)
        scene.focus()
        scene.key("home")
        scene.render()
        with counting_widths() as counter:
            scene.type("y")
            scene.render()
        check(f"{tag} 231 Mongolian: a {len(long_text)}-character text of Mongolian words, one "
              f"keystroke at Home with the paint after it calls text_width at most 4 times — the run "
              f"prefixes are cached, the edit stays cheap",
              scene.field.text == "y" + long_text and counter["calls"] <= 4, counter["calls"])


# 231: a keystroke at Home on a 10k text stays cheap --------------------------------
KINDS = (("Latin", "abcdefghij" * 1000),
         ("CJK", ("\u65e5\u672c\u8a9e\u4e2d\u6587\u5b57" * 1670)[:10000]),
         ("emoji mix", ("ab\U0001F44D\U0001F3FD\u2764\ufe0f " * 1430)[:10000]))


def home_keystroke_cost():
    for renderer in RENDERERS:
        for label, text in KINDS:
            scene = Scene(text, renderer=renderer)
            field = scene.field
            scene.focus()
            scene.key("home")
            scene.render()
            with counting_widths() as counter:
                scene.type("y")
                scene.render()
            check(f"[{renderer}] 231 cost: one keystroke at Home of a 10,000-character {label} text, "
                  f"with the paint after it, calls text_width at most 4 times (item 157's budget)",
                  field.text == "y" + text and counter["calls"] <= 4,
                  (counter["calls"], len(field.text)))


# 231: a press in the left padding, then a motion at the same point ----------------
def padding_press_same_motion():
    # the field is 122 px wide and holds 60 digits: after End the scroll's
    # phase leaves a boundary within a few px left of it — the phase where a
    # press (clamped inside the area) and a drag move (free) map the same
    # padding point to different boundaries, which is what made the old code
    # select one character and scroll
    w = 122
    for renderer in RENDERERS:
        tag = f"[{renderer}]"
        scene = Scene("0123456789" * 6, w=w, renderer=renderer)
        field = scene.field
        scene.focus()
        scene.key("end")
        widths = field._prefix_widths(T, renderer)
        scroll = field._scroll_x
        # the precondition: the press at FX+1 and a free mapping of the same
        # point differ — otherwise the scenario pins nothing
        d = FX + 1.0 - (FX + 2.0 - scroll)
        lo = bisect.bisect_left(widths, scroll)
        j = bisect.bisect_left(widths, d)
        if j > 0 and abs(widths[j - 1] - d) <= abs(widths[j] - d):
            j -= 1
        scene.down(FX + 1.0)
        pressed = field.caret
        before = (field.caret, tuple(field.selection), field._scroll_x)
        scene.mouse("move", FX + 1.0)
        scene.mouse("move", FX + 1.0)
        after = (field.caret, tuple(field.selection), field._scroll_x)
        check(f"{tag} 231 padding: the scenario is the one where the press and a drag move map FX+1 "
              f"differently (the pre-fix bug's phase)",
              pressed == lo and j != lo, (pressed, lo, j, round(scroll, 2)))
        check(f"{tag} 231 padding: a press in the 2 px left padding of a scrolled field followed by "
              f"motions at the same point selects no character and scrolls nothing",
              after == before and after[1][0] == after[1][1], (before, after))
        # a motion past the press point still starts the drag from it
        scene.mouse("move", FX + 30.0)
        selection = tuple(field.selection)
        check(f"{tag} 231 padding: a motion past the press point still extends from the press",
              selection[0] == pressed and selection[1] != pressed, (pressed, selection))


# 231: masked fields 35-40 px wide draw their dots ---------------------------------
def narrow_masked_dots():
    def dot_columns(scene, lo, hi):
        img = scene.render().ConvertToImage()
        count = 0
        for px in range(int(lo), int(hi)):
            if any(abs(img.GetRed(px, py) - T.text[0]) <= 48
                   and abs(img.GetGreen(px, py) - T.text[1]) <= 48
                   and abs(img.GetBlue(px, py) - T.text[2]) <= 48
                   for py in range(FY + 1, FY + FH - 1)):
                count += 1
        return count

    for w in (35, 36, 37, 38, 39, 40):
        scene = Scene("secret", masked=True, w=w)
        field = scene.field
        check(f"231 masked {w} px: the caption yields — the text area holds less than one dot's width, "
              f"so no caption is drawn and every press is a text press",
              not field._caption_has_room(T), field._caption_has_room(T))
        scene.focus()
        scene.key("end")
        columns = dot_columns(scene, FX + 2.0, FX + w - 2.0)
        check(f"231 masked {w} px: the field draws its dots (dot ink columns inside its rect)",
              columns >= 4, columns)
        for x in (FX + 1.0, FX + w / 2.0, FX + w - 2.0):
            scene.click(x)
        check(f"231 masked {w} px: presses across the rect never reveal the secret",
              field.revealed is False, field.revealed)
        scene.key("end")
        scene.type("x")
        check(f"231 masked {w} px: the field still takes typing",
              field.text == "secretx" and field.revealed is False, (field.text, field.revealed))

    # the rule's other side: 41 px holds one dot's width — the caption stays
    scene = Scene("secret", masked=True, w=41)
    check("231 masked 41 px: the text area holds one dot's width, so the caption is kept",
          scene.field._caption_has_room(T), scene.field._caption_has_room(T))
    scene = Scene("secret", masked=True, w=30)
    check("231 masked 30 px: unchanged — no caption, the dots draw",
          not scene.field._caption_has_room(T)
          and dot_columns(scene, FX + 2.0, FX + 28.0) >= 4,
          scene.field._caption_has_room(T))


# 231: the stale cache comment ------------------------------------------------------
def stale_comment():
    source = (ROOT / "src" / "wxhud" / "textfield.py").read_text(encoding="utf-8")
    check("231 comment: the stale cache comment (which still listed \"advances\") is gone",
          "advances" not in source, "advances still in the source")
    check("231 comment: the cache comment names the model it holds (clusters, runs, widths, bounds)",
          "clusters, runs, widths" in source and "bounds" in source, "the cache comment")


attempt("231 keycap the caret at End", keycap_end)
attempt("231 consecutive flags", consecutive_flags)
attempt("231 Mongolian shaped", mongolian)
attempt("231 Home keystroke cost", home_keystroke_cost)
attempt("231 padding press and same-point motion", padding_press_same_motion)
attempt("231 narrow masked dots", narrow_masked_dots)
attempt("231 stale comment", stale_comment)

print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
