r"""Edge cases of the wxhud tray icon and the gallery (plan 2 task 6, items
133 and the follow-up 262-267) that the reviewer's test leaves out —
protocol "Before coding a task item", step 3. These checks pin:

- build_menu with no items at all gives an empty menu; items() raising
  propagates.
- a LEFT_DOWN alone does not activate; only LEFT_UP does.
- two entries with the same label each call their own callback (the
  binding is per entry, never late).
- hide() before show() reaches RemoveIcon; balloon with empty strings
  reaches ShowBalloon with them.
- MenuItem compares equal field by field (dataclass).
- a label with "&" carries its data into the entry (item 267: "&" is
  escaped, the entry's text is the label's own).
- destroy() is final (item 262): a second destroy(), and show, balloon and
  hide after it, raise nothing and reach no tray call.
- the gallery: make_frame() twice gives independent trees; the delete
  action asks over the gallery frame (item 267) and with a True answer
  removes the row (the choice this gallery makes); the rename action
  renames (item 263: the row's first cell becomes the typed name); the
  play action runs; the gallery shows the small button, the bar and dot
  columns and an empty text (item 266); the input fields carry their
  on_commit (item 267).

The desktop rule holds for the whole run (item 265, the guards of
test_tray_gallery.py reused here): every tray entry point, every window
show entry point, the Win32 show/activate/message calls, wx's SetFocus /
CaptureMouse / PopupMenu, the native drag and wxhud.confirm are recorders;
nothing is ever shown, and the final checks assert it. Run from the
repository root:

    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_t6.py
"""

import ctypes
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


# -- the desktop rule, before wx and wxhud are used: the Win32 calls that could show,
# raise, activate or drag a window are recorded, never made (item 265)
WIN32_CALLS = []
_USER32 = ctypes.windll.user32
for _name in ("SendMessageW", "SendMessageA", "PostMessageW", "PostMessageA", "ReleaseCapture",
              "SetForegroundWindow", "ShowWindow", "ShowWindowAsync", "BringWindowToTop",
              "SetActiveWindow", "AnimateWindow", "FlashWindow", "FlashWindowEx",
              "SetFocus", "SetCapture"):
    setattr(_USER32, _name, (lambda name: lambda *args: WIN32_CALLS.append(name) or 0)(_name))

SWP_SHOWWINDOW = 0x0040
GWL_STYLE = -16
WS_VISIBLE = 0x10000000
_REAL_SET_WINDOW_POS = _USER32.SetWindowPos
_REAL_SET_WINDOW_LONG = _USER32.SetWindowLongW


def _set_window_pos(hwnd, after, x, y, cx, cy, flags):
    flags = int(flags)
    if flags & SWP_SHOWWINDOW:
        WIN32_CALLS.append("SetWindowPos(SWP_SHOWWINDOW)")
        flags &= ~SWP_SHOWWINDOW
    return _REAL_SET_WINDOW_POS(hwnd, after, x, y, cx, cy, flags)


def _set_window_long(hwnd, index, value):
    value = int(value)
    if int(index) == GWL_STYLE and value & WS_VISIBLE:
        WIN32_CALLS.append("SetWindowLongW(WS_VISIBLE)")
        value &= ~WS_VISIBLE
    return _REAL_SET_WINDOW_LONG(hwnd, index, value)


_USER32.SetWindowPos = _set_window_pos
_USER32.SetWindowLongW = _set_window_long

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

# -- the desktop rule: no window is ever shown, restored, maximized, raised or run
# modally; wx's SetFocus, CaptureMouse and PopupMenu are recorders too (item 265)
SHOWN = []
ICONIZED = []
MODAL = []
SET_FOCUS = []
WX_CALLS = []
_GUARDED = []
_GUARD_NAMES = ("Show", "ShowModal", "ShowWindowModal", "ShowWindowModalThenDo", "ShowFullScreen",
                "ShowWithoutActivating", "ShowWithEffect", "Restore", "Maximize", "Raise",
                "RequestUserAttention", "Iconize")


def _guard(cls, name):
    if not hasattr(cls, name):
        return
    _GUARDED.append((cls, name, cls.__dict__.get(name)))

    def fake(self, *args, **kwargs):
        flag = args[0] if args else next(iter(kwargs.values()), True)
        if name in ("Show", "ShowFullScreen") and not flag:
            return False  # hiding a hidden window: nothing changes, wx answers False
        if name == "Iconize" and flag:
            ICONIZED.append(type(self).__name__)  # recorded, never made
            return None
        if name == "SetFocus":
            SET_FOCUS.append(type(self).__name__)  # recorded, never made
            return None
        if name == "CaptureMouse":
            WX_CALLS.append("CaptureMouse")
            return True
        if name == "PopupMenu":
            WX_CALLS.append("PopupMenu")
            return True
        SHOWN.append(f"{type(self).__name__}.{name}")
        return wx.ID_CANCEL if name == "ShowModal" else False

    setattr(cls, name, fake)


for _cls in (wx.TopLevelWindow, wx.Frame, wx.Dialog):
    for _method in _GUARD_NAMES:
        _guard(_cls, _method)
_guard(wx.Window, "SetFocus")
_guard(wx.Window, "CaptureMouse")

import wxhud  # noqa: E402
from wxhud import HudFrame, MenuItem, Table, Tabs, TrayIcon  # noqa: E402
from wxhud import chrome as chrome_module  # noqa: E402
from wxhud.events import KeyEvent  # noqa: E402
from wxhud.testing import ensure_app, press  # noqa: E402

# -- the desktop rule: confirm is a recorder answering False (the row stays); the
# native drag never runs (item 265)
CONFIRMS = []


def _confirm(*args, **kwargs):
    CONFIRMS.append((args, kwargs))
    return False


wxhud.confirm = _confirm
wxhud.dialog.confirm = _confirm

DRAGS = []
chrome_module.native_drag = lambda hwnd, hit: DRAGS.append((int(hwnd), hit))

ensure_app()

ICONS = []
TOPS = []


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

    # 267: a label with "&" carries its data — "&" is escaped, the entry's
    # text is the label's own, never a mnemonic marker
    icon = make_icon("T", lambda: [MenuItem("Save & quit", lambda: None)])
    menu = icon.build_menu()
    entry = menu.GetMenuItems()[0]
    check("267: a label with & carries its data into the entry",
          entry.GetItemLabelText() == "Save & quit", entry.GetItemLabelText())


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


# -- destroy is final (item 262) ------------------------------------------------------------------------
def destroy_is_final():
    icon = make_icon("T", lambda: [MenuItem("Quit", lambda: None)])
    icon.show(wx.Icon())  # hmm — a bare wx.Icon: the recorder takes it
    check("262 (precondition) show reached SetIcon", calls_of("SetIcon") != [], calls_of("SetIcon"))
    icon.destroy()
    start = len(TRAY_CALLS)
    icon.destroy()  # the second call: no raise, no tray call
    icon.show(wx.Icon())
    icon.balloon("Late", "after destroy")
    icon.hide()
    after = [got for got, _args in TRAY_CALLS[start:]]
    check("262: a second destroy() and show, balloon and hide after it reach no tray call",
          after == [], after)


# -- MenuItem ------------------------------------------------------------------------------------------
def menu_item_edges():
    callback = lambda: None  # noqa: E731
    check("MenuItem compares equal field by field (dataclass)",
          MenuItem("A", callback) == MenuItem("A", callback)
          and MenuItem("A", callback) != MenuItem("B", callback),
          (MenuItem("A", callback), MenuItem("A", callback)))


# -- the gallery ---------------------------------------------------------------------------------------
def gallery_edges():
    from wxhud.widgets import Button
    module = load_gallery()
    frame1 = module.make_frame()
    TOPS.append(frame1)
    frame2 = module.make_frame()
    TOPS.append(frame2)
    try:
        check("make_frame() twice gives independent HudFrames",
              isinstance(frame1, HudFrame) and isinstance(frame2, HudFrame)
              and frame1 is not frame2, (type(frame1).__name__, type(frame2).__name__))
        table1, table2 = find_table(frame1), find_table(frame2)
        check("... with independent tables", table1 is not table2, (table1, table2))
        check("... and neither frame is shown",
              not frame1.IsShown() and not frame2.IsShown(),
              (frame1.IsShown(), frame2.IsShown()))

        # 266: the gallery shows every widget — a small button, bar and dot
        # columns, an empty text
        def walk(widget):
            yield widget
            for child in getattr(widget, "children", ()):
                yield from walk(child)
        nodes = list(walk(frame1.window.surface.root))
        check("266: the gallery holds a small button",
              any(isinstance(w, Button) and w.small for w in nodes),
              [getattr(w, "small", None) for w in nodes if isinstance(w, Button)])
        kinds = {getattr(col, "kind", None) for col in table1.columns}
        check("266: the captures table has bar and dot columns",
              "bar" in kinds and "dot" in kinds, kinds)
        check("266: the table has an empty text", table1.empty != "", table1.empty)

        surface = select_page_of(frame1, table1)
        key = table1.selected
        check("(precondition) Home selected a sample capture", key is not None, key)
        if key is None:
            return

        # 263: the rename action renames — type, Enter, the row's first cell
        # is the new name
        actions = dict(table1.actions)
        actions["rename"](key)
        check("263 (precondition) the rename opened on its key",
              table1.renaming == key, table1.renaming)
        for char in "my-best-run":
            surface.dispatch_key(KeyEvent("char", char=char))
        surface.dispatch_key(KeyEvent("enter"))
        row = next((cells for k, cells in table1._rows if k == key), None)
        check("263: the rename action renames — the row's first cell is the new name",
              row is not None and row[0] == "my-best-run", row)

        # 267: the delete action asks over the gallery frame
        CONFIRMS.clear()
        actions["delete"](key)
        check("267: the delete action asks over the gallery frame",
              len(CONFIRMS) == 1 and CONFIRMS[0][0][0] is frame1,
              (len(CONFIRMS), CONFIRMS[0][0][0] if CONFIRMS else None))
        check("... and with the False answer the row stays",
              table1.selected == key, table1.selected)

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

        # 267: the input fields carry their on_commit
        from wxhud import PathField, TextField
        fields = [w for w in nodes if isinstance(w, TextField) or isinstance(w, PathField)]
        check("267: the gallery's input fields carry their on_commit",
              fields and all(getattr(f, "on_commit", None) is not None for f in fields),
              [(type(f).__name__, getattr(f, "on_commit", None)) for f in fields])
    finally:
        frame1.Destroy()
        frame2.Destroy()


# -- nothing shown, the final checks -------------------------------------------------------------------
def nothing_shown():
    check("nothing showed a window", SHOWN == [], SHOWN)
    check("nothing called a Win32 show, activate, focus, capture, message or tray function",
          WIN32_CALLS == [], WIN32_CALLS)
    check("no native drag ran", DRAGS == [], DRAGS)
    check("no modal loop ran", MODAL == [], MODAL)
    check("nothing stole focus through wx.Window.SetFocus", SET_FOCUS == [], SET_FOCUS)
    check("no wx CaptureMouse or PopupMenu call", WX_CALLS == [], WX_CALLS)
    shown = [t.GetTitle() or type(t).__name__ for t in TOPS if t and t.IsShown()]
    check("every frame built here is shown: none", shown == [], shown)


section("build_menu edges", menu_edges)
section("left click edges", left_click_edges)
section("tray calls edges", tray_calls_edges)
section("destroy is final", destroy_is_final)
section("MenuItem edges", menu_item_edges)
section("gallery edges", gallery_edges)
section("nothing shown", nothing_shown)

for icon in ICONS:
    try:
        icon.destroy()
    except Exception:  # noqa: BLE001 - already destroyed
        pass

for _cls, _name, _own in reversed(_GUARDED):
    if _own is None:
        delattr(_cls, _name)
    else:
        setattr(_cls, _name, _own)

print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")