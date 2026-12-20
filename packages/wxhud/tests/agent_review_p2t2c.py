r"""Edge cases of the wxhud TextField third review (items 195-197) that the
reviewer has no test for — protocol "Before coding a task item", step 3.
Item 194's test is the reviewer's `test_review_p2t2c.py`. These checks pin:

- 195: Home, Tab away, Tab back on a 40-character field, plain and masked:
  the caret's column is inside the text area, and left of the caption's left
  edge when masked.
- 196: both renderers at 1.0 and 1.5, "ab" + hearts with VS16, + thumbs up
  with a skin tone, + the ZWJ family and + Thai, Devanagari or Arabic at
  End: the caret within 3 logical px of the glyphs' ink right edge.
- 197: a 30 px masked "secret" draws dot ink inside its rect.

Nothing here shows a window. Run from the repository root:

    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_review_p2t2c.py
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
from wxhud.events import KeyEvent  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import ensure_app, paint, press  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Button  # noqa: E402

ensure_app()

FX, FY, FW, FH = 20, 10, 120, int(T.row_h)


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


def rgb(image, x, y):
    return (image.GetRed(x, y), image.GetGreen(x, y), image.GetBlue(x, y))


def near(a, b, tol):
    return all(abs(a[i] - b[i]) <= tol for i in range(3))


def blend(colour, alpha):
    return tuple(round(colour[i] * alpha + T.background[i] * (1 - alpha)) for i in range(3))


FIELD_BG = blend(T.cyan, 0.05)


def caret_column(surface, field):
    """The caret's single column: the one that changes when the field's
    focused flag is cleared and the same state is painted again."""
    focused = paint(surface).ConvertToImage()
    was = field.focused
    field.focused = False
    try:
        plain = paint(surface).ConvertToImage()
    finally:
        field.focused = was
    columns = []
    for px in range(FX, FX + FW):
        total = sum(1 for py in range(FY + 1, FY + FH - 1)
                    if rgb(focused, px, py) != rgb(plain, px, py))
        if total >= 5:
            columns.append(px)
    return columns[0] if len(columns) == 1 else None


# 195. Home, Tab away, Tab back: the caret stays inside the text area --------
def focus_scroll():
    text = "." * 40
    field = wxhud.TextField(text)
    other = Button("OTHER")
    surface = Surface(Board((field, FX, FY, FW, FH), (other, FX, 46, 60, FH)))
    surface.resize(260, 80)
    surface.focus(field)
    press(surface, "home")
    surface.focus(other)  # Tab away
    surface.focus(field)  # Tab back: the caret selects all and must scroll in
    column = caret_column(surface, field)
    check("195: Home, Tab away, Tab back on a 40-character field: the caret's "
          "column is inside the text area",
          column is not None and column + 0.5 <= field._text_right(T) + 1.0,
          (column, field._text_right(T)))

    masked = wxhud.TextField("." * 16, masked=True)
    surface = Surface(Board((masked, FX, FY, FW, FH), (other, FX, 46, 60, FH)))
    surface.resize(260, 80)
    surface.focus(masked)
    press(surface, "home")
    surface.focus(other)
    surface.focus(masked)
    column = caret_column(surface, masked)
    check("195: masked 16 characters, Tab back: the caret's column is left of "
          "the caption's left edge",
          column is not None and column < masked._caption_left(T) + 0.5,
          (column, masked._caption_left(T)))


# 196. Emoji clusters and shaped scripts: the caret follows the ink -----------
def cluster_ink():
    if wx.GraphicsRenderer.GetDirect2DRenderer() is None:
        check("Direct2D is available on this machine", False)
        return
    from wxhud.window import SurfaceWindow

    samples = (
        ("ab\u2764\ufe0f\u2764\ufe0f", "hearts with VS16"),
        ("ab\U0001F44D\U0001F3FD", "thumbs up with a skin tone"),
        ("ab\U0001F468\u200D\U0001F469\u200D\U0001F467\u200D\U0001F466", "the ZWJ family"),
        ("ab\u0E01\u0E02\u0E04", "Thai"),
        ("ab\u0915\u094D\u0937\u093F\u0937\u094D\u0923\u0941", "Devanagari"),
        ("ab\u0627\u0644\u0639\u0631\u0628\u064A\u0629", "Arabic"),
    )
    frame = wx.Frame(None)  # never shown
    try:
        for text, label in samples:
            for renderer in ("direct2d", "default"):
                for scale in (1.0, 1.5):
                    field = wxhud.TextField(text)
                    window = SurfaceWindow(frame, Board((field, FX, FY, FW, FH)),
                                           renderer=renderer)
                    try:
                        window.SetSize((int((FW + 40) * scale), int((FH + 20) * scale)))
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
                             if sum(1 for py in range(y0, y1)
                                    if rgb(focused, px, py) != rgb(plain, px, py))
                             >= int(6 * scale)]
                    ink = [px for px in range(x0, x1)
                           if any(sum(rgb(plain, px, py)) > sum(FIELD_BG) + 90
                                  for py in range(y0, y1))]
                    gap = ((caret[0] - ink[-1] - 1) / scale if caret and ink else None)
                    check(f"196: {label} on {renderer} x{scale}: the caret at End "
                          "is within 3 logical px of the ink's right edge",
                          gap is not None and abs(gap) <= 3,
                          (caret[:2], ink[-1:] if ink else None, gap))
    finally:
        frame.Destroy()


# 197. A masked field too narrow for its caption still draws its dots --------
def narrow_masked_dots():
    field = wxhud.TextField("secret", masked=True)
    surface = Surface(Board((field, FX, FY, 30, FH)))
    surface.resize(260, 80)
    surface.focus(field)
    press(surface, "end")
    image = paint(surface).ConvertToImage()
    ink = [px for px in range(FX, FX + 30)
           if any(near(rgb(image, px, py), T.text, 48)
                  for py in range(FY + 1, FY + FH - 1))]
    check("197: a 30 px masked 'secret' draws dot ink inside its rect",
          ink != [], ink)


section("195 the focus scrolls the caret in", focus_scroll)
section("196 clusters and shaped scripts", cluster_ink)
section("197 the narrow masked dots", narrow_masked_dots)

print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
