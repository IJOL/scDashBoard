r"""Edge cases of the wxhud tray icon and the gallery (plan 2 task 6, item
133) that the reviewer's test leaves out — protocol "Before coding a task
item", step 3. These checks pin:

- build_menu with no items at all gives an empty menu; items() raising
  propagates.
- a LEFT_DOWN alone does not activate; only LEFT_UP does.
- two entries with the same label each call their own callback (the
  binding is per entry, never late).
- hide() before show() reaches RemoveIcon; balloon with empty strings
  reaches ShowBalloon with them.
- MenuItem compares equal field by field (dataclass).
- the gallery: make_frame() twice gives independent trees; the delete
  action with a True answer removes the row (the choice this gallery
  makes — the reviewer's test pins nothing about a True answer); the
  rename action opens the rename on its key; the play action runs.

The desktop rule holds: every tray entry point that could put an icon in
the tray, pop a menu or a balloon is a recorder for the whole run, and no
window is ever shown (make_frame builds, never shows). Run from the
repository root:

    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_t6.py
"""

import contextlib
import importlib.util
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
import wx.adv  # noqa: E402

# -- the desktop rule: every tray entry point is a recorder before wxhud's tray is used
TRAY_CALLS = []
_REAL_DESTROY = wx.adv.TaskBarIcon.Destroy


def _recorder(name):
    def fake(self, *args, **kwargs):
        TRAY_CALLS.append((name, args))
        return True
    return fake


for _name in ("SetIcon", "RemoveIcon", "ShowBalloon", "PopupMenu"):
    setattr(wx.adv.TaskBarIcon, _name, _recorder(_name))


def _destroy(self):
    TRAY_CALLS.append(("Destroy", ()))
    return _REAL_DESTROY(self)


wx.adv.TaskBarIcon.Destroy = _destroy

import wxhud  # noqa: E402
from wxhud import HudFrame, MenuItem, Table, Tabs, TrayIcon  # noqa: E402
from wxhud.testing import ensure_app, press  # noqa: E402

ensure_app()

ICONS = []


def make_icon(*args, **kwargs):
    icon = TrayIcon(*args, **kwargs)
    ICONS.append(icon)
    return icon


def calls_of(name):
    return [args for got, args in TRAY_CALLS if got == name]


def taskbar_event(icon, kind):
    event = wx.adv.TaskBarIconEvent(kind, icon)
    icon.ProcessEvent(event)


def click_menu(menu, index):
    entry = menu.GetMenuItems()[index]
    event = wx.CommandEvent(wx.wxEVT_MENU, entry.GetId())
    event.SetEventObject(menu)
    menu.ProcessEvent(event)


GALLERY = ROOT / "examples" / "gallery.py"


def load_gallery():
    spec = importlib.util.spec_from_file_location("wxhud_gallery_agent_t6", GALLERY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def find_table(frame):
    """The one Table in the frame's tree."""
    def walk(widget):
        yield widget
        for child in getattr(widget, "children", ()):
            yield from walk(child)
    window = frame.window
    tables = [w for w in walk(window.surface.root) if isinstance(w, Table)]
    assert len(tables) == 1, tables
    return tables[0]


def select_page_of(frame, table):
    """Select the Tabs page holding `table`, focus the table, Home."""
    def walk(widget, ancestors=()):
        yield widget, ancestors
        for child in getattr(widget, "children", ()):
            yield from walk(child, ancestors + (widget,))
    window = frame.window
    for widget, ancestors in walk(window.surface.root):
        if widget is table:
            for parent, child in zip(ancestors, ancestors[1:] + (table,)):
                if isinstance(parent, Tabs):
                    pages = [page for _label, page in parent.pages]
                    if child in pages:
                        parent.select(pages.index(child))
            break
    surface = window.surface
    surface.focus(table)
    press(surface, "home")
    return surface


# -- build_menu edges --------------------------------------------------------------------------------
def menu_edges():
    icon = make_icon("T", lambda: [])
    menu = icon.build_menu()
    check("build_menu with no items gives an empty menu",
          isinstance(menu, wx.Menu) and len(menu.GetMenuItems()) == 0,
          len(menu.GetMenuItems()))

    def bad():
        raise ValueError("items broke")

    icon = make_icon("T", bad)
    error = None
    try:
        icon.build_menu()
    except ValueError as exc:
        error = exc
    check("items() raising propagates out of build_menu",
          isinstance(error, ValueError), error)

    log = []
    icon = make_icon("T", lambda: [
        MenuItem("Same", lambda: log.append("first")),
        MenuItem("Same", lambda: log.append("second"))])
    menu = icon.build_menu()
    click_menu(menu, 0)
    click_menu(menu, 1)
    check("two entries with the same label each call their own callback",
          log == ["first", "second"], log)


# -- the left click ----------------------------------------------------------------------------------
def left_click_edges():
    activations = []
    icon = make_icon("T", lambda: [], on_activate=lambda: activations.append(1))
    taskbar_event(icon, wx.adv.wxEVT_TASKBAR_LEFT_DOWN)
    check("a LEFT_DOWN alone does not activate", activations == [], activations)
    taskbar_event(icon, wx.adv.wxEVT_TASKBAR_LEFT_UP)
    check("the LEFT_UP after it activates once", activations == [1], activations)


# -- the tray calls -----------------------------------------------------------------------------------
def tray_calls_edges():
    icon = make_icon("T", lambda: [])
    TRAY_CALLS.clear()
    icon.hide()
    check("hide() before show() reaches RemoveIcon", calls_of("RemoveIcon") != [], TRAY_CALLS)
    TRAY_CALLS.clear()
    icon.balloon("", "")
    check("balloon with empty strings reaches ShowBalloon with them",
          calls_of("ShowBalloon") == [("", "")], calls_of("ShowBalloon"))


# -- MenuItem ------------------------------------------------------------------------------------------
def menu_item_edges():
    callback = lambda: None  # noqa: E731
    check("MenuItem compares equal field by field (dataclass)",
          MenuItem("A", callback) == MenuItem("A", callback)
          and MenuItem("A", callback) != MenuItem("B", callback),
          (MenuItem("A", callback), MenuItem("A", callback)))


# -- the gallery ---------------------------------------------------------------------------------------
def gallery_edges():
    module = load_gallery()
    frame1 = module.make_frame()
    frame2 = module.make_frame()
    try:
        check("make_frame() twice gives independent HudFrames",
              isinstance(frame1, HudFrame) and isinstance(frame2, HudFrame)
              and frame1 is not frame2, (type(frame1).__name__, type(frame2).__name__))
        table1, table2 = find_table(frame1), find_table(frame2)
        check("... with independent tables", table1 is not table2, (table1, table2))
        check("... and neither frame is shown",
              not frame1.IsShown() and not frame2.IsShown(),
              (frame1.IsShown(), frame2.IsShown()))

        surface = select_page_of(frame1, table1)
        key = table1.selected
        check("(precondition) Home selected a sample capture", key is not None, key)
        if key is None:
            return

        # the rename action opens the rename on its key
        actions = dict(table1.actions)
        actions["rename"](key)
        check("the rename action opens the rename on its key",
              table1.renaming == key, table1.renaming)
        press(surface, "escape")  # the rename ends, the keyboard stays

        # the play action runs
        actions["play"](key)
        check("the play action runs without raising", True)

        # the delete action with a True answer removes the row (this gallery's
        # choice — the reviewer's test pins nothing about a True answer)
        real_confirm = wxhud.confirm
        wxhud.confirm = lambda *args, **kwargs: True
        try:
            actions["delete"](key)
        finally:
            wxhud.confirm = real_confirm
        check("the delete action with a True answer removes the row",
              table1.selected is None, table1.selected)
    finally:
        frame1.Destroy()
        frame2.Destroy()


section("build_menu edges", menu_edges)
section("left click edges", left_click_edges)
section("tray calls edges", tray_calls_edges)
section("MenuItem edges", menu_item_edges)
section("gallery edges", gallery_edges)

for icon in ICONS:
    try:
        icon.destroy()
    except Exception:  # noqa: BLE001 - already destroyed
        pass

print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")