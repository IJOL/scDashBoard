r"""Edge cases of the wxhud text field (plan 2, task 2, review item 129) that
the reviewer's test leaves open — protocol "Before coding a task item", step
3. The reviewer's docstring lists what it leaves free: which end of a
select-all holds the caret, where the caret sits at construction, whether
Enter and Escape bubble, and what a click on SHOW does to the focus. These
checks pin this implementation's choices for those, plus editing edge cases
on empty and boundary text. Every clipboard here is a fake: the real one is
never touched.

Run from the repository root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_textfield.py
"""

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


from wxhud.events import KeyEvent, MouseEvent  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import ensure_app, paint  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Button  # noqa: E402

ensure_app()
MP = measuring_painter()
FX, FY, FW, FH = 20, 10, 120, int(T.row_h)
RECT = (FX, FY, FW, FH)
MID_Y = FY + FH / 2


class Board(Widget):
    """Places each (widget, x, y, w, h) at that rect and logs the keys that
    reach it (it takes them all)."""

    def __init__(self, *spots):
        super().__init__()
        self.spots = spots
        self.keys = []
        for spot in spots:
            self.add(spot[0])

    def layout(self, x, y, w, h):
        self.rect = (x, y, w, h)
        for widget, sx, sy, sw, sh in self.spots:
            widget.layout(sx, sy, sw, sh)

    def on_key(self, event):
        self.keys.append(event.key)
        return True


class FakeClipboard:
    def __init__(self, text=""):
        self.text = text
        self.sets = []

    def get_text(self):
        return self.text

    def set_text(self, s):
        self.sets.append(s)
        self.text = s


def scene(text="", masked=False, placeholder="", clip="", other=True):
    from wxhud import TextField
    commits, changes = [], []
    clipboard = FakeClipboard(clip)
    field = TextField(text, on_commit=commits.append, on_change=changes.append,
                      masked=masked, placeholder=placeholder, clipboard=clipboard)
    spots = [(field, FX, FY, FW, FH)]
    other_widget = None
    if other:
        other_widget = Button("OTHER")
        spots.append((other_widget, FX, 46, 60, FH))
    board = Board(*spots)
    surface = Surface(board)
    surface.resize(220, 80)
    return field, surface, board, commits, changes, clipboard, other_widget


def covers(dirty, rect):
    if dirty is None:
        return False
    dx, dy, dw, dh = dirty
    x, y, w, h = rect
    return dx <= x and dy <= y and dx + dw >= x + w and dy + dh >= y + h


# 1. The caret at construction and select_all's caret end (left free) -------------
field, surface, board, commits, changes, clip, other = scene("abc")
check("the caret sits at the end of the text at construction", field.caret == 3, field.caret)
check("... with no selection at construction", field.selection == (3, 3), field.selection)
surface.focus(field)
field.select_all()
check("select_all holds the caret at the far end", field.caret == 3 and field.selection == (0, 3),
      (field.caret, field.selection))
empty, _s, _b, _c, _ch, _cl, _o = scene("")
check("an empty field's caret is 0 at construction", empty.caret == 0, empty.caret)
empty.select_all()
check("select_all on an empty field leaves the caret at 0", empty.caret == 0 and empty.selection == (0, 0),
      (empty.caret, empty.selection))

# 2. Enter and Escape do not bubble (left free) ----------------------------------
field, surface, board, commits, changes, clip, other = scene("abc")
surface.focus(field)
board.keys.clear()
check("Enter is taken by the field (does not bubble)", field.on_key(KeyEvent("enter")) is True)
check("... and Escape is taken too", field.on_key(KeyEvent("escape")) is True)
check("... so neither reaches the parent", board.keys == [], board.keys)

# 3. A click on SHOW toggles revealed and the focus (left free) ------------------
field, surface, board, commits, changes, clip, other = scene("k3y", masked=True, other=False)
surface.focus(field)
# the SHOW caption is drawn at the right end; click there
caption_x = FX + FW - 8
surface.dispatch_mouse(MouseEvent("down", caption_x, MID_Y))
surface.dispatch_mouse(MouseEvent("up", caption_x, MID_Y))
check("a click on SHOW reveals the secret", field.revealed is True, field.revealed)
check("... and the field keeps (or takes) the focus", surface.focused is field, surface.focused)
surface.dispatch_mouse(MouseEvent("down", caption_x, MID_Y))
surface.dispatch_mouse(MouseEvent("up", caption_x, MID_Y))
check("a click on HIDE masks it again", field.revealed is False, field.revealed)

# 4. Editing edge cases on empty and boundary text --------------------------------
field, surface, board, commits, changes, clip, other = scene("")
surface.focus(field)
for key in ("left", "right", "home", "end", "backspace", "delete"):
    field.on_key(KeyEvent(key))
check("moving and deleting on an empty field keeps the caret at 0", field.caret == 0 and field.text == "",
      (field.caret, field.text))
field.on_key(KeyEvent("home", "shift"))
field.on_key(KeyEvent("end", "shift"))
check("selecting on an empty field leaves no selection", field.selection == (0, 0), field.selection)
field.set_text("")
check("set_text('') empties the field with the caret at 0", field.text == "" and field.caret == 0,
      (field.text, field.caret))

field, surface, board, commits, changes, clip, other = scene("ab")
surface.focus(field)
field.on_key(KeyEvent("home"))
field.on_key(KeyEvent("backspace"))
check("Backspace at the start changes nothing", field.text == "ab" and field.caret == 0, (field.text, field.caret))
field.on_key(KeyEvent("end"))
field.on_key(KeyEvent("delete"))
check("Delete at the end changes nothing", field.text == "ab" and field.caret == 2, (field.text, field.caret))

# 5. Copy and cut with no selection do nothing ------------------------------------
field, surface, board, commits, changes, clip, other = scene("hello", clip="ZZ")
surface.focus(field)
field.on_key(KeyEvent("home"))  # collapse to the start, no selection
field.on_key(KeyEvent("char", frozenset({"ctrl"}), "c"))
field.on_key(KeyEvent("char", frozenset({"ctrl"}), "x"))
check("Ctrl+C and Ctrl+X with no selection leave the clipboard and text alone",
      (clip.sets, field.text, changes) == ([], "hello", []), (clip.sets, field.text, changes))

# 6. Every look change invalidates the rect; typing never relayouts ----------------
field, surface, board, commits, changes, clip, other = scene("abc")
surface.focus(field)
relayouts = []
original = surface.relayout
surface.relayout = lambda: (relayouts.append(1), original())
for action in (lambda: field.on_key(KeyEvent("char", char="x")),
               lambda: field.on_key(KeyEvent("left")),
               lambda: field.on_key(KeyEvent("right", "shift")),
               lambda: field.on_key(KeyEvent("home")),
               lambda: field.set_text("a much longer value")):
    surface.dirty = None
    action()
    check("an edit or a caret move invalidates the field's rect", covers(surface.dirty, RECT), surface.dirty)
check("typing and set_text never lay the tree out (the natural size is fixed)", relayouts == [], relayouts)

# 7. Paste replaces the selection; cut removes it ---------------------------------
field, surface, board, commits, changes, clip, other = scene("hello")
surface.focus(field)
field.on_key(KeyEvent("home"))
field.on_key(KeyEvent("right", "shift"))
field.on_key(KeyEvent("right", "shift"))  # selection (0, 2)
clip.text = "XY"
field.on_key(KeyEvent("char", frozenset({"ctrl"}), "v"))
check("paste replaces the selection", field.text == "XYllo" and field.caret == 2, (field.text, field.caret))
field, surface, board, commits, changes, clip, other = scene("hello")
surface.focus(field)
field.on_key(KeyEvent("home"))
field.on_key(KeyEvent("end", "shift"))  # selection (0, 5)
field.on_key(KeyEvent("char", frozenset({"ctrl"}), "x"))
check("cut removes the selection and copies it", (clip.text, field.text, field.caret) == ("hello", "", 0),
      (clip.text, field.text, field.caret))

# 8. The real clipboard is never touched: a fake is always used -------------------
field, surface, board, commits, changes, clip, other = scene("x", clip="Y")
surface.focus(field)
field.on_key(KeyEvent("end"))
field.on_key(KeyEvent("char", frozenset({"ctrl"}), "v"))
check("paste reads the fake clipboard, not the system one", field.text == "xY", field.text)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
