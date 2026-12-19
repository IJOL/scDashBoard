r"""Acceptance tests for the wxhud widget tree and surface — plan
docs/superpowers/plans/2026-12-19-wxhud-core.md, task 2.

Written by the reviewer before the code: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong).

Rules these checks pin, beyond the plan's list:
- every MouseEvent carries surface coordinates, and every mouse event
  updates the hover from its own position first (except while a widget is
  captured: then the captured widget gets the events and no enter/leave) —
  a press goes to the widget under the press, never to a stale hover;
  after a release, and after a wheel notch (which may scroll the content),
  the hover is taken again from that event's position, so it always names
  the widget under the pointer (section 9, review item 78);
- the hovered widget is the deepest *visible* widget under the cursor when
  it is active (visible and enabled up its chain); when that widget is
  disabled, nothing is hovered and nothing gets the click — not even its
  parent (a disabled button inside a clickable row must not trigger the
  row);
- the wheel starts at the deepest visible widget under the cursor (even a
  disabled one) and bubbles up to active ancestors until one returns True;
- clicking a widget that is not focusable leaves the focus as it is;
  `focus()` ignores a widget that is not focusable, not active, or no
  longer in the tree (review item 79);
- `on_invalidate` always receives a rect: `invalidate(None)` passes the
  whole surface.

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_surface.py
"""

import dataclasses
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


from wxhud.events import KeyEvent, MouseEvent  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, drag, ensure_app, move, paint, pixel, press, render, wheel  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402

ensure_app()


class Rec(Widget):
    """A widget that records what reaches it."""

    def __init__(self, name, log, handles=(), focusable=False):
        super().__init__()
        self.name = name
        self.log = log
        self.handles = set(handles)
        self.focusable = focusable
        self.paints = 0
        self.focus_log = []

    def on_mouse(self, event):
        self.log.append((self.name, event.kind))
        return event.kind in self.handles

    def on_key(self, event):
        self.log.append((self.name, "key", event.key))
        return event.key in self.handles

    def on_focus(self, gained):
        self.focus_log.append(gained)

    def paint(self, painter):
        self.paints += 1
        super().paint(painter)


class Fixed(Rec):
    """Lays each child out at the absolute rect it was placed with."""

    def __init__(self, name, log, **kwargs):
        super().__init__(name, log, **kwargs)
        self.places = []

    def place(self, child, rect):
        self.add(child)
        self.places.append((child, rect))
        return child

    def layout(self, x, y, w, h):
        super().layout(x, y, w, h)
        for child, rect in self.places:
            child.layout(*rect)


def build():
    """root (0,0,200,100) > panel (10,10,100,50) > button (20,20,30,20)."""
    log = []
    root = Fixed("root", log, handles={"wheel"})
    panel = root.place(Fixed("panel", log, handles={"pageup"}), (10, 10, 100, 50))
    button = panel.place(Rec("button", log, handles={"space", "enter"}, focusable=True), (20, 20, 30, 20))
    far = root.place(Rec("far", log), (150, 60, 20, 20))
    surface = Surface(root)
    surface.resize(200, 100)
    return log, surface, root, panel, button, far


# 1. events ------------------------------------------------------------------------
event = MouseEvent("move", 1, 2)
check("MouseEvent defaults", (event.button, event.wheel, event.mods) == (1, 0, frozenset()))
key = KeyEvent("tab")
check("KeyEvent defaults", (key.mods, key.char) == (frozenset(), ""))
try:
    event.x = 5
    check("events are frozen", False, "assignment worked")
except dataclasses.FrozenInstanceError:
    check("events are frozen", True)

# 2. the tree ------------------------------------------------------------------------
log, surface, root, panel, button, far = build()
check("add() returns the parent and sets the child's parent",
      button.parent is panel and panel.parent is root and Widget().add(Widget()) is not None)
check("resize lays the root out at the full size and keeps the size",
      root.rect == (0, 0, 200, 100) and surface.size == (200, 100) and button.rect == (20, 20, 30, 20))
check("hit finds the deepest widget", root.hit(25, 25) is button and root.hit(15, 15) is panel
      and root.hit(180, 90) is root and root.hit(-1, 0) is None)
far.set_visible(False)
check("hit skips hidden children", root.hit(155, 65) is root)
far.set_visible(True)
panel.set_enabled(False)
check("is_active follows the chain; is_shown does not care about enabled",
      not button.is_active() and button.is_shown())
panel.set_enabled(True)
panel.set_visible(False)
check("is_shown follows the chain", not button.is_shown() and not button.is_active())
panel.set_visible(True)

# 3. hover, capture and click ----------------------------------------------------------
log, surface, root, panel, button, far = build()
move(surface, 25, 25)
check("moving onto a widget hovers it and sends it enter",
      surface.hovered is button and ("button", "enter") in log)
move(surface, 15, 15)
check("moving away sends leave and hovers the new widget",
      ("button", "leave") in log and surface.hovered is panel and ("panel", "enter") in log)
move(surface, -5, -5)
check("leaving the surface hovers nothing", surface.hovered is None and ("panel", "leave") in log)

log.clear()
move(surface, 25, 25)
surface.dispatch_mouse(MouseEvent("down", 25, 25))
check("down captures and presses the hovered widget",
      surface.captured is button and button.pressed and ("button", "down") in log)
surface.dispatch_mouse(MouseEvent("move", 90, 50))
check("moving out while captured unpresses it, without leave/enter",
      not button.pressed and ("button", "leave") not in log and ("panel", "enter") not in log)
surface.dispatch_mouse(MouseEvent("up", 90, 50))
check("releasing outside does not click and frees the capture",
      ("button", "click") not in log and surface.captured is None and ("button", "up") in log)

log.clear()
drag(surface, (25, 25), (90, 50))
check("a drag that ends outside does not click", ("button", "click") not in log)
log.clear()
surface.dispatch_mouse(MouseEvent("move", 25, 25))
surface.dispatch_mouse(MouseEvent("down", 25, 25))
surface.dispatch_mouse(MouseEvent("move", 90, 50))
surface.dispatch_mouse(MouseEvent("move", 30, 30))
check("moving back in presses it again", button.pressed)
surface.dispatch_mouse(MouseEvent("up", 30, 30))
check("releasing inside clicks", log.count(("button", "click")) == 1 and not button.pressed)
log.clear()
click(surface, 25, 25)
check("click() is down + up on the same spot", log.count(("button", "click")) == 1)

# 4. disabled widgets swallow the pointer --------------------------------------------------
log, surface, root, panel, button, far = build()
button.set_enabled(False)
move(surface, 25, 25)
click(surface, 25, 25)
check("a disabled widget under the cursor: nothing is hovered",
      surface.hovered is None)
check("... and neither it nor its parent gets the click",
      not any(entry[0] in ("button", "panel") and entry[1] in ("down", "up", "click") for entry in log), log)

# 5. the wheel ----------------------------------------------------------------------------
log, surface, root, panel, button, far = build()
log.clear()
wheel(surface, 25, 25, -1)
wheel_order = [entry[0] for entry in log if entry[1] == "wheel"]
check("the wheel bubbles from the widget under the cursor to the first that takes it",
      wheel_order == ["button", "panel", "root"], wheel_order)
button.set_enabled(False)
log.clear()
wheel(surface, 25, 25, -1)
wheel_order = [entry[0] for entry in log if entry[1] == "wheel"]
check("the wheel still scrolls over a disabled widget (it skips it)",
      wheel_order == ["panel", "root"], wheel_order)

# 6. focus and keys -------------------------------------------------------------------------
log = []
root = Fixed("root", log)
items = [root.place(Rec(f"f{i}", log, focusable=True), (i * 30, 0, 20, 20)) for i in range(1, 6)]
f1, f2, f3, f4, f5 = items
f3.set_visible(False)
f4.set_enabled(False)
surface = Surface(root)
surface.resize(200, 40)
press(surface, "tab")
check("Tab with nothing focused focuses the first", surface.focused is f1 and f1.focused and f1.focus_log == [True])
press(surface, "tab")
press(surface, "tab")
check("Tab skips hidden and disabled widgets", surface.focused is f5, getattr(surface.focused, "name", None))
press(surface, "tab")
check("Tab wraps", surface.focused is f1)
press(surface, "tab", "shift")
check("Shift+Tab goes back (and wraps)", surface.focused is f5)
check("the old focus is told it lost it", f1.focus_log == [True, False, True, False], f1.focus_log)
surface.focus(f4)
check("focus() ignores a disabled widget", surface.focused is f5)
surface.focus(None)
check("focus(None) clears the focus", surface.focused is None and not f5.focused)

log, surface, root, panel, button, far = build()
surface.focus(button)
log.clear()
press(surface, "space")
check("a key goes to the focused widget, which takes it",
      log == [("button", "key", "space")], log)
log.clear()
press(surface, "pageup")
check("an unhandled key bubbles to the parent",
      log == [("button", "key", "pageup"), ("panel", "key", "pageup")], log)
log.clear()
click(surface, 160, 70)
check("clicking a widget that is not focusable leaves the focus", surface.focused is button)
click(surface, 25, 25)
check("clicking a focusable widget focuses it", surface.focused is button)

# 7. hiding, disabling or removing what holds hover, capture or focus ------------------------
log, surface, root, panel, button, far = build()
surface.focus(button)
move(surface, 25, 25)
panel.set_visible(False)
log.clear()
press(surface, "space")
check("hiding the focused widget's parent clears focus and hover",
      surface.focused is None and surface.hovered is None and not button.focused)
check("... and Space reaches nothing", log == [], log)

log, surface, root, panel, button, far = build()
move(surface, 25, 25)
surface.dispatch_mouse(MouseEvent("down", 25, 25))
button.set_enabled(False)
check("disabling the captured widget frees the capture", surface.captured is None and not button.pressed)
log.clear()
surface.dispatch_mouse(MouseEvent("up", 25, 25))
check("... and no click follows", ("button", "click") not in log)

log, surface, root, panel, button, far = build()
surface.focus(button)
move(surface, 25, 25)
panel.remove(button)
check("removing the focused, hovered widget clears both",
      surface.focused is None and surface.hovered is None and button.parent is None)
surface.focus(button)
check("focus() ignores a widget that was removed from the tree (review item 79)",
      surface.focused is None and not button.focused)

# 8. invalidation and painting ------------------------------------------------------------------
calls = []
log, _surface, root, panel, button, far = build()
surface = Surface(root, on_invalidate=calls.append)
surface.resize(200, 100)
check("resize invalidates the whole surface", surface.dirty == (0, 0, 200, 100) and calls[-1:] == [(0, 0, 200, 100)],
      (surface.dirty, calls))
render(lambda p: surface.paint(p), (200, 100))
check("painting clears the dirty rect", surface.dirty is None)
calls.clear()
surface.invalidate((10, 10, 5, 5))
surface.invalidate((20, 20, 5, 5))
check("invalidations unite into one dirty rect", surface.dirty == (10, 10, 15, 15), surface.dirty)
check("on_invalidate gets each rect", calls == [(10, 10, 5, 5), (20, 20, 5, 5)], calls)
render(lambda p: surface.paint(p), (200, 100))
calls.clear()
surface.invalidate()
check("invalidate() with no rect passes the whole surface", calls == [(0, 0, 200, 100)], calls)
render(lambda p: surface.paint(p), (200, 100))
button.invalidate()
check("a widget invalidates its own rect", surface.dirty == button.rect, surface.dirty)
before = (button.paints, far.paints)
render(lambda p: surface.paint(p, region=(0, 0, 10, 10)), (200, 100))
check("painting a region skips subtrees outside it",
      (button.paints, far.paints) == before and root.paints > 0)
render(lambda p: surface.paint(p), (200, 100))
check("painting without a region paints every visible widget",
      button.paints == before[0] + 1 and far.paints == before[1] + 1)
bmp = paint(surface)
check("paint(surface) renders the surface at its size on the theme background",
      (bmp.GetWidth(), bmp.GetHeight()) == (200, 100) and pixel(bmp, 190, 5) == T.background)

# 9. the hover follows the pointer when the tree moves under it (review item 78) ---------------
class Shifting(Fixed):
    """Its placed children move up 50 px on shift() and on every wheel notch it takes."""

    def shift(self):
        self.places = [(child, (x, y - 50, w, h)) for child, (x, y, w, h) in self.places]
        self.relayout()

    def on_mouse(self, event):
        super().on_mouse(event)
        if event.kind == "wheel":
            self.shift()
            return True
        return False


def build_shifting():
    """root (0,0,100,100) > top (0,0,100,50), low (0,50,100,50)."""
    log = []
    root = Shifting("root", log)
    top = root.place(Rec("top", log), (0, 0, 100, 50))
    low = root.place(Rec("low", log), (0, 50, 100, 50))
    surface = Surface(root)
    surface.resize(100, 100)
    return log, surface, root, top, low


log, surface, root, top, low = build_shifting()
move(surface, 10, 10)                       # top is hovered
root.shift()                                # the tree moves under a still pointer: low is at (10, 10) now
log.clear()
surface.dispatch_mouse(MouseEvent("down", 10, 10))
surface.dispatch_mouse(MouseEvent("up", 10, 10))
check("a press goes to the widget under the pointer, even when the tree moved since the last move",
      ("low", "click") in log and not any(entry[0] == "top" and entry[1] in ("down", "click") for entry in log),
      log)
check("... and that widget is hovered", surface.hovered is low and low.hovered and not top.hovered)

log, surface, root, top, low = build_shifting()
surface.dispatch_mouse(MouseEvent("down", 10, 60))
surface.dispatch_mouse(MouseEvent("up", 10, 60))
check("a press with no move before it (a window opened under a still pointer) still clicks",
      ("low", "click") in log, log)

log, surface, root, top, low = build_shifting()
drag(surface, (10, 10), (10, 60))
check("after a drag is released over another widget, that widget is hovered",
      surface.hovered is low and low.hovered and not top.hovered)

log, surface, root, top, low = build_shifting()
move(surface, 10, 10)                       # top is hovered
wheel(surface, 10, 10, -1)                  # root takes the notch and moves low under the pointer
check("after a wheel notch moves the content, the widget now under the pointer is hovered",
      surface.hovered is low and low.hovered and not top.hovered)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
