r"""Acceptance tests for the final review of wxhud core (plan 1) — review
items 106-113 (the whole-branch review of 73220ac..a3b69d8; its report and
probes are in _archive/work/final-review-plan1/ of the main checkout).

Written by the reviewer before the fixes: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong).

Rules these checks pin:
- A stack lays out every child it holds whose own `visible` flag is set,
  whether or not an ancestor is hidden: a Tabs page hidden at layout time
  is ready the moment it is shown, a page hidden during a resize comes back
  at the new size, and a hidden page still counts in the Tabs' natural size
  (item 106).
- The Tabs header takes Left/Right only when it holds the focus itself, not
  when they bubble up from a widget of the page (item 107).
- A Label laid out at its natural width is never cut, on either renderer
  and at any scale: Direct2D measures some strings a fraction of a pixel
  wider than GDI+ (item 108).
- Text never runs past its widget (Review Focus 5): the tab labels fit the
  header, a Section title fits the room left of its ADVANCED link, a Note
  fits its rect; and a Row whose children are wider than its room shrinks
  them — flex children first, then the widest — so a long Label ends in
  "..." and a Toggle after it keeps its 30 px inside the Row (item 109).
- A change of visibility or of natural size lays the tree out again and
  repaints what moved: a Note shown in a Row, a Label whose text grows, a
  stack child shown or hidden after the layout (item 110).
- A focus ring shows on every look, CYAN fills included (a primary Button,
  an ON Toggle); a Toggle answers the pointer only over its pill, not over
  the empty rest of a wide rect (item 111).
- Keys: Ctrl+Alt is AltGr — its letters and digits are skipped so EVT_CHAR
  brings the character it makes (the euro sign, @); Alt+Space is skipped so
  the frame's system menu opens; the numpad's navigation keys (NumLock off)
  are named like the main ones (item 112).
- Looks: widgets in a stack sit on whole pixels, so their 1 px borders are
  crisp; a Button's caption is 11 px bold with a border of CYAN (or RED) at
  60 %; a Segmented's options are 10 px bold (the approved mockups); the
  README lists the widgets and how to run every test, and the package
  docstring describes what exists (item 113).

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_final_review.py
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


import wx  # noqa: E402

import wxhud  # noqa: E402
from wxhud import painter as painter_module  # noqa: E402
from wxhud.containers import Section, Tabs  # noqa: E402
from wxhud.layout import Column, Row  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, count, differs, ensure_app, paint, press  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Button, Label, Note, Segmented, Toggle  # noqa: E402
from wxhud.window import SurfaceWindow  # noqa: E402

ensure_app()
MP = measuring_painter()
FRAMES = []


class Box(Widget):
    def __init__(self, w, h):
        super().__init__()
        self.natural = (w, h)

    def measure(self, painter, width):
        return self.natural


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


def surface_for(root, size, **kwargs):
    surface = Surface(root, **kwargs)
    surface.resize(*size)
    return surface


def centre(widget):
    x, y, w, h = widget.rect
    return x + w / 2, y + h / 2


def bounds(rect):
    x, y, w, h = rect
    left, top = math.floor(x), math.floor(y)
    return left, top, math.ceil(x + w) - left, math.ceil(y + h) - top


def ink(bmp, rect):
    left, top, w, h = bounds(rect)
    return w * h - count(bmp, (left, top, w, h), T.background, tol=8)


def colour_at(bmp, px, py):
    image = bmp.ConvertToImage()
    return image.GetRed(px, py), image.GetGreen(px, py), image.GetBlue(px, py)


def close(colour, expected, tol=10):
    return all(abs(a - b) <= tol for a, b in zip(colour, expected))


def blend(colour, alpha):
    return tuple(round(b + alpha * (c - b)) for b, c in zip(T.background, colour))


@contextlib.contextmanager
def recording_text():
    """Record (string, size, weight, x, y, align) of every Painter.text call."""
    calls = []
    original = painter_module.Painter.text

    def text(self, x, y, s, size, color, weight=400, align="l"):
        calls.append((s, size, weight, x, y, align))
        return original(self, x, y, s, size, color, weight, align)

    painter_module.Painter.text = text
    try:
        yield calls
    finally:
        painter_module.Painter.text = original


def send_key(window, kind, code, unicode=None, ctrl=False, shift=False, alt=False):
    event = wx.KeyEvent(kind)
    event.SetKeyCode(code)
    if unicode is not None:
        event.SetUnicodeKey(unicode)
    event.SetControlDown(ctrl)
    event.SetShiftDown(shift)
    event.SetAltDown(alt)
    event.SetEventObject(window)
    window.GetEventHandler().ProcessEvent(event)
    return event.GetSkipped()


class Rec(Widget):
    """A focusable widget that logs (key, char) of every key event."""

    focusable = True

    def __init__(self, log):
        super().__init__()
        self.log = log

    def measure(self, painter, width):
        return (40.0, 20.0)

    def on_key(self, event):
        self.log.append((event.key, event.char))
        return True


# 106. pages hidden at layout time ---------------------------------------------------------------
clicks = []
save = Button("Save", on_click=lambda: clicks.append("save"))
heading = Label("Settings page")
status_page = Column(Label("Status page"), padding=12, gap=6)
settings_page = Column(heading, Row(save, Toggle(), gap=8), padding=12, gap=6)
tabs = Tabs([("STATUS", status_page), ("SETTINGS", settings_page)])
surface = surface_for(tabs, (400, 300))
tabs.select(1)
check("a page hidden at layout time is laid out once shown (item 106)", save.rect[2] > 0 and save.rect[3] > 0,
      save.rect)
bmp = paint(surface)
page_top = settings_page.rect[1]
check("... it paints (item 106)", ink(bmp, (0, page_top, 400, 300 - page_top)) > 0)
click(surface, *centre(save))
check("... and takes clicks (item 106)", clicks == ["save"], clicks)
tabs.select(0)
surface.resize(800, 300)
tabs.select(1)
check("a page hidden during a resize comes back at the new width (item 106)", heading.rect[2] > 700, heading.rect)
measured = Tabs([("A", Column(Box(50, 20))), ("B", Column(Box(400, 50)))]).measure(MP, 1000)
check("a hidden page still counts in the Tabs' natural size (item 106)", measured[0] >= 400 and measured[1] >= 50,
      measured)

# 107. arrows bubbling up to the Tabs ---------------------------------------------------------------
toggle = Toggle()
tabs = Tabs([("ONE", Column(toggle, padding=12)), ("TWO", Column(Label("two"), padding=12))])
surface = surface_for(tabs, (300, 200))
surface.focus(toggle)
press(surface, "right")
check("Right with a widget of the page focused does not switch the page (item 107)",
      tabs.index == 0 and surface.focused is toggle, (tabs.index, surface.focused))
surface.focus(tabs)
press(surface, "right")
check("... while the focused header still takes it (item 107)", tabs.index == 1, tabs.index)

# 108. labels at their natural width on Direct2D --------------------------------------------------------
words = ["Start with Windows", "Overlay", "Telemetry", "Game.log", "Group (realtime)", "Passphrase variable",
         "Refresh rate", "Poll interval", "Environment", "Captures folder", "SETTINGS", "STATUS", "ACTIONS",
         "CAPTURES", "Connected", "Disconnected", "Record", "Stop recording", "Open...", "Delete", "Rename",
         "Cutlass Black", "Hurston", "Lorville", "ARMISTICE", "Missile lock", "Quantum", "Hull", "Shields",
         "scdashboard", "Mission", "Events", "Objective", "Deliver cargo", "Port 2942", "LIVE", "PTU", "EPTU",
         "TECH-PREVIEW", "HOTFIX", "AUTO", "Show", "Quit", "Pause", "Resume", "1x", "2x", "4x"]
cut = []
for renderer in ("default", "direct2d"):
    for scale in (1.0, 1.5):
        for weight in (400, 700):
            frame = wx.Frame(None)
            FRAMES.append(frame)
            root = Column(*[Row(Label(word, weight=weight), Toggle(), gap=8) for word in words])
            window = SurfaceWindow(frame, root, renderer=renderer)
            window.SetSize((int(400 * scale), int(len(words) * 22 * scale) + 10))
            window.scale = scale
            with recording_text() as calls:
                window.render_to_bitmap()
            cut += [(renderer, scale, weight, call[0]) for call in calls if call[0] not in words]
check("a Label at its natural width is never cut, on either renderer (item 108)", cut == [], cut[:6])

# 109. text past its widget, and Rows that never shrink ---------------------------------------------------
tabs = Tabs([("Status", Column()), ("Telemetry and Game.log", Column()), ("Group (realtime)", Column())])
surface = surface_for(Board((tabs, 0, 0, 160, 100)), (400, 100))
with recording_text() as calls:
    bmp = paint(surface)
check("tab labels too long for the header end in an ellipsis (item 109)",
      any(call[0].endswith("\u2026") for call in calls), [call[0] for call in calls])
check("... and nothing is drawn right of the Tabs (item 109)", ink(bmp, (161, 0, 239, 30)) == 0,
      ink(bmp, (161, 0, 239, 30)))

title = "Telemetry and Game.log settings for this machine"
section = Section(title, Label("Port"), advanced=(Label("Interval"),))
surface = surface_for(Board((section, 0, 0, 200, 120)), (400, 120))
with recording_text() as calls:
    bmp = paint(surface)
titles = [call for call in calls if call[0].startswith("TELEMETRY")]
links = [call for call in calls if call[0].startswith("ADVANCED")]
if titles and links:
    s, size, weight, x, y, align = titles[0]
    title_right = (x if align == "l" else x - MP.text_width(s, size, weight)) + MP.text_width(s, size, weight)
    ls, lsize, lweight, lx, ly, lalign = links[0]
    link_left = lx - MP.text_width(ls, lsize, lweight) if lalign == "r" else lx
    check("a long Section title ends in an ellipsis before its ADVANCED link (item 109)",
          s.endswith("\u2026") and title_right <= link_left, (s, title_right, link_left))
else:
    check("a long Section title ends in an ellipsis before its ADVANCED link (item 109)", False,
          [call[0] for call in calls])
check("... and nothing is drawn right of the Section (item 109)", ink(bmp, (201, 0, 199, 25)) == 0,
      ink(bmp, (201, 0, 199, 25)))

note = Note("Saved, but the overlay could not be restarted: the port is in use")
surface = surface_for(Board((note, 0, 0, 100, 22)), (600, 22))
bmp = paint(surface)
check("a long Note stays inside its rect (item 109)", ink(bmp, (101, 0, 499, 22)) == 0, ink(bmp, (101, 0, 499, 22)))

label = Label("Read the passphrase from the game profile instead of the environment variable")
row_toggle = Toggle()
surface = surface_for(Board((Row(label, row_toggle, gap=8), 0, 0, 200, 22)), (800, 40))
with recording_text() as calls:
    bmp = paint(surface)
check("a Row too narrow for its children shrinks the long Label (item 109)",
      label.rect[0] + label.rect[2] <= 200 and any(call[0].endswith("\u2026") for call in calls), label.rect)
check("... and the Toggle after it stays inside the Row at its 30 px (item 109)",
      row_toggle.rect[0] + row_toggle.rect[2] <= 200 and row_toggle.rect[2] == 30, row_toggle.rect)
check("... and nothing is drawn right of the Row (item 109)", ink(bmp, (201, 0, 599, 40)) == 0,
      ink(bmp, (201, 0, 599, 40)))

# 110. a change of visibility or natural size lays the tree out again ---------------------------------------
invalidated = []
inline = Note()
state = Label("Off")
root = Column(Row(Label("Start with Windows"), Toggle(), inline, gap=8), Row(Label("Telemetry:"), state, gap=8),
              padding=10, gap=6)
surface = surface_for(root, (400, 120), on_invalidate=invalidated.append)
invalidated.clear()
inline.show("\u2713 saved")
check("a Note shown in a Row gets the room for its text (item 110)", inline.rect[2] > 0, inline.rect)
check("... and the rect that repaints covers it (item 110)",
      any(r[0] <= inline.rect[0] and r[0] + r[2] >= inline.rect[0] + inline.rect[2] and r[2] > 0 for r in invalidated),
      invalidated)
long_state = "Connected to 127.0.0.1:2942 - 19 fps"
state.set_text(long_state)
with recording_text() as calls:
    paint(surface)
check("a Label whose text grows is laid out for it and drawn in full (item 110)", long_state in [c[0] for c in calls],
      [c[0] for c in calls if "Conn" in c[0] or "\u2026" in c[0]])
first, second, third = Box(50, 20), Box(50, 20), Box(50, 20)
second.set_visible(False)
surface = surface_for(Column(first, second, third, gap=4), (200, 200))
second.set_visible(True)
check("a stack child shown after the layout gets its place (item 110)",
      second.rect[3] == 20 and second.rect[1] == 24 and third.rect[1] == 48, (second.rect, third.rect))
top, middle_box, bottom = Box(50, 20), Box(50, 20), Box(50, 20)
surface = surface_for(Column(top, middle_box, bottom, gap=4), (200, 200))
top.set_visible(False)
check("a stack child hidden after the layout gives its place back (item 110)",
      middle_box.rect[1] == 0 and bottom.rect[1] == 24, (middle_box.rect, bottom.rect))

# 111. focus rings on CYAN fills, and a Toggle's hit area ----------------------------------------------------
primary = Button("GO", kind="primary")
surface = surface_for(Board((primary, 20, 20, 60, 22)), (120, 60))
plain = paint(surface)
surface.focus(primary)
check("a focused primary Button shows its focus (item 111)", differs(plain, paint(surface), (20, 20, 60, 22)))
on = Toggle(True)
surface = surface_for(Board((on, 20, 20, 30, 14)), (80, 50))
plain = paint(surface)
surface.focus(on)
focused = paint(surface)
middle = [(px, py) for px in range(27, 43) for py in range(20, 34)]
changed = sum(colour_at(plain, px, py) != colour_at(focused, px, py) for px, py in middle)
check("a focused ON Toggle shows its focus on the pill itself, not only at its corners (item 111)", changed >= 16,
      changed)
flips = []
wide = Toggle(on_change=flips.append)
surface = surface_for(Board((wide, 20, 20, 300, 14)), (340, 50))
click(surface, 250, 27)
check("a click on the empty part of a wide Toggle's rect does nothing (item 111)", flips == [], flips)
click(surface, 35, 27)
check("... while a click on its pill flips it (item 111)", flips == [True], flips)

# 112. AltGr, Alt+Space and the numpad -------------------------------------------------------------------
log = []
rec = Rec(log)
frame = wx.Frame(None)
FRAMES.append(frame)
window = SurfaceWindow(frame, Column(rec))
window.SetSize((200, 100))
window.surface.focus(rec)
skipped = send_key(window, wx.wxEVT_KEY_DOWN, ord("E"), ctrl=True, alt=True)
check("AltGr+E is skipped so EVT_CHAR brings its character (item 112)", skipped and log == [], (skipped, log))
send_key(window, wx.wxEVT_CHAR, 0x20AC, unicode=0x20AC, ctrl=True, alt=True)
check("... and the euro sign it makes reaches the focused widget (item 112)", log == [("char", "\u20ac")], log)
log.clear()
skipped = send_key(window, wx.wxEVT_KEY_DOWN, ord("2"), ctrl=True, alt=True)
check("AltGr+2 is skipped too (the @ of the Spanish layout) (item 112)", skipped and log == [], (skipped, log))
spaced = Toggle()
frame2 = wx.Frame(None)
FRAMES.append(frame2)
window2 = SurfaceWindow(frame2, Column(spaced))
window2.SetSize((200, 100))
window2.surface.focus(spaced)
skipped = send_key(window2, wx.wxEVT_KEY_DOWN, wx.WXK_SPACE, alt=True)
check("Alt+Space is left to the frame's system menu (item 112)", skipped and spaced.value is False,
      (skipped, spaced.value))
numpad = {wx.WXK_NUMPAD_LEFT: "left", wx.WXK_NUMPAD_RIGHT: "right", wx.WXK_NUMPAD_UP: "up",
          wx.WXK_NUMPAD_DOWN: "down", wx.WXK_NUMPAD_HOME: "home", wx.WXK_NUMPAD_END: "end",
          wx.WXK_NUMPAD_PAGEUP: "pageup", wx.WXK_NUMPAD_PAGEDOWN: "pagedown", wx.WXK_NUMPAD_DELETE: "delete"}
wrong = []
for code, name in numpad.items():
    log.clear()
    send_key(window, wx.wxEVT_KEY_DOWN, code)
    if log != [(name, "")]:
        wrong.append((name, list(log)))
check("the numpad's navigation keys are named like the main ones (item 112)", wrong == [], wrong)

# 113. whole pixels, the mockups' type and borders, the docs ------------------------------------------------
reference = Button("Apply")
surface = surface_for(Board((reference, 20, 10, 60, 22)), (120, 40))
crisp = colour_at(paint(surface), 20, 21)
apply_button = Button("Apply")
surface = surface_for(Row(Label("Save it"), apply_button, gap=8, padding=12), (300, 46))
bmp = paint(surface)
left = math.floor(apply_button.rect[0]) - 2
first_ink = next((colour_at(bmp, px, int(apply_button.rect[1] + apply_button.rect[3] / 2))
                  for px in range(left, left + 6)
                  if colour_at(bmp, px, int(apply_button.rect[1] + apply_button.rect[3] / 2)) != T.background), None)
check("a Button after a text-sized sibling has a crisp border, like one on whole pixels (item 113)",
      first_ink is not None and close(first_ink, crisp, tol=8), (apply_button.rect, first_ink, crisp))
check("a normal Button's border is CYAN at 60 %, as in the mockups (item 113)", close(crisp, blend(T.cyan, 0.6)),
      (crisp, blend(T.cyan, 0.6)))
with recording_text() as calls:
    paint(surface_for(Board((Button("APPLY"), 10, 10, 80, 22), (Segmented(["AUTO", "LIVE"]), 10, 40, 120, 22)),
                      (200, 80)))
sizes = {call[0]: call[1:3] for call in calls}
check("a Button's caption is 11 px bold (item 113)", sizes.get("APPLY") == (11, 700), sizes.get("APPLY"))
check("a Segmented's options are 10 px bold (item 113)",
      sizes.get("AUTO") == (10, 700) and sizes.get("LIVE") == (10, 700), (sizes.get("AUTO"), sizes.get("LIVE")))
readme = (ROOT / "README.md").read_text(encoding="utf-8")
listed = ["Label", "Note", "StatusDot", "Bar", "Button", "Toggle", "Segmented", "Tabs", "Section", "Column", "Row",
          "ScrollView", "SurfaceWindow"]
check("the README lists every widget (item 113)", all(name in readme for name in listed),
      [name for name in listed if name not in readme])
check("... and how to run every test file (item 113)",
      all(name in readme for name in ("test_window.py", "test_widgets.py", "test_containers.py"))
      or "tests\\*.py" in readme or "tests/*.py" in readme or "for %f" in readme or "for f in" in readme)
check("the package docstring no longer says the widgets come later (item 113)",
      "later tasks" not in (wxhud.__doc__ or ""), (wxhud.__doc__ or "")[:120])

for frame in FRAMES:
    frame.Destroy()

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
