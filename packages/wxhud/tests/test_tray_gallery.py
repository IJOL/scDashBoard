r"""Acceptance tests for wxhud plan 2 task 6: the tray icon, the gallery in a
HudFrame, and the README.

Written by the reviewer before the task: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong).

Nothing reaches the user's desktop. Before wxhud is imported, every entry
point that could put an icon in the tray, show a menu, a balloon, a window
or a dialog, take the focus or the mouse is a recorder for the whole run:
wx.adv.TaskBarIcon's SetIcon, RemoveIcon, ShowBalloon, PopupMenu and
IsIconInstalled (it answers from the recorded SetIcon / RemoveIcon calls);
TaskBarIcon.Destroy is recorded, then really destroys; every show path of
wx.TopLevelWindow, wx.Frame and wx.Dialog and of the wx dialog classes
(Show, ShowModal, ShowWindowModal, ShowFullScreen, ShowWithoutActivating,
ShowWithEffect, Restore, Maximize, Raise, RequestUserAttention, Iconize);
wx.MessageBox and wx.adv.NotificationMessage.Show; wx.Window's SetFocus,
CaptureMouse and PopupMenu; wxhud.chrome.native_drag; wxhud.confirm and
wxhud.dialog.confirm (a recorder answering False); and through
ctypes.windll the user32 calls ShowWindow, ShowWindowAsync,
SetForegroundWindow, SetActiveWindow, BringWindowToTop, SetFocus,
SetCapture, ReleaseCapture, SendMessage, PostMessage, AnimateWindow,
FlashWindow(Ex) and shell32's Shell_NotifyIcon; SetWindowPos and
SetWindowLongW pass through with any request to show taken out. The test
calls TrayIcon.show() and balloon() only with those recorders in place and
checks what they recorded. No taskbar right-click event is ever processed
(wx's own handler would pop the menu up natively). Every TrayIcon built here
is destroyed at the end. No check touches the clipboard or an OS dialog.

Rules these checks pin:
- tray.MenuItem is a dataclass with the fields label, callback, checked and
  enabled in this order; checked defaults to None and enabled to True.
  The package exports both: wxhud.TrayIcon and wxhud.MenuItem are
  wxhud.tray's own.
- TrayIcon(tooltip, items, on_activate) is a wx.adv.TaskBarIcon; building one
  puts nothing in the tray (SetIcon is not reached).
- build_menu() returns a wx.Menu built from items(): one entry per item, the
  labels (GetItemLabelText) in the list's order and a separator exactly where
  the list has None; checked=True gives a checkable entry that is checked,
  checked=False a checkable entry that is not checked, checked=None a plain
  entry (not checkable); enabled=False gives a disabled entry, enabled=True an
  enabled one.
- An EVT_MENU with an enabled entry's id, delivered as wx delivers a popup
  menu's command (to the menu's own handler first, then, when unhandled, to
  the TaskBarIcon, which wx pushes on the popup window's handler chain),
  calls that item's callback exactly once, with no arguments, and no other
  item's callback. Disabled entries are not clicked (a real menu never sends
  their command), and nothing pins where the handlers are bound or which ids
  the entries get.
- build_menu() is fresh each time: a second call returns another wx.Menu
  object; after items() changes (other labels, other callbacks, a check state
  flipped), a new build_menu() shows the new labels and check state, and its
  entries call the new callbacks, never the old ones.
- CreatePopupMenu() returns a fresh wx.Menu (another object at each call)
  built from items() as it is at that call, whose entries call their items'
  callbacks.
- A wxEVT_TASKBAR_LEFT_UP processed by the icon calls on_activate once, and
  a whole left click (LEFT_DOWN, then LEFT_UP) calls it exactly once; with
  on_activate=None a LEFT_UP raises nothing (nothing reaches stderr or
  sys.last_value).
- With the recorders in place: show(icon) reaches TaskBarIcon.SetIcon once,
  with the tooltip given to the constructor; balloon(title, text) reaches
  ShowBalloon once, with that title and text; hide() reaches RemoveIcon;
  destroy() reaches RemoveIcon, then TaskBarIcon.Destroy exactly once, and no
  RemoveIcon after it. destroy() is final: a second destroy(), and show,
  balloon and hide after it, raise nothing and reach no tray call (a second
  native Destroy corrupts the heap and kills the process at the next idle;
  the Destroy recorder never runs it twice) (item 262).
- examples/gallery.py, loaded from its file, builds no top-level window on
  import; make_frame() returns a wxhud HudFrame and shows nothing (no show
  entry point reached, IsShown() False, WS_VISIBLE clear). Its widget tree
  (the frame's window.surface.root, walked through children) holds the plan
  1 tabs (a Tabs, and a Label, Note, StatusDot, Bar, Button, Toggle,
  Segmented, Section and ScrollView), a TextField that is not masked and is
  no part of a PathField or a Table, a masked TextField (masked is True), a
  PathField, a Slider and a Table. The Table's actions (its actions
  attribute: the (icon name, callback) pairs it was given, as main's Table
  keeps them) include play, rename and delete.
- The gallery's delete asks through confirm: the Table's tab selected, the
  Table focused and Home pressed (the Table selects its first row), the delete
  action called with that row's key calls the confirm recorder exactly once,
  and with the answer False the row stays (Table.select(key) keeps it
  selected). Nothing pins the confirm's texts, its parent, or what a True
  answer does.
- README.md lists every module plan 2 adds (icons.py, clipboard.py,
  textfield.py, pathfield.py, slider.py, table.py, chrome.py, frame.py,
  dialog.py, tray.py: the file name appears, not as part of a longer name)
  and every widget and window class it adds (IconButton, TextField,
  PathField, Slider, Table, TableColumn, Chrome, HudFrame, ConfirmDialog,
  TrayIcon, MenuItem: the name appears inside an inline `code` span outside
  the fenced blocks, as the README lists its widgets).
- Last: no frame or dialog built here is shown, for wx or natively; no wx
  show entry point, wx SetFocus / CaptureMouse / PopupMenu, Win32 call or
  native drag was reached; SetIcon and ShowBalloon were reached only inside
  the test's own show() and balloon() calls, PopupMenu never; no TrayIcon
  built here has a real icon installed (wx's own IsIconInstalled); every
  TrayIcon built here is destroyed.

test_window.py (plan 1) pins "... holding a SurfaceWindow whose root is a
Tabs": in a HudFrame the SurfaceWindow's root is the Chrome, so that check
has to change with this task (a Tabs anywhere in the SurfaceWindow's tree).

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_tray_gallery.py
"""

import contextlib
import ctypes
import dataclasses
import importlib.util
import io
import re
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
    """Run one group of checks; an exception is one FAIL line, never a crash."""
    try:
        body()
    except Exception as error:  # noqa: BLE001 - reported as a failure
        frames = list(traceback.extract_tb(error.__traceback__))
        here = [frame.lineno for frame in frames if Path(frame.filename).name == Path(__file__).name]
        where = f"test line {here[-1]}" if here else ""
        last = frames[-1] if frames else None
        origin = f"{Path(last.filename).name}:{last.lineno}" if last is not None else ""
        check(f"{title}: runs without raising", False,
              f"{type(error).__name__}: {error} ({where}, raised at {origin})")


def finish():
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")


# -- safety nets, before wx and wxhud are imported ---------------------------------------------------
# Win32 calls that could show, raise, activate, focus, capture or drag a window, or touch the tray,
# are recorded, never made.
WIN32_CALLS = []
_USER32 = ctypes.windll.user32
for _name in ("SendMessageW", "SendMessageA", "PostMessageW", "PostMessageA", "ReleaseCapture",
              "SetCapture", "SetFocus", "SetForegroundWindow", "ShowWindow", "ShowWindowAsync",
              "BringWindowToTop", "SetActiveWindow", "AnimateWindow", "FlashWindow", "FlashWindowEx"):
    setattr(_USER32, _name, (lambda name: lambda *args: WIN32_CALLS.append(name) or 0)(_name))
_SHELL32 = ctypes.windll.shell32
for _name in ("Shell_NotifyIconW", "Shell_NotifyIconA"):
    setattr(_SHELL32, _name, (lambda name: lambda *args: WIN32_CALLS.append(name) or 0)(_name))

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

# The test's own reader of native window state (a separate DLL object).
_READER = ctypes.WinDLL("user32")
_READER.GetWindowLongW.restype = ctypes.c_long
_READER.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
_READER.IsWindowVisible.argtypes = [ctypes.c_void_p]


def native_visible(window):
    handle = ctypes.c_void_p(window.GetHandle())
    style = _READER.GetWindowLongW(handle, GWL_STYLE) & 0xFFFFFFFF
    return bool(style & WS_VISIBLE) or bool(_READER.IsWindowVisible(handle))


import wx  # noqa: E402
import wx.adv  # noqa: E402

# No top-level window is ever shown, restored, maximized, raised or run modally.
SHOWN = []
_GUARDED = []
_GUARD_NAMES = ("Show", "ShowModal", "ShowWindowModal", "ShowWindowModalThenDo", "ShowFullScreen",
                "ShowWithoutActivating", "ShowWithEffect", "Restore", "Maximize", "Raise",
                "RequestUserAttention", "Iconize")


def _guard(cls, name):
    _GUARDED.append((cls, name, cls.__dict__.get(name)))

    def fake(self, *args, **kwargs):
        flag = args[0] if args else next(iter(kwargs.values()), True)
        if name in ("Show", "ShowFullScreen") and not flag:
            return False  # hiding a hidden window: nothing changes, wx answers False
        SHOWN.append(f"{type(self).__name__}.{name}")
        return wx.ID_CANCEL if name == "ShowModal" else False

    setattr(cls, name, fake)


for _cls in (wx.TopLevelWindow, wx.Frame, wx.Dialog):
    for _method in _GUARD_NAMES:
        if hasattr(_cls, _method):
            _guard(_cls, _method)
for _module in (wx, wx.adv):  # the dialog classes that define their own ShowModal (MessageDialog, DirDialog...)
    for _cls in list(vars(_module).values()):
        if (isinstance(_cls, type) and issubclass(_cls, wx.TopLevelWindow)
                and _cls not in (wx.TopLevelWindow, wx.Frame, wx.Dialog)):
            for _method in _GUARD_NAMES:
                if _method in _cls.__dict__:
                    _guard(_cls, _method)
wx.MessageBox = lambda *args, **kwargs: SHOWN.append("wx.MessageBox") or wx.CANCEL
wx.adv.NotificationMessage.Show = lambda self, *args, **kwargs: SHOWN.append("NotificationMessage.Show") or False

# The keyboard focus, the mouse capture and window popup menus stay where they are.
WX_CALLS = []
for _cls in (wx.Window, wx.Control, wx.Panel, wx.TopLevelWindow, wx.Frame, wx.Dialog):
    for _method in ("SetFocus", "SetFocusFromKbd", "CaptureMouse", "PopupMenu"):
        if _method in _cls.__dict__:
            setattr(_cls, _method,
                    (lambda label: lambda self, *args, **kwargs: WX_CALLS.append(label) or False)(
                        f"{_cls.__name__}.{_method}"))

# The tray: nothing is ever installed, popped up or ballooned; Destroy is recorded, then real.
TRAY_CALLS = []  # (name, id of the icon, args, kwargs, made inside the test's own show/balloon/hide)
ON_PURPOSE = {"value": False}
RECORDED_INSTALLED = {}  # id of the icon -> whether the recorded SetIcon / RemoveIcon calls leave it in
_TBI = wx.adv.TaskBarIcon
_REAL_IS_INSTALLED = _TBI.IsIconInstalled
_REAL_DESTROY = _TBI.Destroy


def _tray_recorder(name):
    def fake(self, *args, **kwargs):
        TRAY_CALLS.append((name, id(self), args, kwargs, ON_PURPOSE["value"]))
        if name == "SetIcon":
            RECORDED_INSTALLED[id(self)] = True
        elif name == "RemoveIcon":
            RECORDED_INSTALLED[id(self)] = False
        return True

    return fake


for _name in ("SetIcon", "RemoveIcon", "ShowBalloon", "PopupMenu"):
    setattr(_TBI, _name, _tray_recorder(_name))
_TBI.IsIconInstalled = lambda self: RECORDED_INSTALLED.get(id(self), False)
DESTROYED = set()


def _destroy(self):
    TRAY_CALLS.append(("Destroy", id(self), (), {}, ON_PURPOSE["value"]))
    if id(self) in DESTROYED:
        # a second native Destroy corrupts the heap and kills the process at
        # the next idle (wx 3.4): record it, never run it twice
        return None
    DESTROYED.add(id(self))
    return _REAL_DESTROY(self)


_TBI.Destroy = _destroy


@contextlib.contextmanager
def on_purpose():
    """The test's own show / balloon / hide calls: SetIcon and ShowBalloon are expected here."""
    ON_PURPOSE["value"] = True
    try:
        yield
    finally:
        ON_PURPOSE["value"] = False


try:
    import wxhud  # noqa: E402
    from wxhud import chrome as chrome_module  # noqa: E402
    from wxhud import dialog as dialog_module  # noqa: E402
    from wxhud.testing import ensure_app, press  # noqa: E402
    from wxhud.window import SurfaceWindow  # noqa: E402
except Exception as _error:  # noqa: BLE001 - reported as a failure
    check("(precondition) wxhud imports", False, f"{type(_error).__name__}: {_error}")
    finish()

DRAGS = []
chrome_module.native_drag = lambda hwnd, hit: DRAGS.append((int(hwnd), hit))  # never the real one

CONFIRMS = []
CONFIRM_ANSWER = {"value": False}


def _confirm(*args, **kwargs):
    CONFIRMS.append((args, kwargs))
    return CONFIRM_ANSWER["value"]


dialog_module.confirm = _confirm  # before the gallery is imported: a name it imports is this one
wxhud.confirm = _confirm

ensure_app()

try:
    from wxhud import tray as tray_module  # noqa: E402
    TRAY_ERROR = ""
except Exception as _error:  # noqa: BLE001 - reported as a failure
    tray_module = None
    TRAY_ERROR = f"{type(_error).__name__}: {_error}"
TrayIcon = getattr(tray_module, "TrayIcon", None)
MenuItem = getattr(tray_module, "MenuItem", None)
HudFrame = getattr(wxhud, "HudFrame", None)
TextField = getattr(wxhud, "TextField", None)
PathField = getattr(wxhud, "PathField", None)
Slider = getattr(wxhud, "Slider", None)
Table = getattr(wxhud, "Table", None)

SEP = "<separator>"
TOPS = []    # every frame and dialog built here
ICONS = []   # every TrayIcon built here


# -- helpers -----------------------------------------------------------------------------------------
def keep(top):
    TOPS.append(top)
    return top


def make_icon(*args, **kwargs):
    icon = TrayIcon(*args, **kwargs)
    ICONS.append(icon)
    return icon


def quietly(action):
    """Run action() with stderr captured: (the last stderr line or the error, whether anything raised,
    in the call itself or inside a wx event handler it ran)."""
    before = getattr(sys, "last_value", None)
    saved, buffer = sys.stderr, io.StringIO()
    sys.stderr = buffer
    error = None
    try:
        action()
    except Exception as exc:  # noqa: BLE001 - reported by the caller
        error = exc
    finally:
        sys.stderr = saved
    text = buffer.getvalue()
    lines = [line for line in text.splitlines() if line.strip()]
    raised = error is not None or getattr(sys, "last_value", None) is not before or "Traceback" in text
    last = f"{type(error).__name__}: {error}" if error is not None else (lines[-1] if lines else "")
    return last, raised


def shape(menu):
    """The menu's entries in order: each label, or SEP for a separator."""
    return [SEP if entry.IsSeparator() else entry.GetItemLabelText() for entry in menu.GetMenuItems()]


def entry(menu, label):
    return next((e for e in menu.GetMenuItems() if not e.IsSeparator() and e.GetItemLabelText() == label), None)


def click_entry(icon, menu, label):
    """An EVT_MENU with the entry's id, as wx sends a popup menu's command: to the menu's own handler,
    then, unhandled, to the TaskBarIcon. (stderr's last line, whether a handler raised)."""
    found = entry(menu, label)
    if found is None:
        return f"no entry {label!r}", True
    event = wx.CommandEvent(wx.wxEVT_MENU, found.GetId())
    event.SetEventObject(menu)

    def deliver():
        if not menu.ProcessEvent(event):
            icon.ProcessEvent(event)

    return quietly(deliver)


def taskbar_event(icon, kind):
    """A taskbar mouse event processed by the icon; only the left button's, never a right click."""
    assert kind in (wx.adv.wxEVT_TASKBAR_LEFT_DOWN, wx.adv.wxEVT_TASKBAR_LEFT_UP)
    assert kind != wx.adv.wxEVT_TASKBAR_CLICK
    event = wx.adv.TaskBarIconEvent(kind, icon)
    return quietly(lambda: icon.ProcessEvent(event))


def recorder(log, name):
    """A callback taking no arguments that logs its name."""
    return lambda: log.append(name)


def calls_of(icon, start=0):
    return [(name, args, kwargs, purpose) for name, who, args, kwargs, purpose in TRAY_CALLS[start:]
            if who == id(icon)]


def plain_icon():
    image = wx.Image(16, 16)
    image.SetRGB(wx.Rect(0, 0, 16, 16), 0, 200, 255)
    icon = wx.Icon()
    icon.CopyFromBitmap(wx.Bitmap(image))
    return icon


def walk(widget, ancestors=()):
    yield widget, ancestors
    for child in getattr(widget, "children", ()):
        yield from walk(child, ancestors + (widget,))


def wx_descendants(window):
    for child in window.GetChildren():
        yield child
        yield from wx_descendants(child)


def gallery_parts(frame):
    """The frame's SurfaceWindow (its window attribute, else its one SurfaceWindow child) and root."""
    window = getattr(frame, "window", None)
    if not isinstance(window, SurfaceWindow):
        hosts = [child for child in wx_descendants(frame) if isinstance(child, SurfaceWindow)]
        window = hosts[0] if len(hosts) == 1 else None
    return window, (window.surface.root if window is not None else None)


# -- MenuItem and the package's exports ---------------------------------------------------------------------
def menu_item():
    check("MenuItem is a dataclass", dataclasses.is_dataclass(MenuItem), MenuItem)
    names = [field.name for field in dataclasses.fields(MenuItem)] if dataclasses.is_dataclass(MenuItem) else []
    check("... with the fields label, callback, checked, enabled in this order",
          names == ["label", "callback", "checked", "enabled"], names)
    plain = MenuItem("Show", lambda: None)
    check("... checked defaults to None and enabled to True", plain.checked is None and plain.enabled is True,
          (plain.checked, plain.enabled))
    check("wxhud exports TrayIcon and MenuItem, wxhud.tray's own",
          getattr(wxhud, "TrayIcon", None) is TrayIcon and getattr(wxhud, "MenuItem", None) is MenuItem,
          (getattr(wxhud, "TrayIcon", None), getattr(wxhud, "MenuItem", None)))


# -- build_menu ----------------------------------------------------------------------------------------------
LOG = []
STATE = {}


def first_items():
    return [MenuItem("Show window", recorder(LOG, "show")),
            None,
            MenuItem("Telemetry", recorder(LOG, "telemetry"), checked=True),
            MenuItem("Group", recorder(LOG, "group"), checked=False),
            MenuItem("Overlay", recorder(LOG, "overlay"), True, False),
            MenuItem("Replay", recorder(LOG, "replay"), enabled=False),
            None,
            MenuItem("Quit", recorder(LOG, "quit"))]


def build_menu():
    STATE["items"] = first_items()
    start = len(TRAY_CALLS)
    icon = make_icon("SCDASHBOARD", lambda: STATE["items"], on_activate=lambda: None)
    check("TrayIcon is a wx.adv.TaskBarIcon", isinstance(icon, wx.adv.TaskBarIcon), type(icon).__mro__)
    check("... and building one puts nothing in the tray (SetIcon not reached)",
          [c[0] for c in calls_of(icon, start) if c[0] in ("SetIcon", "ShowBalloon", "PopupMenu")] == [],
          calls_of(icon, start))
    STATE["icon"] = icon
    menu = icon.build_menu()
    check("build_menu() returns a wx.Menu", isinstance(menu, wx.Menu), type(menu))
    got = shape(menu)
    check("build_menu() gives the labels in the list's order and a separator exactly where None is",
          got == ["Show window", SEP, "Telemetry", "Group", "Overlay", "Replay", SEP, "Quit"], got)

    def state(label):
        found = entry(menu, label)
        if found is None:
            return None
        return (found.IsCheckable(), found.IsCheckable() and found.IsChecked(), found.IsEnabled())

    states = {label: state(label) for label in ("Show window", "Telemetry", "Group", "Overlay", "Replay", "Quit")}
    check("checked=True gives a checkable entry with its check mark (Telemetry, and the disabled Overlay)",
          all(states[label] is not None and states[label][:2] == (True, True) for label in ("Telemetry", "Overlay")),
          states)
    check("checked=False gives a checkable entry without its check mark (Group)",
          states["Group"] is not None and states["Group"][:2] == (True, False), states)
    check("checked=None gives a plain entry, not checkable (Show window, Replay, Quit)",
          all(states[label] is not None and states[label][0] is False for label in ("Show window", "Replay", "Quit")),
          states)
    check("enabled=False gives a disabled entry (Overlay, Replay)",
          all(states[label] is not None and states[label][2] is False for label in ("Overlay", "Replay")), states)
    check("... and enabled=True an enabled one (Show window, Telemetry, Group, Quit)",
          all(states[label] is not None and states[label][2] is True
              for label in ("Show window", "Telemetry", "Group", "Quit")), states)
    STATE["menu"] = menu


def menu_events():
    icon, menu = STATE["icon"], STATE["menu"]
    for label, name in (("Show window", "show"), ("Telemetry", "telemetry"), ("Group", "group"), ("Quit", "quit")):
        LOG.clear()
        line, raised = click_entry(icon, menu, label)
        check(f"an EVT_MENU with the id of {label!r} calls its callback once, with no arguments, and no other",
              LOG == [name] and not raised, (LOG, line))


def fresh_menus():
    icon = STATE["icon"]
    first = STATE["menu"]
    second = icon.build_menu()
    check("a second build_menu() returns another wx.Menu object", isinstance(second, wx.Menu) and second is not first,
          (first, second))
    STATE["items"] = [MenuItem("Hide window", recorder(LOG, "hide")),
                      MenuItem("Telemetry", recorder(LOG, "telemetry off"), checked=False),
                      None,
                      MenuItem("Exit", recorder(LOG, "exit"))]
    third = icon.build_menu()
    got = shape(third)
    check("after items() changes, a fresh build_menu() shows the new labels and separators",
          got == ["Hide window", "Telemetry", SEP, "Exit"], got)
    telemetry = entry(third, "Telemetry")
    check("... and the new check state (Telemetry now checkable and unchecked)",
          telemetry is not None and telemetry.IsCheckable() and not telemetry.IsChecked(),
          telemetry and (telemetry.IsCheckable(), telemetry.IsChecked()))
    for label, name in (("Hide window", "hide"), ("Telemetry", "telemetry off"), ("Exit", "exit")):
        LOG.clear()
        line, raised = click_entry(icon, third, label)
        check(f"... and its {label!r} entry calls the new callback once, never an old one",
              LOG == [name] and not raised, (LOG, line))
    STATE["keep"] = (first, second, third)


def popup_menus():
    icon = STATE["icon"]
    STATE["items"] = [MenuItem("Open", recorder(LOG, "open")), None, MenuItem("Close", recorder(LOG, "close"))]
    popup = icon.CreatePopupMenu()
    got = shape(popup) if isinstance(popup, wx.Menu) else None
    check("CreatePopupMenu() returns a wx.Menu built from items() as it is now",
          got == ["Open", SEP, "Close"], (type(popup), got))
    STATE["items"] = [MenuItem("Open", recorder(LOG, "open")), MenuItem("Pause", recorder(LOG, "pause"), checked=True),
                      None, MenuItem("Close", recorder(LOG, "close"))]
    again = icon.CreatePopupMenu()
    got_again = shape(again) if isinstance(again, wx.Menu) else None
    check("... a fresh one at each call: another object, with the items of that call",
          again is not popup and got_again == ["Open", "Pause", SEP, "Close"], (popup, again, got_again))
    for menu, label, name in ((popup, "Close", "close"), (again, "Pause", "pause")):
        LOG.clear()
        line, raised = click_entry(icon, menu, label)
        check(f"... whose {label!r} entry calls its callback once and no other", LOG == [name] and not raised,
              (LOG, line))
    STATE["keep_popups"] = (popup, again)


# -- the left click --------------------------------------------------------------------------------------------
def left_click():
    activations = []
    icon = make_icon("SCDASHBOARD", lambda: [], on_activate=recorder(activations, "activate"))
    line, raised = taskbar_event(icon, wx.adv.wxEVT_TASKBAR_LEFT_UP)
    check("a wxEVT_TASKBAR_LEFT_UP calls on_activate once", activations == ["activate"] and not raised,
          (activations, line))
    activations.clear()
    line_down, raised_down = taskbar_event(icon, wx.adv.wxEVT_TASKBAR_LEFT_DOWN)
    line_up, raised_up = taskbar_event(icon, wx.adv.wxEVT_TASKBAR_LEFT_UP)
    check("a whole left click (LEFT_DOWN, then LEFT_UP) calls on_activate exactly once",
          activations == ["activate"] and not raised_down and not raised_up, (activations, line_down, line_up))
    silent = make_icon("SCDASHBOARD", lambda: [])
    line, raised = taskbar_event(silent, wx.adv.wxEVT_TASKBAR_LEFT_UP)
    check("with on_activate=None, a LEFT_UP raises nothing", not raised, line)


# -- show, balloon, hide, destroy (recorders only) ---------------------------------------------------------------
def show_hide_destroy():
    tooltip = "SCDASHBOARD \u00b7 LIVE"
    icon = make_icon(tooltip, lambda: [MenuItem("Quit", lambda: None)])
    picture = plain_icon()
    start = len(TRAY_CALLS)
    with on_purpose():
        icon.show(picture)
    sets = [c for c in calls_of(icon, start) if c[0] == "SetIcon"]
    tips = [(args[1] if len(args) > 1 else kwargs.get("tooltip")) for _n, args, kwargs, _p in sets]
    check("show(icon) reaches TaskBarIcon.SetIcon once, with the constructor's tooltip (recorder)",
          len(sets) == 1 and tips == [tooltip], (len(sets), tips))

    start = len(TRAY_CALLS)
    with on_purpose():
        icon.balloon("Still running", "SCDASHBOARD keeps running in the tray")
    balloons = [c for c in calls_of(icon, start) if c[0] == "ShowBalloon"]
    texts = [((args[0] if args else kwargs.get("title")), (args[1] if len(args) > 1 else kwargs.get("text")))
             for _n, args, kwargs, _p in balloons]
    check("balloon(title, text) reaches ShowBalloon once, with that title and text (recorder)",
          texts == [("Still running", "SCDASHBOARD keeps running in the tray")], texts)

    start = len(TRAY_CALLS)
    with on_purpose():
        icon.hide()
    removes = [c for c in calls_of(icon, start) if c[0] == "RemoveIcon"]
    check("hide() reaches RemoveIcon (recorder)", len(removes) >= 1, calls_of(icon, start))

    doomed = make_icon(tooltip, lambda: [])
    with on_purpose():
        doomed.show(picture)
    start = len(TRAY_CALLS)
    STATE.setdefault("real_installed", []).append(bool(_REAL_IS_INSTALLED(doomed)))
    doomed.destroy()
    names = [c[0] for c in calls_of(doomed, start)]
    destroys = [i for i, name in enumerate(names) if name == "Destroy"]
    removes = [i for i, name in enumerate(names) if name == "RemoveIcon"]
    check("destroy() removes the icon, then destroys: RemoveIcon before Destroy, Destroy exactly once, "
          "no RemoveIcon after it",
          len(destroys) == 1 and removes != [] and max(removes) < destroys[0], names)

    # destroy() is final: Quit from the tray menu and the frame's close path may
    # both tear the tray down, and a second native Destroy kills the process
    start = len(TRAY_CALLS)
    last, raised = quietly(lambda: doomed.destroy())
    names = [c[0] for c in calls_of(doomed, start)]
    check("a second destroy() raises nothing and reaches no tray call: TaskBarIcon.Destroy is never "
          "reached twice (item 262)", not raised and names == [], (names, last))
    start = len(TRAY_CALLS)
    outcomes = []
    for name, action in (("show", lambda: doomed.show(picture)),
                         ("balloon", lambda: doomed.balloon("Late", "after destroy")),
                         ("hide", lambda: doomed.hide())):
        with on_purpose():
            outcomes.append((name,) + quietly(action))
    names = [c[0] for c in calls_of(doomed, start)]
    check("... and after destroy() show, balloon and hide raise nothing and reach no tray call (item 262)",
          names == [] and not any(raised for _n, _l, raised in outcomes), (names, outcomes))


# -- the gallery -------------------------------------------------------------------------------------------------
GALLERY = ROOT / "examples" / "gallery.py"
PLAN1 = ("Tabs", "Label", "Note", "StatusDot", "Bar", "Button", "Toggle", "Segmented", "Section", "ScrollView")


def gallery():
    before = {top.GetHandle() for top in wx.GetTopLevelWindows()}
    shown_before = len(SHOWN)
    spec = importlib.util.spec_from_file_location("wxhud_gallery_under_test", GALLERY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    new = [type(top).__name__ for top in wx.GetTopLevelWindows() if top.GetHandle() not in before]
    for top in wx.GetTopLevelWindows():
        if top.GetHandle() not in before:
            keep(top)
    check("importing examples/gallery.py builds no top-level window and shows nothing",
          new == [] and SHOWN[shown_before:] == [], (new, SHOWN[shown_before:]))
    make_frame = getattr(module, "make_frame", None)
    check("(precondition) examples/gallery.py has make_frame()", callable(make_frame))
    if not callable(make_frame):
        return
    shown_before = len(SHOWN)
    frame = keep(make_frame())
    check("make_frame() returns a wxhud HudFrame", HudFrame is not None and isinstance(frame, HudFrame),
          type(frame).__mro__)
    shown_now = SHOWN[shown_before:]
    is_top = isinstance(frame, wx.TopLevelWindow)
    check("make_frame() shows nothing: no show entry point reached, IsShown() False, WS_VISIBLE clear",
          is_top and shown_now == [] and not frame.IsShown() and not native_visible(frame),
          (shown_now, is_top and frame.IsShown(), is_top and native_visible(frame)))
    window, root = gallery_parts(frame)
    check("(precondition) the gallery frame has one SurfaceWindow with a widget tree", root is not None, window)
    if root is None:
        return
    nodes = list(walk(root))
    kinds = {type(widget).__name__ for widget, _a in nodes} | {
        base.__name__ for widget, _a in nodes for base in type(widget).__mro__}
    missing = [name for name in PLAN1 if name not in kinds]
    check("the gallery still holds the plan 1 tabs: a Tabs, and a Label, Note, StatusDot, Bar, Button, Toggle, "
          "Segmented, Section and ScrollView", missing == [], missing)

    def inside_composite(ancestors):
        return any((PathField is not None and isinstance(a, PathField)) or (Table is not None and isinstance(a, Table))
                   for a in ancestors)

    fields = [(w, a) for w, a in nodes if TextField is not None and isinstance(w, TextField)]
    plain = [w for w, a in fields if getattr(w, "masked", False) is not True and not inside_composite(a)]
    masked = [w for w, a in fields if getattr(w, "masked", False) is True]
    check("the gallery's tree holds a TextField of its own (not masked, no part of a PathField or a Table)",
          plain != [], [(type(w).__name__, getattr(w, "masked", None), [type(x).__name__ for x in a][-3:])
                        for w, a in fields])
    check("... a masked TextField", masked != [], [getattr(w, "masked", None) for w, _a in fields])
    for name, cls in (("PathField", PathField), ("Slider", Slider), ("Table", Table)):
        check(f"... a {name}", cls is not None and any(isinstance(w, cls) for w, _a in nodes), sorted(kinds)[:40])
    tables = [(w, a) for w, a in nodes if Table is not None and isinstance(w, Table)]
    if not tables:
        check("(precondition) the gallery holds a Table for its actions", False)
        return
    table, ancestors = tables[0]
    actions = list(getattr(table, "actions", ()) or ())
    icon_names = [name for name, _callback in actions]
    check("... whose actions include play, rename and delete",
          all(name in icon_names for name in ("play", "rename", "delete")), icon_names)
    delete = next((callback for name, callback in actions if name == "delete"), None)
    if delete is None:
        check("(precondition) the gallery's Table has a delete action", False, icon_names)
        return
    # bring the Table's page forward, focus it, and let Home pick its first row's key
    path = list(ancestors) + [table]
    tabs_cls = getattr(wxhud, "Tabs", None)
    for parent, child in zip(path, path[1:]):
        if tabs_cls is not None and isinstance(parent, tabs_cls):
            pages = [page for _label, page in getattr(parent, "pages", [])] or list(parent.children)
            if child in pages:
                parent.select(pages.index(child))
    surface = window.surface
    surface.focus(table)
    press(surface, "home")
    key = table.selected
    check("(precondition) with its tab selected and the Table focused, Home selects a sample capture",
          key is not None, (key, type(surface.focused).__name__))
    if key is None:
        return
    CONFIRMS.clear()
    CONFIRM_ANSWER["value"] = False
    shown_before = len(SHOWN)
    delete(key)
    wx.GetApp().ProcessPendingEvents()  # a delete scheduled with wx.CallAfter runs now
    check("the gallery's delete action asks through confirm, exactly once", len(CONFIRMS) == 1,
          (CONFIRMS, SHOWN[shown_before:]))
    table.select(key)
    check("... and with the answer False the row stays", table.selected == key, (key, table.selected))


# -- the README --------------------------------------------------------------------------------------------------
MODULES = ("icons", "clipboard", "textfield", "pathfield", "slider", "table", "chrome", "frame", "dialog", "tray")
CLASSES = ("IconButton", "TextField", "PathField", "Slider", "Table", "TableColumn", "Chrome", "HudFrame",
           "ConfirmDialog", "TrayIcon", "MenuItem")


def readme():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    missing = [name + ".py" for name in MODULES if not re.search(r"(?<!\w)" + name + r"\.py(?!\w)", text)]
    check("README.md lists every module plan 2 adds", missing == [], missing)
    prose = re.sub(r"```.*?```", "", text, flags=re.S)
    spans = re.findall(r"`([^`\n]+)`", prose)
    missing = [name for name in CLASSES if not any(re.search(r"(?<!\w)" + name + r"(?!\w)", s) for s in spans)]
    check("README.md lists every widget and window class plan 2 adds, each in a `code` span", missing == [], missing)


# -- cleanup and nothing shown ------------------------------------------------------------------------------------
def destroy_icons():
    for icon in ICONS:
        if id(icon) in DESTROYED:
            continue
        STATE.setdefault("real_installed", []).append(bool(_REAL_IS_INSTALLED(icon)))
        quietly(lambda: icon.destroy())
        if id(icon) not in DESTROYED:  # a destroy() that never reached Destroy: the test cleans up itself
            _destroy(icon)
            STATE.setdefault("leaked", []).append(type(icon).__name__)


def nothing_shown():
    tops = [top for top in TOPS if top]
    handles = {top.GetHandle() for top in tops}
    tops += [top for top in wx.GetTopLevelWindows() if top and top.GetHandle() not in handles]
    shown = [top.GetTitle() or type(top).__name__ for top in tops if top.IsShown()]
    native = [top.GetTitle() or type(top).__name__ for top in tops if native_visible(top)]
    check(f"no frame or dialog built here is shown: IsShown() is False for all {len(tops)}", shown == [], shown)
    check("... and none is natively visible (WS_VISIBLE clear)", native == [], native)
    check("nothing called a wx show, restore, maximize, raise, modal or message entry point", SHOWN == [], SHOWN)
    check("nothing called wx SetFocus, CaptureMouse or a window's PopupMenu", WX_CALLS == [], WX_CALLS)
    check("nothing called a Win32 show, activate, focus, capture, message or tray function through ctypes.windll",
          WIN32_CALLS == [], WIN32_CALLS)
    check("no native drag ran", DRAGS == [], DRAGS)
    stray = [(name, args) for name, _who, args, _kw, purpose in TRAY_CALLS
             if name in ("SetIcon", "ShowBalloon") and not purpose]
    check("SetIcon and ShowBalloon were reached only inside the test's own show() and balloon()", stray == [], stray)
    popups = [name for name, *_rest in TRAY_CALLS if name == "PopupMenu"]
    check("TaskBarIcon.PopupMenu was never reached", popups == [], len(popups))
    installed = STATE.get("real_installed", [])
    check(f"no TrayIcon built here has a real icon installed (wx's IsIconInstalled, {len(installed)} asked)",
          not any(installed), installed)
    check(f"every TrayIcon built here ({len(ICONS)}) is destroyed by its own destroy()",
          all(id(icon) in DESTROYED for icon in ICONS) and not STATE.get("leaked"), STATE.get("leaked"))


if TrayIcon is None or MenuItem is None:
    check("wxhud.tray imports and has TrayIcon and MenuItem", False, TRAY_ERROR or (TrayIcon, MenuItem))
else:
    section("MenuItem and the exports", menu_item)
    section("build_menu", build_menu)
    if "menu" in STATE:
        section("EVT_MENU", menu_events)
        section("fresh menus", fresh_menus)
        section("CreatePopupMenu", popup_menus)
    section("left click", left_click)
    section("show, balloon, hide, destroy", show_hide_destroy)
section("gallery", gallery)
section("README", readme)
section("TrayIcon cleanup", destroy_icons)
section("nothing shown", nothing_shown)

for _ in range(8):  # a check that failed may have left a wx capture behind
    if wx.Window.GetCapture() is None:
        break
    wx.Window.GetCapture().ReleaseMouse()
for top in reversed(TOPS):
    if top:
        top.Destroy()
for cls, name, own in reversed(_GUARDED):
    if own is None:
        delattr(cls, name)
    else:
        setattr(cls, name, own)

finish()
