r"""Edge cases of the five small fixes (items 308 to 312) that the reviewer's
checks leave out — protocol "Before coding a task item", step 3.

The wheel-over-a-list fix (308) is the one a plain script can pin without the
overlay's or the chat's harnesses, so this file does that: a list whose
content fits never takes the wheel (the page gets it), and the wheel over the
page beside the list moves the page and not the list. The chat-quit (310) and
the overlay's three (309, 311, 312) are pinned by the reviewer's own thorough
checks (test_chat.py "quitting" and "cut off", test_realtime.py stop_checks,
test_overlay_chat.py "with a capture", test_overlay_zoom.py "before the click"
and "to the last pixel"), which this file does not duplicate.

No window is shown. Run from the repository root:

    .venv\Scripts\python.exe -B tests\agent_small_fixes.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


from wxhud.events import MouseEvent  # noqa: E402
from wxhud.layout import Column  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import ensure_app  # noqa: E402
from wxhud.widget import Widget  # noqa: E402

ensure_app()


class Box(Widget):
    """A fixed natural size."""

    def __init__(self, w, h):
        super().__init__()
        self.natural = (float(w), float(h))

    def measure(self, painter, width):
        return self.natural


class Pinned(Widget):
    """A child held at a height of its own, whatever its content."""

    def __init__(self, child, tall):
        super().__init__()
        self.child, self.tall = child, float(tall)
        self.add(child)

    def measure(self, painter, width):
        return (0.0, self.tall)

    def layout(self, x, y, w, h):
        self.rect = (float(x), float(y), float(w), float(h))
        self.child.layout(x, y, w, h)


def laid_out(root, size):
    surface = Surface(root)
    surface.resize(*size)
    return surface


def notch(surface, count, y=40):
    surface.dispatch_mouse(MouseEvent("wheel", 40.0, float(y), wheel=count))


# 308. The wheel falls through, and the page takes it beside the list --------
def content_that_fits():
    """A list whose content fits its viewport never takes the wheel: the page
    gets it, however the pointer sits over the list."""
    fits = ScrollView(Column(*[Box(50, 20) for _ in range(3)]))  # 60 px: it fits a 100 px view
    fits.flex = 1
    page = ScrollView(Column(Pinned(fits, 100.0), *[Box(50, 40) for _ in range(20)]), step=30)
    page.flex = 1
    surface = laid_out(Column(page), (200, 300))
    notch(surface, -1)
    check("308: a list whose content fits does not take the wheel; the page moves",
          (fits.offset, page.offset) == (0, 30), (fits.offset, page.offset))


def wheel_over_the_page():
    """The wheel over the page beside the list moves the page, not the list."""
    inner = ScrollView(Column(*[Box(50, 20) for _ in range(20)]), step=60)  # 400 in 100
    page = ScrollView(Column(Pinned(inner, 100.0), *[Box(50, 40) for _ in range(20)]), step=30)
    page.flex = 1
    surface = laid_out(Column(page), (200, 300))
    notch(surface, -1, y=200)  # over the page's own boxes, below the list
    check("308: the wheel over the page beside the list moves the page, not the list",
          (inner.offset, page.offset) == (0, 30), (inner.offset, page.offset))


content_that_fits()
wheel_over_the_page()

print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")