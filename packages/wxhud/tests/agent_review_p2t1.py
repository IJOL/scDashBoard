r"""Edge cases of the wxhud plan 2 task 1 review (items 134-136) that the
reviewer's test leaves open — protocol "Before coding a task item", step 3.

The reviewer's test pins small Buttons at their natural width inside a Row,
the normal IconButton's hover and press, and the construction-time KeyError.
These checks cover what it leaves out: a small Button laid out at exactly its
measured width outside a Row keeps its whole caption, the small Button and the
normal IconButton each lighting up on hover (the `.mini` look), and a valid
IconButton constructing and measuring cleanly.

Run from the repository root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_review_p2t1.py
"""

import contextlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


import wx  # noqa: E402

from wxhud import painter as painter_module  # noqa: E402
from wxhud.layout import Row  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import differs, ensure_app, move, paint, render  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Button, IconButton  # noqa: E402

ensure_app()
MP = measuring_painter()


class Board(Widget):
    """Places each (widget, x, y) at the widget's own measured width."""

    def __init__(self, *widgets):
        super().__init__()
        self.widgets = widgets
        for widget in widgets:
            self.add(widget)

    def layout(self, x, y, w, h):
        self.rect = (x, y, w, h)
        cursor = x
        for widget in self.widgets:
            nw, nh = widget.measure(MP, w)
            widget.layout(cursor, y, nw, nh)
            cursor += nw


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


# 134. a small Button at exactly its measured width keeps its whole caption ----
CAPTIONS = ["OK", "APPLY", "REFRESH", "DELETE", "CANCEL", "W"]
for renderer in ("default", "direct2d"):
    buttons = [Button(caption, small=True) for caption in CAPTIONS]
    board = Board(*buttons)
    surface = Surface(board)
    surface.resize(400, 30)
    with recording_text() as calls:
        render(lambda p: surface.paint(p), (400, 30), renderer=renderer)
    cut = [s for s in calls if s not in CAPTIONS]
    missing = [caption for caption in CAPTIONS if caption not in calls]
    check(f"[{renderer}] a small Button at its measured width draws its whole caption",
          cut == [] and missing == [], (cut, missing))

# 135. the `.mini` hover is shared by the small Button and the normal IconButton
small = Button("APPLY", small=True)
folder = IconButton("open-folder", kind="normal")
surface = Surface(Row(small, folder, gap=6, align="start"))
surface.resize(200, 30)
rest = paint(surface)
sx, sy, sw, sh = small.rect
fx, fy, fw, fh = folder.rect
move(surface, sx + sw / 2, sy + sh / 2)
hovered_small = paint(surface)
check("the small Button lights up on hover",
      differs(rest, hovered_small, (int(sx), int(sy), int(sw), int(sh))))
move(surface, 190, 25)  # off both
rest2 = paint(surface)
move(surface, fx + fw / 2, fy + fh / 2)
hovered_folder = paint(surface)
check("the normal IconButton lights up on hover too (the `.mini` look)",
      differs(rest2, hovered_folder, (int(fx), int(fy), int(fw), int(fh))))

# 136. a valid IconButton constructs and measures; an unknown name is a KeyError
try:
    good = IconButton("play")
    size = good.measure(MP, 1e9)
    check("a valid IconButton constructs and measures", size == (22.0, 22.0), size)
except Exception as error:  # noqa: BLE001
    check("a valid IconButton constructs and measures", False, f"{type(error).__name__}: {error}")
try:
    IconButton("nope")
    check("an unknown icon name raises KeyError at construction", False, "no error")
except KeyError:
    check("an unknown icon name raises KeyError at construction", True)
except Exception as error:  # noqa: BLE001
    check("an unknown icon name raises KeyError at construction", False, type(error).__name__)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
