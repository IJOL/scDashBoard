r"""Edge cases of the wxhud follow-up review (items 125 and 126) that the
reviewer's test leaves open — protocol "Before coding a task item", step 3.

My own checks, in the same style. Run from the repository root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_followups.py
"""

import math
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


from wxhud.layout import Column  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.widgets import Label, Note  # noqa: E402

from wxhud.testing import ensure_app  # noqa: E402
from wxhud.widget import Widget  # noqa: E402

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


def whole(rect):
    return all(float(value).is_integer() for value in rect)


# 125. a same-width text change must not relayout the tree -------------------
label = Label("212 m/s")
surface = Surface(Board((label, 0, 0, 200, 22)))
surface.resize(200, 22)
relayouts = []
surface.relayout = lambda: (relayouts.append(1), Surface.relayout(surface))[1]
label.set_text("217 m/s")
check("a same-width set_text does not relayout", relayouts == [], relayouts)
check("... and repaints only its own rect", surface.dirty == label.rect, surface.dirty)
label.set_text("1213.5 m/s, climbing")
check("a width-changing set_text relayouts once", relayouts == [1], relayouts)

note = Note()
surface = Surface(Board((note, 0, 0, 200, 22)))
surface.resize(200, 22)
relayouts = []
surface.relayout = lambda: (relayouts.append(1), Surface.relayout(surface))[1]
note.show("saved")  # empty to text: a size change, one relayout
first = list(relayouts)
note.show("saved")  # same width: no relayout, only its own rect
check("a same-width Note show does not relayout", relayouts == first, relayouts)
check("... and repaints only its own rect", surface.dirty == note.rect, surface.dirty)
note.show("a much longer note text")
check("... a width-changing one does relayout", len(relayouts) > len(first), relayouts)
orphan = Label("x")
try:
    orphan.set_text("y")
    raised = None
except Exception as exc:  # noqa: BLE001
    raised = exc
check("set_text on an unattached label raises nothing", raised is None, raised)

# 126. scrolling stays on whole pixels ---------------------------------------
view = ScrollView(Column(*[Label(f"row {i}") for i in range(50)]))
view.flex = 1
surface = Surface(Board((view, 0, 0, 200, 200)))
surface.resize(200, 200)
view.scroll_to(123.37)
check("scroll_to snaps to a whole pixel", view.offset == 123, view.offset)
check("... and the content stays on whole pixels",
      all(whole(child.rect) for child in view.children[0].children),
      [child.rect for child in view.children[0].children][:2])
view.scroll_to(-50)
check("a negative scroll clamps to zero", view.offset == 0, view.offset)
view.scroll_to(0.4)
check("under half a pixel stays at zero", view.offset == 0, view.offset)
view.scroll_to(0.6)
check("over half a pixel snaps to one", view.offset == 1, view.offset)
view.scroll_to(float("inf"))
check("an infinite scroll clamps to the whole part of the maximum",
      view.offset == math.floor(view.max_offset()), view.offset)
view.scroll_to(float("nan"))
check("a nan scroll stays at the top", view.offset == 0, view.offset)

tall = ScrollView(Column(*[Label("x") for _ in range(60)]))
tall.flex = 1
surface = Surface(Board((tall, 0, 0, 200, 200)))
surface.resize(200, 200)
tall.scroll_to(1e9)
check("a fractional content height clamps to the whole part",
      tall.offset == math.floor(tall.max_offset()), tall.offset)
check("... and every content rect stays whole",
      all(whole(child.rect) for child in tall.children[0].children))

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")