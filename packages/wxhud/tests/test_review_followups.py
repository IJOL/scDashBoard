r"""Acceptance tests for two follow-ups found while reviewing the final-review
fixes of wxhud core (review items 125-126).

Written by the reviewer before the fixes: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong).

Rules these checks pin:
- A text change that keeps a widget's natural size lays nothing out again
  and repaints only that widget's own rect. A live value in the STATUS tab
  changes many times a second, and the least-CPU goal cannot pay for a full
  relayout and a whole-window repaint on each change. A change that alters
  the natural size still lays the tree out again: item 110 stands
  (item 125).
- A scroll view scrolls by whole pixels. After any scroll the offset is a
  whole number, so the content stays on whole pixels and its 1 px borders
  stay crisp (item 126).

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_review_followups.py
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


from wxhud.events import MouseEvent  # noqa: E402
from wxhud.layout import Column, Row  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import ensure_app  # noqa: E402
from wxhud.widgets import Button, Label, Note  # noqa: E402

ensure_app()
MP = measuring_painter()


def inside(rect, outer, tol=1.0):
    """Whether `rect` lies within `outer`, give or take `tol` px per edge."""
    x, y, w, h = rect
    ox, oy, ow, oh = outer
    return (x >= ox - tol and y >= oy - tol
            and x + w <= ox + ow + tol and y + h <= oy + oh + tol)


# 125. Same-size text changes: no relayout, only the widget's own rect --------------------------

invalidated = []
speed = Label("212 m/s")
note = Note()
root = Column(Row(Label("SPEED"), speed, note), *[Label(f"row {i}") for i in range(40)])
surface = Surface(root, on_invalidate=invalidated.append)
surface.resize(400, 1000)
relayouts = []
_relayout = surface.relayout


def counting_relayout():
    relayouts.append(1)
    _relayout()


surface.relayout = counting_relayout

values = ["213 m/s", "214 m/s", "215 m/s", "216 m/s", "217 m/s"]
natural = speed.measure(MP, 1e9)
check("(precondition) every value measures like the first one",
      all(Label(value).measure(MP, 1e9) == natural for value in values),
      [Label(value).measure(MP, 1e9) for value in values])
invalidated.clear()
relayouts.clear()
for value in values:
    speed.set_text(value)
check("a same-width Label update lays nothing out again (item 125)", relayouts == [], len(relayouts))
check("... and repaints only the label's own rect (item 125)",
      bool(invalidated) and all(rect is not None and inside(rect, speed.rect) for rect in invalidated),
      (invalidated[:2], speed.rect))
check("... and the label holds the last value (item 125)", speed.text == "217 m/s", speed.text)

relayouts.clear()
note.show("saved 1")
check("a Note shown for the first time still lays its row out (item 125)", len(relayouts) >= 1, len(relayouts))


def note_size(text):
    probe = Note()
    probe.text = text
    return probe.measure(MP, 1e9)


check("(precondition) the two Note texts measure the same", note_size("saved 1") == note_size("saved 2"),
      (note_size("saved 1"), note_size("saved 2")))
invalidated.clear()
relayouts.clear()
note.show("saved 2")
check("a Note whose new text keeps its width lays nothing out again (item 125)", relayouts == [], len(relayouts))
check("... and repaints only its own rect (item 125)",
      bool(invalidated) and all(rect is not None and inside(rect, note.rect) for rect in invalidated),
      (invalidated[:2], note.rect))

relayouts.clear()
speed.set_text("1213.5 m/s, climbing")
grown = speed.measure(MP, 1e9)[0]
check("a Label whose text grows still lays the tree out (item 125)", len(relayouts) >= 1, len(relayouts))
check("... and gets the room for its text (item 125)", speed.rect[2] >= grown - 0.5, (speed.rect, grown))

# 126. A scroll view scrolls by whole pixels -----------------------------------------------------

buttons = [Button(f"B{i}") for i in range(60)]
view = ScrollView(Column(*buttons))
view.flex = 1
scrolled = Surface(Column(view), on_invalidate=lambda rect: None)
scrolled.resize(300, 200)
check("(precondition) the view has something to scroll", view.max_offset() > 200, view.max_offset())

view.scroll_to(123.37)
check("scroll_to a fractional offset lands on a whole pixel (item 126)",
      float(view.offset).is_integer(), view.offset)
check("... and every button stays on whole pixels (item 126)",
      all(float(button.rect[1]).is_integer() for button in buttons),
      [button.rect for button in buttons[:2]])

# a thumb drag at a fractional pointer position, as a 125 % window sends it
vx, vy, vw, vh = view.rect
thumb_x = vx + vw - view.THUMB_W / 2
thumb_y = vy + view._thumb_top() + 2
scrolled.dispatch_mouse(MouseEvent("move", thumb_x, thumb_y))
scrolled.dispatch_mouse(MouseEvent("down", thumb_x, thumb_y))
scrolled.dispatch_mouse(MouseEvent("move", thumb_x, thumb_y + 17.6))
scrolled.dispatch_mouse(MouseEvent("up", thumb_x, thumb_y + 17.6))
check("(precondition) the thumb drag scrolled the view", view.offset != 123.37 and view.offset > 0,
      view.offset)
check("a thumb drag at a fractional position lands on a whole pixel (item 126)",
      float(view.offset).is_integer(), view.offset)
check("... and every button stays on whole pixels (item 126)",
      all(float(button.rect[1]).is_integer() for button in buttons),
      [button.rect for button in buttons[:2]])

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
