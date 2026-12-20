r"""Acceptance tests for the third review of wxhud plan 2 task 2, the text
field: a drag past either edge of the text area extends the selection and
scrolls again, while a press still maps only to the boundaries inside the
text area (item 162).

Written by the reviewer before the fix: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong). No window or frame is created or shown and
no clipboard is touched: every field sits on a bare Surface with a fake
clipboard. Every width is measured with the renderer's measuring painter,
never assumed.

Renderers and scales without a window: SurfaceWindow does two things a text
field depends on. It sets `surface.renderer` (the tree measures with it),
and it maps the pointer to logical coordinates as physical / scale, with the
surface laid out at its physical client size / scale. These checks do the
same on a bare Surface: renderer "default" (GDI+) or "direct2d", scale 1.0
or 1.5, every pointer position a whole physical pixel divided by the scale.

Texts: 100 digits; 48 CJK characters (GDI+ and Direct2D measure them
differently); 100 digits masked (drawn as dots). Each field is 120 px wide
at (20, 10).

What is observed: the selection is `field.selection`; the caret's column is
found in the pixels (the columns that change when only the field's
`focused` flag is cleared); the text's origin (where boundary 0 is on
screen) is the caret's column + 0.5 minus the measured width of the text
before the caret, so a scroll shows as the origin moving left. The right
limit of the text area is the rect's right edge, or the caption's left edge
when masked; a caret is drawn inside the text area when its column lies
between the unscrolled text's start and the rect's last column (left of the
caption's box when masked), as test_review_p2t2b.py defines it.

Rules these checks pin:
- A drag past the right edge reaches the text beyond it. At Home, a press
  36.4 px into the text puts the caret on a boundary inside the area with
  no selection and no scroll; then moves to the right limit + 30.4 px,
  + 35.4 px, ... (5 px further out each time; the ".4" makes scale 1.5
  deliver other logical positions than scale 1.0): the first move extends
  the selection from the press to a boundary at least 10 px right of the
  right limit as the text was drawn at the press; after every move the
  caret is drawn inside the text area (the field scrolled to it); the
  selection keeps its anchor, its end never moves back and the scroll
  never shrinks; the scroll and the selection's end keep growing after the
  first move; repeated moves reach the end of the text, and the release
  keeps the selection (press, end).
- A drag past the left edge does the same backwards. At End, a press
  60.4 px into the text, then moves to the text's start - 30.4 px,
  - 35.4 px, ...: the first move extends the selection from the press to a
  boundary at least 10 px left of the text's start as drawn at the press;
  after every move the caret is drawn inside the text area; the selection
  keeps its anchor, its end never moves forward and the scroll never
  grows; the scroll shrinks and the selection's end keeps falling after
  the first move; repeated moves reach boundary 0, and the release keeps
  the selection (press, 0).
- A drag that stays inside the text area behaves as before, at Home and at
  End (scrolled): a press on a boundary 20 % into the area, moves to the
  boundaries nearest 80 % and then 50 % into it, and the release select
  from the pressed boundary to the one under the pointer, and the text
  never scrolls.
- A press still maps only to a boundary inside the text area and never
  scrolls (item 162): over 8 field widths (scroll phases), at Home and at
  End, presses at the field's left edge + 0.05 px and at the right limit
  - 0.05 px (each on the nearest physical pixel on the field's side, so the
  press lands on the field) leave a collapsed selection, the caret drawn
  inside the text area and the text's origin where it was. A press on a
  masked field's SHOW caption toggles the reveal and starts no drag: at
  Home and at End, moves past the field's right edge and the release
  change neither the caret, the selection nor the text's origin (the
  toggle itself may re-fit the scroll: it is compared after the press).
All of it on both renderers and at both scales.

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t2c.py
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


import wx  # noqa: E402

import wxhud  # noqa: E402
from wxhud import painter as painter_module  # noqa: E402
from wxhud.events import MouseEvent  # noqa: E402
from wxhud.painter import measuring_painter, measuring_painter_for  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import ensure_app, paint, press  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402

app = ensure_app()
MP = measuring_painter()
DOT = "\u2022"
DIGITS = "0123456789" * 10
CJK = "\u65e5\u672c\u8a9e\u4e2d\u6587\u5b57" * 8  # 48 CJK characters

TextField = getattr(wxhud, "TextField", None)

RENDERERS = ("default", "direct2d")
SCALES = (1.0, 1.5)
TEXTS = (("100 digits", DIGITS, False), ("48 CJK characters", CJK, False), ("100 digits masked", DIGITS, True))

FX, FY, FW, FH = 20, 10, 120, int(T.row_h)
MID_Y = FY + FH / 2
SURFACE_W, SURFACE_H = 260, 80
OUT = 30.4  # the first move's distance past the edge (".4": at scale 1.5 the
# logical positions differ from scale 1.0, not just the physical ones)
PRESS_RIGHT = 36.4  # the press at Home, this far into the text
PRESS_LEFT = 60.4  # the press at End, this far into the text
STEP = 5.0  # each further move goes this much further out
MOVES = 40  # at most this many moves per drag
PHASES = 8  # field widths for the presses at the edges
CW = MP.text_width("0", T.size_small, face=T.font_mono)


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


def left_of(call):
    """The left edge of a recorded text call, from its anchor and alignment."""
    face = call["face"] or T.font_face
    width = MP.text_width(call["s"], call["size"], call["weight"], face=face)
    return call["x"] - {"l": 0.0, "c": 0.5, "r": 1.0}.get(call["align"], 0.0) * width


def changed_columns(a, b, right, least=5):
    """Columns from FX to `right` (the field's last row, the border, left
    out) where at least `least` pixels differ between the two bitmaps."""
    one_image, two_image = a.ConvertToImage(), b.ConvertToImage()
    width = one_image.GetWidth()
    one_data, two_data = bytes(one_image.GetData()), bytes(two_image.GetData())
    columns = []
    for px in range(FX, right):
        total = 0
        for py in range(FY + 1, FY + FH - 1):
            i = (py * width + px) * 3
            if one_data[i:i + 3] != two_data[i:i + 3]:
                total += 1
        if total >= least:
            columns.append(px)
    return columns


class Scene:
    """One field at (FX, FY, w, FH) on a bare Surface measuring with
    `renderer`, laid out and pointed at as SurfaceWindow does at `scale`."""

    def __init__(self, text, masked=False, w=FW, renderer="default", scale=1.0):
        if TextField is None:
            raise RuntimeError("wxhud has no TextField")
        self.w = w
        self.renderer = renderer
        self.scale = scale
        self.field = TextField(text, masked=masked, clipboard=FakeClipboard())
        self.surface = Surface(Board((self.field, FX, FY, w, FH)))
        self.surface.renderer = renderer  # what SurfaceWindow sets: the tree measures with it
        self.surface.resize(round(SURFACE_W * scale) / scale, round(SURFACE_H * scale) / scale)

    # input, on the physical pixel grid
    def snap(self, v, how=round):
        """A logical coordinate as the window delivers it: a whole physical pixel / scale."""
        return how(v * self.scale) / self.scale

    def mouse(self, kind, x, how=round):
        self.surface.dispatch_mouse(MouseEvent(kind, self.snap(x, how), self.snap(MID_Y)))

    def down(self, x, how=round):
        self.mouse("move", x, how)  # the hover first, as a real pointer
        self.mouse("down", x, how)

    def focus(self):
        self.surface.focus(self.field)

    def key(self, key):
        press(self.surface, key)

    # what is drawn
    def display(self):
        field = self.field
        return DOT * len(field.text) if field.masked and not field.revealed else field.text

    def widths(self):
        """The measured width of every prefix of what the field displays."""
        mp = measuring_painter_for(T, self.renderer)
        display = self.display()
        return [mp.text_width(display[:k], T.size_small, face=T.font_mono) if k else 0.0
                for k in range(len(display) + 1)]

    def drawn(self):
        with recording_text() as calls:
            paint(self.surface)
        return calls

    def caption_call(self):
        found = [call for call in self.drawn() if call["s"] in ("SHOW", "HIDE")]
        return found[0] if found else None

    def limits(self):
        """(right limit, last column a caret may be drawn on): the rect's
        right edge and its last column; when masked, the caption's left
        edge and the column it rounds to."""
        if self.field.masked:
            call = self.caption_call()
            if call is None:
                raise RuntimeError("the masked field draws no caption")
            limit = left_of(call)
            return limit, math.floor(limit + 0.5)
        return FX + self.w, math.ceil(FX + self.w) - 1

    def look(self):
        """(caret column, text origin): the column is None unless exactly one
        column changes; the origin is None without a column."""
        field = self.field
        focused = paint(self.surface)
        was = field.focused
        field.focused = False
        try:
            plain = paint(self.surface)
        finally:
            field.focused = was
        columns = changed_columns(plain, focused, FX + int(math.ceil(self.w)))
        if len(columns) != 1:
            return None, None
        column = columns[0]
        display = self.display()
        width = measuring_painter_for(T, self.renderer).text_width(
            display[:field.caret], T.size_small, face=T.font_mono) if field.caret else 0.0
        return column, column + 0.5 - width


def unscrolled_start():
    """Where an unscrolled field's text starts: its leftmost drawn call."""
    scene = Scene("...")
    calls = sorted((call for call in scene.drawn() if FY <= call["y"] <= FY + FH), key=lambda call: call["x"])
    if not calls:
        raise RuntimeError("the field's text is not drawn")
    return left_of(calls[0])


START = unscrolled_start()
LEFT_EDGE = math.floor(START)


def inside(column, last):
    return column is not None and LEFT_EDGE <= column <= last


def r2(v):
    return None if v is None else round(v, 2)


# -- the drags past the edges ------------------------------------------------------------------------------

def drag_out(scene, where, press_at, out_x):
    """At `where`, press at `press_at`, then move to out_x(i) for i = 0, 1,
    ... until the caret has sat on the far end of the text for two more
    moves (at most MOVES moves), then release."""
    field = scene.field
    scene.focus()
    scene.key(where)
    limit, last = scene.limits()
    widths = scene.widths()
    target = len(field.text) if where == "home" else 0
    _column0, origin0 = scene.look()
    scene.down(press_at)
    c0 = field.caret
    pressed = (field.selection, scene.surface.captured is field, scene.look())
    moves = []
    reached = None
    x = press_at
    for i in range(MOVES):
        x = out_x(i, limit)
        scene.mouse("move", x)
        column, origin = scene.look()
        moves.append((round(scene.snap(x), 2), field.selection, column, origin))
        if reached is None and field.caret == target:
            reached = i
        if reached is not None and i >= reached + 2:
            break
    scene.mouse("up", x)
    return {"limit": limit, "last": last, "widths": widths, "origin0": origin0, "c0": c0, "press": pressed,
            "moves": moves, "reached": reached, "released": field.selection, "target": target}


def drag_checks(tag, side, runs):
    """The checks of one side ("right" or "left") over the texts' runs."""
    forward = side == "right"
    bad = {name: [] for name in ("premise", "first", "inside", "monotone", "grows", "reach")}
    for label, o in runs:
        widths, origin0, c0, limit, last = o["widths"], o["origin0"], o["c0"], o["limit"], o["last"]
        moves = o["moves"]
        selection, captured, (press_column, press_origin) = o["press"]
        far = len(widths) - 1 if forward else 0
        # the premise: a press well inside the area, no selection, no scroll
        well_inside = origin0 is not None and (
            origin0 + widths[c0] < limit - 10 if forward else origin0 + widths[c0] > START + 10)
        scrolled_ok = origin0 is not None and (abs(origin0 - START) <= 1.0 if forward else origin0 < START - 10)
        if not (captured and selection == (c0, c0) and c0 != far and well_inside and scrolled_ok
                and press_origin is not None and abs(press_origin - origin0) <= 1.0):
            bad["premise"].append((label, selection, captured, r2(origin0), r2(press_origin), c0))
            continue
        # the first move reaches past the edge, from the press
        x1, sel1, _col1, _org1 = moves[0]
        anchor1, caret1 = sel1
        beyond = origin0 + widths[caret1]
        if forward:
            ok = anchor1 == c0 and beyond > limit + 10
        else:
            ok = anchor1 == c0 and beyond < START - 10
        if not ok:
            bad["first"].append((label, x1, sel1, "boundary drawn at", r2(beyond),
                                 "limit" if forward else "start", r2(limit if forward else START)))
        # after every move the caret is drawn inside the text area
        outside = [(x, sel, col) for x, sel, col, _org in moves if not inside(col, last)]
        if outside:
            bad["inside"].append((label, len(outside), "of", len(moves), outside[:3], "last column", last))
        # the selection's end never moves back, the scroll never shrinks
        wrong = []
        for (xa, sa, _ca, oa), (xb, sb, _cb, ob) in zip(moves, moves[1:]):
            back = sb[1] < sa[1] if forward else sb[1] > sa[1]
            undo = (oa is None or ob is None
                    or (ob > oa + 1.0 if forward else ob < oa - 1.0))
            if back or undo or sb[0] != c0:
                wrong.append((xb, sa, sb, r2(oa), r2(ob)))
        if wrong:
            bad["monotone"].append((label, wrong[:3]))
        # the scroll and the selection's end keep growing after the first move
        _xl, sell, _coll, orgl = moves[-1]
        org1 = moves[0][3]
        if forward:
            ok = (org1 is not None and orgl is not None and org1 < origin0 - 1.0 and orgl < org1 - 10
                  and sell[1] > caret1)
        else:
            ok = (org1 is not None and orgl is not None and org1 > origin0 + 1.0 and orgl > org1 + 10
                  and sell[1] < caret1)
        if not ok:
            bad["grows"].append((label, "origin at press", r2(origin0), "after move 1", r2(org1),
                                 "after the last", r2(orgl), "selection", sel1, "->", sell))
        # repeated moves reach the far end; the release keeps the selection
        if o["reached"] is None or o["released"] != (c0, far):
            bad["reach"].append((label, "moves", len(moves), "last x", moves[-1][0], "last selection",
                                 moves[-1][1], "released", o["released"]))
    edge = "right" if forward else "left"
    start = "Home" if forward else "End"
    depth = PRESS_RIGHT if forward else PRESS_LEFT
    texts = "digits, CJK, masked digits"
    check(f"{tag} premise: at {start}, a press {depth:g} px into the text puts the caret on a boundary well "
          f"inside the text area, with no selection and no scroll ({texts})",
          not bad["premise"], bad["premise"][:3])
    check(f"{tag} drag past the {edge} edge: the first move {OUT:g} px out extends the selection from the press "
          f"to a boundary at least 10 px past the {'right limit' if forward else 'text start'} as drawn at "
          f"the press ({texts})", not bad["first"], bad["first"][:3])
    check(f"{tag} drag past the {edge} edge: after every move the caret is drawn inside the text area, "
          f"the field scrolled to it ({texts})", not bad["inside"], bad["inside"][:3])
    check(f"{tag} drag past the {edge} edge: the selection keeps its anchor, its end never moves back and "
          f"the scroll never {'shrinks' if forward else 'grows'} ({texts})", not bad["monotone"], bad["monotone"][:3])
    check(f"{tag} drag past the {edge} edge: moving further out {'grows' if forward else 'shrinks'} the scroll "
          f"and moves the selection's end on, after the first move ({texts})", not bad["grows"], bad["grows"][:3])
    check(f"{tag} drag past the {edge} edge: repeated moves reach the {'end' if forward else 'start'} of the "
          f"text and the release keeps the selection (press, {'len' if forward else '0'}) ({texts})",
          not bad["reach"], bad["reach"][:3])


def drags_past_the_edges():
    if wx.GraphicsRenderer.GetDirect2DRenderer() is None:
        check("Direct2D is available on this machine", False)
    for renderer in RENDERERS:
        for scale in SCALES:
            tag = f"[{renderer} x{scale:g}]"
            right = [(label, drag_out(Scene(text, masked, renderer=renderer, scale=scale), "home",
                                      START + PRESS_RIGHT, lambda i, limit: limit + OUT + STEP * i))
                     for label, text, masked in TEXTS]
            drag_checks(tag, "right", right)
            left = [(label, drag_out(Scene(text, masked, renderer=renderer, scale=scale), "end",
                                     START + PRESS_LEFT, lambda i, limit: START - OUT - STEP * i))
                    for label, text, masked in TEXTS]
            drag_checks(tag, "left", left)


attempt("drags past the edges", drags_past_the_edges)


# -- a drag inside the text area -------------------------------------------------------------------------------

def inside_drag(scene, where):
    """At `where`: press on the boundary nearest 20 % into the area, move to
    those nearest 80 % and 50 %, release. Returns (expected, seen, origins, origin0)."""
    field = scene.field
    scene.focus()
    scene.key(where)
    limit, _last = scene.limits()
    widths = scene.widths()
    _column, origin0 = scene.look()
    if origin0 is None:
        return None, None, None, None
    area = limit - START

    def nearest(fraction):
        x = START + fraction * area
        return min(range(len(widths)), key=lambda k: abs(origin0 + widths[k] - x))

    ka, kb, kc = nearest(0.2), nearest(0.8), nearest(0.5)
    expected = [(ka, ka), (ka, kb), (ka, kc), (ka, kc)]
    seen, origins = [], []
    scene.down(origin0 + widths[ka])
    seen.append(field.selection)
    origins.append(scene.look()[1])
    for k in (kb, kc):
        scene.mouse("move", origin0 + widths[k])
        seen.append(field.selection)
        origins.append(scene.look()[1])
    scene.mouse("up", origin0 + widths[kc])
    seen.append(field.selection)
    origins.append(scene.look()[1])
    return expected, seen, origins, origin0


def drags_inside():
    for renderer in RENDERERS:
        for scale in SCALES:
            tag = f"[{renderer} x{scale:g}]"
            bad_selection, bad_scroll = [], []
            for label, text, masked in TEXTS:
                for where in ("home", "end"):
                    expected, seen, origins, origin0 = inside_drag(
                        Scene(text, masked, renderer=renderer, scale=scale), where)
                    if expected is None:
                        bad_selection.append((label, where, "no caret drawn before the press"))
                        continue
                    if len({pair[1] for pair in expected}) != 3 or seen != expected:
                        bad_selection.append((label, where, "expected", expected, "seen", seen))
                    if any(origin is None or abs(origin - origin0) > 1.0 for origin in origins):
                        bad_scroll.append((label, where, "origin", r2(origin0), [r2(o) for o in origins]))
            check(f"{tag} a drag inside the text area, at Home and at End, selects from the pressed boundary to "
                  f"the one under the pointer (digits, CJK, masked digits)", not bad_selection, bad_selection[:3])
            check(f"{tag} ... and scrolls nothing", not bad_scroll, bad_scroll[:3])


attempt("drags inside the text area", drags_inside)


# -- presses outside the text area (item 162) -------------------------------------------------------------------

def edge_presses(renderer, scale):
    bad_boundary, bad_scroll, total = [], [], 0
    for j in range(PHASES):
        w = FW + j * CW / PHASES  # each width a different scroll phase
        for label, text, masked in TEXTS:
            for where in ("home", "end"):
                scene = Scene(text, masked, w=w, renderer=renderer, scale=scale)
                field = scene.field
                scene.focus()
                scene.key(where)
                limit, last = scene.limits()
                _column, before = scene.look()
                # the first physical pixel inside the left edge + 0.05, the
                # last one inside the right limit - 0.05: both on the field
                for x, how in ((FX + 0.05, math.ceil), (limit - 0.05, math.floor)):
                    scene.down(x, how)
                    captured = scene.surface.captured is field
                    scene.mouse("up", x, how)
                    total += 1
                    column, after = scene.look()
                    where_x = round(scene.snap(x, how), 2)
                    if (not captured or not inside(column, last) or field.selection != (field.caret, field.caret)
                            or field.revealed):
                        bad_boundary.append((label, round(w, 2), where, where_x, captured, field.selection,
                                             column, last, field.revealed))
                    if before is None or after is None or abs(after - before) > 1.0:
                        bad_scroll.append((label, round(w, 2), where, where_x, r2(before), r2(after)))
                    before = after
    return bad_boundary, bad_scroll, total


def caption_presses(renderer, scale):
    bad = []
    for where in ("home", "end"):
        scene = Scene(DIGITS, masked=True, renderer=renderer, scale=scale)
        field = scene.field
        scene.focus()
        scene.key(where)
        call = scene.caption_call()
        if call is None or call["s"] != "SHOW":
            bad.append((where, "no SHOW caption drawn"))
            continue
        centre = left_of(call) + MP.text_width(call["s"], call["size"], call["weight"]) / 2
        before = (field.caret, field.selection)
        scene.down(centre)
        pressed = (field.revealed, field.caret, field.selection)
        _column, origin_pressed = scene.look()
        x = centre
        for i in range(8):
            x = FX + scene.w + OUT + STEP * i  # past the field's right edge
            scene.mouse("move", x)
        scene.mouse("up", x)
        after = (field.revealed, field.caret, field.selection)
        _column, origin_after = scene.look()
        if (pressed[0] is not True or pressed[1:] != before or after != pressed or origin_pressed is None
                or origin_after is None or abs(origin_after - origin_pressed) > 1.0):
            bad.append((where, "before", before, "pressed", pressed, r2(origin_pressed), "after", after,
                        r2(origin_after)))
    return bad


def presses():
    for renderer in RENDERERS:
        for scale in SCALES:
            tag = f"[{renderer} x{scale:g}]"
            bad_boundary, bad_scroll, total = edge_presses(renderer, scale)
            check(f"{tag} presses just inside the left edge and the right limit of scrolled fields leave a "
                  f"collapsed selection with the caret drawn inside the text area ({total} presses over "
                  f"{PHASES} scroll phases; digits, CJK, masked digits) (item 162)",
                  not bad_boundary, (len(bad_boundary), bad_boundary[:4]))
            check(f"{tag} ... and none of them scrolls (item 162)", not bad_scroll,
                  (len(bad_scroll), bad_scroll[:4]))
            bad = caption_presses(renderer, scale)
            check(f"{tag} a press on a masked field's SHOW caption toggles the reveal and starts no drag: moves "
                  f"past the field's right edge and the release change neither the caret, the selection nor "
                  f"the scroll, at Home and at End (item 162)", not bad, bad[:2])


attempt("presses outside the text area", presses)


print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
