r"""Acceptance tests for the fourth review of wxhud plan 2 task 2, the text
field's cluster width model (review items 226-230): the caret must line up
with the drawn ink for typed, pasted and deleted text as it does for text
set at once, edits before a shaped script must stay cheap, the caret must
never sit inside an emoji cluster, and a scrolled field must never draw a
cluster's lone tail.

Written by the reviewer before the fix: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong). No window or frame is created or shown and
no clipboard is touched: every field sits on a bare Surface with a fake
clipboard. Every width is measured with the renderer's measuring painter,
never assumed; the cost checks count Painter.text_width calls, never time
(a wx.GraphicsContext.GetPartialTextExtents call counts one per character:
wx measures its prefixes one by one on both renderers, and on GDI+ it gives
0 for an emoji's first width, so it is no shortcut).

Renderers and scales without a window, as test_review_p2t2c.py does: the
surface's `renderer` is set to "default" (GDI+) or "direct2d" (the tree
measures with it), the surface is laid out at its physical size / scale,
every pointer position is a whole physical pixel divided by the scale, and
the surface is painted the way SurfaceWindow paints it: a bitmap of the
physical size, a graphics context of that renderer, scaled by the scale.

What is observed: the text, the caret and the selection through the field's
public `text`, `caret` and `selection`; copies through the fake clipboard;
the caret's columns in the pixels (the columns, in physical pixels, where at
least 6 x scale rows change when only the field's `focused` flag is
cleared); the ink's right edge in the pixels (the last column where a pixel
of the unfocused paint is brighter than the field's background by more than
90 in R+G+B); the drawn strings through the recorded Painter.text calls.
"Within 3 px of the ink" is item 159's tolerance: (first caret column - last
ink column - 1) / scale lies in [-3, 3].

Clusters used: thumbs up + medium skin tone (2 code points), red heart +
VS16 (2), the ZWJ family man-woman-girl-boy (7), keycap one (3).

Rules these checks pin, all on both renderers and at scales 1.0 and 1.5
unless said otherwise:
- 226. Typed, pasted and deleted text keeps the width model of text set at
  once. "ab" + two hearts, "ab" + the thumbs up with its skin tone and "ab"
  + the family typed one code point at a time put the caret at End within
  3 px of the ink, on the column (within 1 logical px) where the same text
  set at once puts it. A VS16 pasted after a heart, a skin tone pasted after
  a thumbs up and a ZWJ + woman pasted after a man do the same. Backspace at
  End of "ab" + thumbs up with skin tone, of "ab" + two hearts and of "ab" +
  the family puts the caret within 3 px of the ink, on the column where the
  resulting text set at once puts it.
- 227. An edit before a shaped script stays cheap (item 157's bound): on a
  10,000-character Latin text with one Hebrew word near its start, setting
  it with the paint after it calls text_width at most (distinct characters
  + 4) times, and one keystroke at Home and one mid-text, each with the
  paint after it, at most 4 times; on a long Thai text (starting with a
  Latin word, a Latin word in its middle), one keystroke at Home and one in
  the middle Latin word, with the paint after it, at most 4 times each.
  Both renderers.
- 228. The caret never sits inside an emoji cluster, in "ab" + cluster +
  "cd" for the thumbs up with skin tone, the heart with VS16 and the
  keycap: clicks at 55, 75 and 95 % of the cluster's measured width put the
  caret on 2 or on the cluster's end, never between, and a typed X then
  leaves the cluster whole; from 2 Right goes to the cluster's end and Left
  from there back to 2; Backspace at the cluster's end and Delete at 2
  remove the whole cluster; a drag from 2 to 75 % into the cluster then
  Ctrl+C copies the whole cluster; Shift+Right from 2 selects the whole
  cluster and Ctrl+C copies it.
- 229. A scrolled field never draws a cluster's lone tail: in a 60 px field
  holding ten digits + a cluster (thumbs up with skin tone, heart with VS16,
  the family), a letter and a space typed at a time at End (from the
  cluster, and again from the cluster + "x", so the scroll passes every
  letter phase) scroll the cluster out on the left; after every keystroke
  every recorded text call of the field draws a slice of the text that
  starts and ends on cluster boundaries, and after each space, with the
  caret moved before it (Left: the scroll stays), the caret is within 3 px
  of the ink's right edge (at End the field's clip would hide a shifted
  text). The same at End of ten digits + the cluster + ten letters + a space
  over 8 field widths 60 + k/8 of a digit's width, then Left. A premise
  check makes sure at least one step has the cluster's end less than one
  letter left of the text area's left edge.
- 230. A shaped-script mark after an unshaped character adds no width
  entry: "a" + Arabic fatha + "b", "xy" + Thai mai han-akat + "z", "ab" +
  Hebrew sheva + "cd" and "q" + ZWJ + Thai ko kai + "r" set at once put the
  caret at End within 3 px of the ink.
- Regressions that must stay green: a short mixed text (Latin, an emoji
  with a skin tone, CJK, combining marks, the family) set at once puts the
  caret at End of each of its prefixes that ends on a visible cluster within
  3 px of the ink; item 157's Latin bounds (10,000 characters: a keystroke
  at Home or mid-text at most 4 calls, set_text at most distinct + 4); item
  194's drag past the right edge of 100 digits reaches the end, extending
  from the press, with the caret drawn inside the field; item 225: a masked
  field 30-34 px wide reveals on no press and still takes typing, a click on
  a 120 px masked field's SHOW caption reveals it, and a hidden "ab" +
  thumbs up with skin tone puts the caret at End on four dots' width.

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t2d.py
"""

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

app = ensure_app()
TextField = getattr(wxhud, "TextField", None)

RENDERERS = ("default", "direct2d")
SCALES = (1.0, 1.5)
FX, FY, FW, FH = 20, 10, 120, int(T.row_h)
MID_Y = FY + FH / 2
SURFACE_W, SURFACE_H = 260, 80
TOLERANCE = 3.0  # item 159: the caret within 3 logical px of the ink
DOT = "\u2022"

THUMB = "\U0001F44D\U0001F3FD"  # thumbs up + medium skin tone
HEART = "\u2764\ufe0f"  # red heart + VS16
FAMILY = "\U0001F468\u200d\U0001F469\u200d\U0001F467\u200d\U0001F466"  # man, woman, girl, boy
KEYCAP = "1\ufe0f\u20e3"  # keycap one
WAVE = "\U0001F44B\U0001F3FD"  # waving hand + medium skin tone
FAMILY3 = "\U0001F468\u200d\U0001F469\u200d\U0001F467"  # man, woman, girl


def esc(s):
    return s.encode("unicode_escape").decode("ascii")


def blend(colour, alpha, under=T.background):
    return tuple(round(colour[i] * alpha + under[i] * (1 - alpha)) for i in range(3))


FIELD_BG = blend(T.cyan, 0.05)
INK_FLOOR = sum(FIELD_BG) + 90


def mono(s, renderer="default"):
    """The measured width of `s` in the field's face, on the renderer."""
    return measuring_painter_for(T, renderer).text_width(s, T.size_small, face=T.font_mono) if s else 0.0


def bounds_of(clusters):
    """The cluster boundaries of "".join(clusters): 0, the running lengths."""
    out = [0]
    for cluster in clusters:
        out.append(out[-1] + len(cluster))
    return out


# -- scenes ----------------------------------------------------------------------------------------------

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
def recording_text():
    """Record every Painter.text call as a dict."""
    calls = []
    original = painter_module.Painter.text

    def text(self, x, y, s, size, color, weight=400, align="l", face=None):
        calls.append({"x": x, "y": y, "s": s, "size": size, "weight": weight, "align": align, "face": face})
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
    """Count every Painter.text_width call, on any painter, and, for every
    wx.GraphicsContext.GetPartialTextExtents call, one per character: wx
    measures that call's prefixes one by one on both renderers (the review's
    probe: 10,000 Thai characters take about a minute), so it is no cheaper
    than measuring each prefix."""
    counter = {"calls": 0}
    original = painter_module.Painter.text_width
    # the class's own descriptor, put back as it was: an unbound method put
    # back in its place would no longer bind to the instances
    descriptor = wx.GraphicsContext.__dict__["GetPartialTextExtents"]
    original_partial = wx.GraphicsContext.GetPartialTextExtents

    def text_width(self, s, size, weight=400, face=None):
        counter["calls"] += 1
        if face is None:
            return original(self, s, size, weight)
        return original(self, s, size, weight, face=face)

    def partial(self, text):
        counter["calls"] += len(text)
        return original_partial(self, text)

    painter_module.Painter.text_width = text_width
    wx.GraphicsContext.GetPartialTextExtents = partial
    try:
        yield counter
    finally:
        painter_module.Painter.text_width = original
        wx.GraphicsContext.GetPartialTextExtents = descriptor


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
        self.surface.renderer = renderer  # what SurfaceWindow sets: the tree measures with it
        self.surface.resize(round(SURFACE_W * scale) / scale, round(SURFACE_H * scale) / scale)

    # input, on the physical pixel grid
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

    def keys(self, key, times, *mods):
        for _ in range(times):
            press(self.surface, key, *mods)

    def type(self, text):
        """One char event per code point."""
        for char in text:
            self.surface.dispatch_key(KeyEvent("char", char=char))

    def ctrl(self, char):
        self.surface.dispatch_key(KeyEvent("char", frozenset({"ctrl"}), char))

    # what is drawn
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
            painter.release()  # no context may outlive the paint
            del gc
            dc.SelectObject(wx.NullBitmap)
        return bitmap

    def drawn(self):
        """The field's recorded text calls (the caption left out)."""
        with recording_text() as calls:
            self.render()
        return [call for call in calls if call["s"] not in ("SHOW", "HIDE") and FY <= call["y"] <= FY + FH]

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


def unscrolled_start():
    """Where an unscrolled field's text starts: its leftmost drawn call."""
    scene = Scene("...")
    calls = sorted(scene.drawn(), key=lambda call: call["x"])
    if not calls:
        raise RuntimeError("the field's text is not drawn")
    return calls[0]["x"]


START = unscrolled_start()
INSET = START - FX  # the text's inset inside the field, on each side


def configs():
    for renderer in RENDERERS:
        for scale in SCALES:
            yield renderer, scale, f"[{renderer} x{scale:g}]"


def near_ink(gap):
    return gap is not None and abs(gap) <= TOLERANCE


def set_at_once_column(text, renderer, scale, w=FW):
    """The caret's first column at End of `text` set at construction."""
    scene = Scene(text, w=w, renderer=renderer, scale=scale)
    scene.focus()
    scene.key("end")
    return scene.gap()


def same_column(a, b, scale):
    return a is not None and b is not None and abs(a - b) <= round(scale)


# 226. Typed, pasted and deleted text keeps the width model -------------------------------------------------
TYPED = (("\"ab\" + two hearts with VS16", "ab" + HEART + HEART),
         ("\"ab\" + thumbs up with a skin tone", "ab" + THUMB),
         ("\"ab\" + the ZWJ family", "ab" + FAMILY))
PASTED = (("a VS16 pasted after \"ab\" + a heart", "ab\u2764", "\ufe0f"),
          ("a skin tone pasted after \"ab\" + a thumbs up", "ab\U0001F44D", "\U0001F3FD"),
          ("a ZWJ + woman pasted after \"ab\" + a man", "ab\U0001F468", "\u200d\U0001F469"))
DELETED = (("\"ab\" + thumbs up with a skin tone", "ab" + THUMB),
           ("\"ab\" + two hearts with VS16", "ab" + HEART + HEART),
           ("\"ab\" + the ZWJ family", "ab" + FAMILY))


def incremental_edits():
    if wx.GraphicsRenderer.GetDirect2DRenderer() is None:
        check("Direct2D is available on this machine", False)
    for renderer, scale, tag in configs():
        bad_ink, bad_column = [], []
        for label, text in TYPED:
            scene = Scene("", renderer=renderer, scale=scale)
            scene.focus()
            scene.type(text)
            gap, column = scene.gap()
            want_gap, want_column = set_at_once_column(text, renderer, scale)
            if scene.field.text != text or not near_ink(gap):
                bad_ink.append((label, esc(scene.field.text), "caret - ink", gap))
            if not same_column(column, want_column, scale):
                bad_column.append((label, "typed column", column, "set at once", want_column, want_gap))
        check(f"{tag} 226: typed one code point at a time (\"ab\" + two hearts, + thumbs up with skin tone, "
              f"+ the family): the caret at End within {TOLERANCE:g} px of the ink", not bad_ink, bad_ink)
        check(f"{tag} 226: ... and on the column where the same text set at once puts it (within 1 logical px)",
              not bad_column, bad_column)

        bad_ink, bad_column = [], []
        for label, base, tail in PASTED:
            scene = Scene(base, renderer=renderer, scale=scale, clip=tail)
            scene.focus()
            scene.key("end")
            scene.ctrl("v")
            gap, column = scene.gap()
            want_gap, want_column = set_at_once_column(base + tail, renderer, scale)
            if scene.field.text != base + tail or not near_ink(gap):
                bad_ink.append((label, esc(scene.field.text), "caret - ink", gap))
            if not same_column(column, want_column, scale):
                bad_column.append((label, "pasted column", column, "set at once", want_column, want_gap))
        check(f"{tag} 226: a cluster's tail pasted right after its base (VS16, skin tone, ZWJ + woman): the "
              f"caret at End within {TOLERANCE:g} px of the ink", not bad_ink, bad_ink)
        check(f"{tag} 226: ... and on the column where the same text set at once puts it (within 1 logical px)",
              not bad_column, bad_column)

        bad_ink, bad_column = [], []
        for label, text in DELETED:
            scene = Scene(text, renderer=renderer, scale=scale)
            scene.focus()
            scene.key("end")
            scene.key("backspace")
            after = scene.field.text
            gap, column = scene.gap()
            want_gap, want_column = set_at_once_column(after, renderer, scale)
            if len(after) >= len(text) or not near_ink(gap):
                bad_ink.append((label, "left", esc(after), "caret - ink", gap))
            if not same_column(column, want_column, scale):
                bad_column.append((label, "left", esc(after), "column", column, "set at once", want_column,
                                   want_gap))
        check(f"{tag} 226: Backspace at End (\"ab\" + thumbs up with skin tone, + two hearts, + the family): "
              f"the caret at End within {TOLERANCE:g} px of the ink", not bad_ink, bad_ink)
        check(f"{tag} 226: ... and on the column where the resulting text set at once puts it (within 1 "
              f"logical px)", not bad_column, bad_column)


attempt("226: typed, pasted and deleted text", incremental_edits)


# 227. Edits before a shaped script stay cheap ---------------------------------------------------------------
KEYSTROKE_CALLS = 4  # item 157
HEBREW_TEXT = ("hello\u05e9\u05dc\u05d5\u05dd" + "x" * 10000)[:10000]  # one Hebrew word at 5
THAI_WORD = "\u0e20\u0e32\u0e29\u0e32\u0e44\u0e17\u0e22"  # seven code points, none of them a mark
THAI_MARKED = "\u0e2a\u0e27\u0e31\u0e2a\u0e14\u0e35"  # with combining vowels and tone marks
THAI_HEAD = "ok " + (THAI_WORD + " ") * 60  # 483 code points, one per cluster
THAI_TEXT = THAI_HEAD + "mid " + (THAI_MARKED + " ") * 70  # 977 code points
THAI_MID = len(THAI_HEAD) + 1  # between "m" and "id"


def keystroke_cost(scene, char):
    with counting_widths() as counter:
        scene.type(char)
        scene.render()
    return counter["calls"]


def shaped_costs():
    for renderer in RENDERERS:
        tag = f"[{renderer}]"
        # the Hebrew word near the start of 10,000 Latin characters
        with counting_widths() as counter:
            scene = Scene(HEBREW_TEXT, renderer=renderer)
            scene.focus()
            scene.render()
        limit = len(set(HEBREW_TEXT)) + KEYSTROKE_CALLS
        check(f"{tag} 227: a 10,000-character Latin text with one Hebrew word at 5, set with the paint after "
              f"it, calls text_width at most (distinct characters + {KEYSTROKE_CALLS}) = {limit} times",
              counter["calls"] <= limit, counter["calls"])
        field = scene.field
        scene.key("home")
        scene.render()
        calls = keystroke_cost(scene, "y")
        check(f"{tag} 227: ... one keystroke at Home, with the paint after it, calls text_width at most "
              f"{KEYSTROKE_CALLS} times", field.text == "y" + HEBREW_TEXT and calls <= KEYSTROKE_CALLS,
              (calls, len(field.text)))
        scene.keys("right", 4999)  # mid-text: after "y" and 4,999 characters
        scene.render()
        calls = keystroke_cost(scene, "z")
        check(f"{tag} 227: ... one keystroke mid-text, with the paint after it, calls text_width at most "
              f"{KEYSTROKE_CALLS} times", field.text[5000] == "z" and len(field.text) == 10002
              and calls <= KEYSTROKE_CALLS, (calls, field.caret))

        # a long Thai text: Latin at its start and in its middle
        scene = Scene(THAI_TEXT, renderer=renderer)
        field = scene.field
        scene.focus()
        scene.key("home")
        scene.render()
        calls = keystroke_cost(scene, "y")
        check(f"{tag} 227: a {len(THAI_TEXT)}-character Thai text starting with \"ok \": one keystroke at "
              f"Home, with the paint after it, calls text_width at most {KEYSTROKE_CALLS} times",
              field.text == "y" + THAI_TEXT and calls <= KEYSTROKE_CALLS, (calls, len(field.text)))
        scene.keys("right", THAI_MID)  # after "y": between the "m" and the "id" of "mid"
        scene.render()
        calls = keystroke_cost(scene, "z")
        want = "y" + THAI_TEXT[:THAI_MID] + "z" + THAI_TEXT[THAI_MID:]
        check(f"{tag} 227: ... one keystroke inside the Latin word in its middle, with the paint after it, "
              f"calls text_width at most {KEYSTROKE_CALLS} times", field.text == want and calls <= KEYSTROKE_CALLS,
              (calls, field.caret, field.text == want))


attempt("227: edits before a shaped script", shaped_costs)


# 228. The caret never sits inside an emoji cluster ----------------------------------------------------------
INSIDE = (("thumbs up with a skin tone", THUMB), ("red heart with VS16", HEART), ("keycap one", KEYCAP))


def cluster_stops():
    for renderer, scale, tag in configs():
        bad = {name: [] for name in ("click", "typed", "arrows", "backspace", "delete", "drag", "shift")}
        for label, cluster in INSIDE:
            text = "ab" + cluster + "cd"
            end = 2 + len(cluster)
            left = mono("ab", renderer)
            width = mono(cluster, renderer)
            whole = (text[:2] + "X" + text[2:], text[:end] + "X" + text[end:])
            for frac in (0.55, 0.75, 0.95):
                scene = Scene(text, renderer=renderer, scale=scale)
                scene.focus()
                scene.click(START + left + frac * width)
                caret = scene.field.caret
                if caret not in (2, end) or scene.field.selection != (caret, caret):
                    bad["click"].append((label, frac, "caret", caret, "selection", scene.field.selection))
                scene.type("X")
                if scene.field.text not in whole:
                    bad["typed"].append((label, frac, esc(scene.field.text)))

            scene = Scene(text, renderer=renderer, scale=scale)
            scene.focus()
            scene.key("home")
            scene.keys("right", 2)
            at = scene.field.caret
            scene.key("right")
            right = scene.field.caret
            scene.key("left")
            back = scene.field.caret
            if (at, right, back) != (2, end, 2):
                bad["arrows"].append((label, "Home, Right x2", at, "Right", right, "Left", back, "want", (2, end, 2)))

            scene = Scene(text, renderer=renderer, scale=scale)
            scene.focus()
            scene.key("end")
            scene.keys("left", 2)  # before "cd": the cluster's end
            at = scene.field.caret
            scene.key("backspace")
            if at != end or (scene.field.text, scene.field.caret) != ("abcd", 2):
                bad["backspace"].append((label, "caret before", at, "text", esc(scene.field.text),
                                         "caret", scene.field.caret))

            scene = Scene(text, renderer=renderer, scale=scale)
            scene.focus()
            scene.key("home")
            scene.keys("right", 2)
            at = scene.field.caret
            scene.key("delete")
            if at != 2 or (scene.field.text, scene.field.caret) != ("abcd", 2):
                bad["delete"].append((label, "caret before", at, "text", esc(scene.field.text),
                                      "caret", scene.field.caret))

            scene = Scene(text, renderer=renderer, scale=scale)
            scene.focus()
            scene.down(START + left)
            pressed = scene.field.caret
            x = START + left + 0.75 * width
            scene.mouse("move", x)
            scene.mouse("up", x)
            selection = scene.field.selection
            scene.ctrl("c")
            if pressed != 2 or selection != (2, end) or scene.clip.text != cluster:
                bad["drag"].append((label, "pressed", pressed, "selection", selection, "copied", esc(scene.clip.text)))

            scene = Scene(text, renderer=renderer, scale=scale)
            scene.focus()
            scene.key("home")
            scene.keys("right", 2)
            scene.key("right", "shift")
            selection = scene.field.selection
            scene.ctrl("c")
            if selection != (2, end) or scene.clip.text != cluster:
                bad["shift"].append((label, "selection", selection, "copied", esc(scene.clip.text)))
        clusters = "thumbs up with skin tone, heart with VS16, keycap"
        check(f"{tag} 228: clicks at 55/75/95 % of the cluster's measured width in \"ab\" + cluster + \"cd\" put "
              f"the caret on 2 or on the cluster's end, never inside it ({clusters})", not bad["click"],
              bad["click"][:4])
        check(f"{tag} 228: ... and a typed X then leaves the cluster whole", not bad["typed"], bad["typed"][:4])
        check(f"{tag} 228: from 2 Right goes to the cluster's end and Left from there back to 2 ({clusters})",
              not bad["arrows"], bad["arrows"])
        check(f"{tag} 228: Backspace at the cluster's end removes the whole cluster ({clusters})",
              not bad["backspace"], bad["backspace"])
        check(f"{tag} 228: Delete at 2 removes the whole cluster ({clusters})", not bad["delete"], bad["delete"])
        check(f"{tag} 228: a drag from 2 to 75 % into the cluster selects it whole and Ctrl+C copies it whole "
              f"({clusters})", not bad["drag"], bad["drag"])
        check(f"{tag} 228: Shift+Right from 2 selects the whole cluster and Ctrl+C copies it ({clusters})",
              not bad["shift"], bad["shift"])


attempt("228: the caret never sits inside a cluster", cluster_stops)


# 229. A scrolled field never draws a cluster's lone tail ------------------------------------------------------
NARROW = 60
DIGITS10 = "0123456789"
PAIRS = "abcdefgh"  # typed as letter, space, letter, space, ...
OUT = (("thumbs up with a skin tone", THUMB), ("red heart with VS16", HEART), ("the ZWJ family", FAMILY))


def slices_on_boundaries(scene, clusters):
    """The recorded field calls that draw no slice of the text starting
    and ending on cluster boundaries."""
    text = "".join(clusters)
    bounds = set(bounds_of(clusters))
    wrong = []
    for call in scene.drawn():
        s = call["s"]
        spots = [at for at in range(len(text) - len(s) + 1) if text.startswith(s, at)]
        if not any(at in bounds and at + len(s) in bounds for at in spots):
            wrong.append((esc(s[:3]), "at", spots[:2]))
    return wrong


def just_out(clusters, cluster_index, w, renderer):
    """Whether, with the caret at End, the cluster's end lies less than the
    next cluster's width left of the text area's left edge (test-side
    widths: the measured clusters added up; the text area: the field less
    the text's inset on each side)."""
    widths = [mono(cluster, renderer) for cluster in clusters]
    scroll = max(0.0, sum(widths) - (w - 2 * INSET))
    end = sum(widths[:cluster_index + 1])
    following = widths[cluster_index + 1] if cluster_index + 1 < len(widths) else 0.0
    return end <= scroll < end + following


def before_the_space(scene):
    """With the caret at End after a trailing space: Left (the scroll stays,
    the caret is inside the area), the caret against the ink's right edge
    (the last letter's), then End again."""
    scene.key("left")
    gap, _column = scene.gap()
    scene.key("end")
    return gap


def scrolled_tails():
    for renderer, scale, tag in configs():
        bad_ink, bad_slice, premise = [], [], []
        for label, cluster in OUT:
            hit = False
            # two starts one letter apart: the scroll then passes every letter phase
            for head in ([], ["x"]):
                clusters = list(DIGITS10) + [cluster] + head
                scene = Scene("".join(clusters), w=NARROW, renderer=renderer, scale=scale)
                scene.focus()
                scene.key("end")
                for letter in PAIRS:
                    for char in (letter, " "):
                        scene.type(char)
                        clusters.append(char)
                        wrong = slices_on_boundaries(scene, clusters)
                        if wrong:
                            bad_slice.append((label, "after typing", esc(scene.field.text[10:]), wrong))
                    hit = hit or just_out(clusters, 10, NARROW, renderer)
                    gap = before_the_space(scene)
                    if not near_ink(gap):
                        bad_ink.append((label, esc(scene.field.text[10:]), "caret - ink", gap))
            premise.append((label, hit))
        check(f"{tag} 229 premise: letters and spaces typed at End of a {NARROW} px field scroll each cluster "
              f"just out on the left at some keystroke", all(hit for _l, hit in premise), premise)
        check(f"{tag} 229: a letter and a space typed at a time at End of a {NARROW} px field with ten digits + a "
              f"cluster (thumbs up with skin tone, heart with VS16, the family): after each pair, with the caret "
              f"moved before the trailing space, the caret within {TOLERANCE:g} px of the ink's right edge",
              not bad_ink, (len(bad_ink), bad_ink[:4]))
        check(f"{tag} 229: ... and after every keystroke every text call of the field draws a slice starting and "
              f"ending on cluster boundaries (no lone tail)", not bad_slice, (len(bad_slice), bad_slice[:4]))

        bad_ink, bad_slice, premise = [], [], []
        digit = mono("0", renderer)
        for label, cluster in OUT:
            clusters = list(DIGITS10) + [cluster] + list("abcdefghij") + [" "]
            hit = False
            for k in range(8):
                w = NARROW + k * digit / 8
                scene = Scene("".join(clusters), w=w, renderer=renderer, scale=scale)
                scene.focus()
                scene.key("end")
                hit = hit or just_out(clusters, 10, w, renderer)
                wrong = slices_on_boundaries(scene, clusters)
                if wrong:
                    bad_slice.append((label, "width", round(w, 2), wrong))
                gap = before_the_space(scene)
                if not near_ink(gap):
                    bad_ink.append((label, "width", round(w, 2), "caret - ink", gap))
            premise.append((label, hit))
        check(f"{tag} 229 premise: End over 8 field widths scrolls each cluster just out on the left for some "
              f"width", all(hit for _l, hit in premise), premise)
        check(f"{tag} 229: End of ten digits + a cluster + ten letters + a space in fields {NARROW} to {NARROW} + "
              f"a digit's width wide, then Left: the caret within {TOLERANCE:g} px of the ink's right edge",
              not bad_ink, (len(bad_ink), bad_ink[:4]))
        check(f"{tag} 229: ... and every text call of the field draws a slice starting and ending on cluster "
              f"boundaries (no lone tail)", not bad_slice, (len(bad_slice), bad_slice[:4]))


attempt("229: scrolled fields", scrolled_tails)


# 230. A shaped mark after an unshaped character --------------------------------------------------------------
MARKED = (("\"a\" + fatha + \"b\"", "a\u064eb"), ("\"xy\" + mai han-akat + \"z\"", "xy\u0e31z"),
          ("\"ab\" + sheva + \"cd\"", "ab\u05b0cd"), ("\"q\" + ZWJ + ko kai + \"r\"", "q\u200d\u0e01r"))


def shaped_marks():
    for renderer, scale, tag in configs():
        bad = []
        for label, text in MARKED:
            scene = Scene(text, renderer=renderer, scale=scale)
            scene.focus()
            scene.key("end")
            gap, _column = scene.gap()
            if scene.field.caret != len(text) or not near_ink(gap):
                bad.append((label, "caret", scene.field.caret, "caret - ink", gap))
        check(f"{tag} 230: a shaped-script mark after an unshaped character (\"a\" + fatha + \"b\", \"xy\" + "
              f"mai han-akat + \"z\", \"ab\" + sheva + \"cd\", \"q\" + ZWJ + ko kai + \"r\"), set at once: the "
              f"caret at End within {TOLERANCE:g} px of the ink", not bad, bad)


attempt("230: shaped marks after unshaped characters", shaped_marks)


# Regressions ---------------------------------------------------------------------------------------------------
MIXED = ["H", "i", " ", WAVE, " ", "\u65e5", "\u672c", " ", "e\u0301", " ", "x\u0303", " ", FAMILY3, " ", "o", "k"]


def set_at_once():
    for renderer, scale, tag in configs():
        bad = []
        total = 0
        for j in range(1, len(MIXED) + 1):
            if MIXED[j - 1] == " ":
                continue  # a space has no ink to compare with
            text = "".join(MIXED[:j])
            gap, _column = set_at_once_column(text, renderer, scale)
            total += 1
            if not near_ink(gap):
                bad.append((esc(text[-4:]), gap))
        check(f"{tag} regression: a mixed text (Latin, waving hand with skin tone, CJK, combining marks, the "
              f"family) set at once puts the caret at End of each of its {total} prefixes ending on a visible "
              f"cluster within {TOLERANCE:g} px of the ink", not bad, bad)


attempt("regression: text set at once", set_at_once)

LATIN = "abcdefghij" * 1000


def latin_cost():
    for renderer in RENDERERS:
        tag = f"[{renderer}]"
        scene = Scene(LATIN, renderer=renderer)
        field = scene.field
        scene.focus()
        scene.key("home")
        scene.render()
        calls = keystroke_cost(scene, "y")
        check(f"{tag} regression (item 157): one keystroke at Home of 10,000 Latin characters, with the paint "
              f"after it, calls text_width at most {KEYSTROKE_CALLS} times",
              field.text == "y" + LATIN and calls <= KEYSTROKE_CALLS, calls)
        scene.keys("right", 4999)
        scene.render()
        calls = keystroke_cost(scene, "z")
        check(f"{tag} regression (item 157): ... one keystroke mid-text at most {KEYSTROKE_CALLS} times",
              field.text[5000] == "z" and calls <= KEYSTROKE_CALLS, (calls, field.caret))
        new = "klmnopqrst" * 1000
        with counting_widths() as counter:
            field.set_text(new)
            scene.render()
        limit = len(set(new)) + KEYSTROKE_CALLS
        check(f"{tag} regression (item 157): set_text of a new 10,000-character text, with the paint after it, "
              f"at most {limit} calls", field.text == new and counter["calls"] <= limit, counter["calls"])


attempt("regression: item 157's Latin bound", latin_cost)

DIGITS = "0123456789" * 10


def drag_past_the_edge():
    for renderer, scale, tag in configs():
        scene = Scene(DIGITS, renderer=renderer, scale=scale)
        field = scene.field
        scene.focus()
        scene.key("home")
        scene.down(START + 36.4)
        pressed = field.caret
        selections = []
        x = START
        for i in range(40):
            x = FX + FW + 30.4 + 5.0 * i
            scene.mouse("move", x)
            selections.append(field.selection)
            if field.caret == len(DIGITS) and i >= 2:
                break
        caret, _ink = scene.look()
        scene.mouse("up", x)
        anchored = all(sel[0] == pressed for sel in selections)
        monotone = all(b[1] >= a[1] for a, b in zip(selections, selections[1:]))
        reached = field.selection == (pressed, len(DIGITS))
        shown = bool(caret) and int(FX * scale) <= caret[0] < int((FX + FW) * scale)
        check(f"{tag} regression (item 194): a drag past the right edge of 100 digits extends from the press, "
              f"never moves back, reaches the end, keeps (press, 100) after the release, and the caret is drawn "
              f"inside the field", 0 < pressed < 10 and anchored and monotone and reached and shown,
              (pressed, selections[:2], selections[-1:], field.selection, caret[:1]))


attempt("regression: item 194's drag past the edge", drag_past_the_edge)


def masked_fields():
    bad = []
    for w in (30, 32, 34):
        scene = Scene("secret", masked=True, w=w)
        field = scene.field
        scene.focus()
        scene.key("end")
        for x in (FX + 1, FX + w / 2, FX + w - 2):
            scene.click(x)
            if field.revealed:
                bad.append((w, "revealed by a press at", x))
        scene.key("end")
        scene.type("x")
        if field.revealed or field.text != "secretx":
            bad.append((w, "after typing", field.text, field.revealed))
    check("regression (item 225): a masked field 30-34 px wide reveals on no press across its rect and still "
          "takes typing", not bad, bad)

    scene = Scene("secret", masked=True)
    field = scene.field
    scene.focus()
    scene.key("end")
    scene.click(START + mono(DOT * 2))
    on_dots = field.revealed
    with recording_text() as calls:
        scene.render()
    found = [call for call in calls if call["s"] == "SHOW"]
    if not found:
        check("regression (item 225): a 120 px masked field draws its SHOW caption", False)
        return
    call = found[0]
    width = measuring_painter_for(T).text_width(call["s"], call["size"], call["weight"])
    left = call["x"] - {"l": 0.0, "c": 0.5, "r": 1.0}.get(call["align"], 0.0) * width
    scene.click(left + width / 2)
    check("regression (item 225): on a 120 px masked field a click on the dots does not reveal and a click on "
          "the SHOW caption does", not on_dots and field.revealed, (on_dots, field.revealed))

    scene = Scene("ab" + THUMB, masked=True)
    scene.focus()
    scene.key("end")
    gap, column = scene.gap()
    want = START + mono(DOT * 4)
    check("regression: a hidden \"ab\" + thumbs up with skin tone puts the caret at End on four dots' measured "
          "width, within 1 px", column is not None and abs(column + 0.5 - want) <= 1.0, (column, round(want, 2)))


attempt("regression: masked fields", masked_fields)


print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
