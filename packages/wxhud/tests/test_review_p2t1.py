r"""Acceptance tests for the review of wxhud plan 2 task 1 (review items
134-136).

Written by the reviewer before the fixes: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong).

Rules these checks pin:
- A small Button laid out at its natural width in a Row draws its whole
  caption, on both renderers: its measure leaves room for the whole-pixel
  layout and for Direct2D measuring wider than GDI+ (item 134).
- A normal IconButton looks different when hovered and when pressed, as the
  small Button does (item 135).
- IconButton("nope") raises KeyError when it is made, not at paint time
  (item 136).

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t1.py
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


import wx  # noqa: E402

from wxhud import painter as painter_module  # noqa: E402
from wxhud.layout import Row  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import differs, ensure_app, move, paint  # noqa: E402
from wxhud.events import MouseEvent  # noqa: E402
from wxhud.widgets import Button  # noqa: E402
from wxhud.window import SurfaceWindow  # noqa: E402

try:
    from wxhud.widgets import IconButton
except ImportError:
    IconButton = None

ensure_app()
FRAMES = []
CAPTIONS = ["APPLY", "STOP", "REFRESH", "BROWSE", "PASTE", "SHOW", "HIDE", "RECORD", "OK", "DELETE",
            "CANCEL", "PLAY", "RENAME", "OPEN", "SAVE", "RESET", "CLOSE", "MOVE"]


@contextlib.contextmanager
def recording_text():
    calls = []
    original = painter_module.Painter.text

    def text(self, x, y, s, size, color, weight=400, align="l", **kwargs):
        calls.append(s)
        return original(self, x, y, s, size, color, weight, align, **kwargs)

    painter_module.Painter.text = text
    try:
        yield calls
    finally:
        painter_module.Painter.text = original


# 134. Small buttons at their natural width keep their whole caption ---------------------------------
for renderer in ("default", "direct2d"):
    frame = wx.Frame(None)
    FRAMES.append(frame)
    row = Row(*[Button(caption, small=True) for caption in CAPTIONS], gap=4, align="start")
    window = SurfaceWindow(frame, row, renderer=renderer)
    window.SetSize((1400, 40))
    window.scale = 1.0
    with recording_text() as calls:
        window.render_to_bitmap()
    cut = [s for s in calls if s not in CAPTIONS]
    missing = [caption for caption in CAPTIONS if caption not in calls]
    check(f"[{renderer}] small Buttons at their natural width in a Row draw every caption whole (item 134)",
          cut == [] and missing == [], (cut, missing))

# 135. A normal IconButton shows hover and press --------------------------------------------------------
if IconButton is None:
    check("wxhud.widgets has IconButton", False)
else:
    button = IconButton("open-folder", kind="normal")
    root = Row(button, align="start")
    surface = Surface(root)
    surface.resize(80, 30)
    rest = paint(surface)
    x, y, w, h = button.rect
    cx, cy = x + w / 2, y + h / 2
    move(surface, cx, cy)
    hovered = paint(surface)
    check("a normal IconButton looks different when hovered (item 135)",
          differs(rest, hovered, (int(x), int(y), int(w), int(h))))
    move(surface, 70, 25)
    surface.focus(button)
    focused_rest = paint(surface)
    move(surface, cx, cy)
    surface.dispatch_mouse(MouseEvent("down", cx, cy))
    surface.dispatch_mouse(MouseEvent("move", 70, 25))  # dragged out: pressed False, still captured
    surface.dispatch_mouse(MouseEvent("move", cx, cy))  # back in: pressed
    pressed = paint(surface)
    surface.dispatch_mouse(MouseEvent("up", 70, 25))
    check("... and when pressed, beyond its focus ring (item 135)",
          differs(focused_rest, pressed, (int(x), int(y), int(w), int(h))))

# 136. An unknown icon name fails where the button is made ---------------------------------------------
if IconButton is not None:
    try:
        IconButton("nope")
        check("IconButton('nope') raises KeyError when it is made (item 136)", False, "no error")
    except KeyError:
        check("IconButton('nope') raises KeyError when it is made (item 136)", True)
    except Exception as error:  # noqa: BLE001
        check("IconButton('nope') raises KeyError when it is made (item 136)", False, type(error).__name__)

for frame in FRAMES:
    frame.Destroy()

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
