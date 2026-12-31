r"""Tests for the main window (helpers.ui.main_window): STATUS, SETTINGS and
CAPTURES in a wxhud HudFrame, and the tray icon.

Run from the project root:  .venv\Scripts\python.exe tests\test_main_window.py

Plan 4, Task 6. Nothing reaches the user's desktop. Before wx and wxhud are
imported, every entry point that could show, raise or activate a window, put
an icon in the tray, pop up a menu or a balloon, take the focus or the
mouse, or drag a window is a recorder, as packages/wxhud/tests/
test_tray_gallery.py does. That covers the show paths of wx's top-level
windows and dialogs, TaskBarIcon's SetIcon, RemoveIcon, ShowBalloon,
PopupMenu and Destroy (recorded, then really destroyed once), the user32
show and focus calls, wxhud's native drag and confirm, and wx.MessageBox.
The frame is built and never shown. The config, the services and the
captures are fakes, and the bus is a real MessageBus.
"""

import copy
import ctypes
import importlib.util
import json
import re
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


def finish():
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


# -- safety nets, before wx and wxhud are imported ------------------------------------------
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

SHOWN = []
_GUARD_NAMES = ("Show", "ShowModal", "ShowWindowModal", "ShowWindowModalThenDo", "ShowFullScreen",
                "ShowWithoutActivating", "ShowWithEffect", "Restore", "Maximize", "Raise",
                "RequestUserAttention", "Iconize")


def _guard(cls, name):
    def fake(self, *args, **kwargs):
        flag = args[0] if args else next(iter(kwargs.values()), True)
        if name in ("Show", "ShowFullScreen", "Iconize") and not flag:
            return False  # hiding a hidden window, restoring one never iconized: nothing to show
        SHOWN.append(f"{type(self).__name__}.{name}")
        return wx.ID_CANCEL if name == "ShowModal" else False

    setattr(cls, name, fake)


for _cls in (wx.TopLevelWindow, wx.Frame, wx.Dialog):
    for _method in _GUARD_NAMES:
        if hasattr(_cls, _method):
            _guard(_cls, _method)
for _module in (wx, wx.adv):
    for _cls in list(vars(_module).values()):
        if (isinstance(_cls, type) and issubclass(_cls, wx.TopLevelWindow)
                and _cls not in (wx.TopLevelWindow, wx.Frame, wx.Dialog)):
            for _method in _GUARD_NAMES:
                if _method in _cls.__dict__:
                    _guard(_cls, _method)
wx.MessageBox = lambda *args, **kwargs: SHOWN.append("wx.MessageBox") or wx.CANCEL
wx.adv.NotificationMessage.Show = lambda self, *args, **kwargs: SHOWN.append("NotificationMessage.Show") or False

WX_CALLS = []
for _cls in (wx.Window, wx.Control, wx.Panel, wx.TopLevelWindow, wx.Frame, wx.Dialog):
    for _method in ("SetFocus", "SetFocusFromKbd", "CaptureMouse", "PopupMenu"):
        if _method in _cls.__dict__:
            setattr(_cls, _method, (lambda label: lambda self, *args, **kwargs: WX_CALLS.append(label) or False)(
                f"{_cls.__name__}.{_method}"))

EVENTS = []      # the order Quit runs in, and what the fakes saw
TRAY_CALLS = []  # (name, id of the icon, args)
_TBI = wx.adv.TaskBarIcon
_REAL_DESTROY = _TBI.Destroy
INSTALLED = {}


def _tray_recorder(name):
    def fake(self, *args, **kwargs):
        TRAY_CALLS.append((name, id(self), args))
        if name == "SetIcon":
            INSTALLED[id(self)] = True
        elif name == "RemoveIcon":
            INSTALLED[id(self)] = False
        return True

    return fake


for _name in ("SetIcon", "RemoveIcon", "ShowBalloon", "PopupMenu"):
    setattr(_TBI, _name, _tray_recorder(_name))
_TBI.IsIconInstalled = lambda self: INSTALLED.get(id(self), False)
DESTROYED = set()


def _destroy(self):
    TRAY_CALLS.append(("Destroy", id(self), ()))
    EVENTS.append("tray.Destroy")
    if id(self) in DESTROYED:
        return None  # a second native Destroy corrupts the heap: never run it twice
    DESTROYED.add(id(self))
    return _REAL_DESTROY(self)


_TBI.Destroy = _destroy
wx.App.ExitMainLoop = lambda self: EVENTS.append("ExitMainLoop")

app = wx.App(False)
wx.Log.SetActiveTarget(wx.LogStderr())  # a wx log error never becomes a message box

import wxhud  # noqa: E402
from wxhud import chrome as chrome_module  # noqa: E402
from wxhud import dialog as dialog_module  # noqa: E402

DRAGS = []
chrome_module.native_drag = lambda hwnd, hit: DRAGS.append((int(hwnd), hit))
CONFIRMS = []


def _confirm(*args, **kwargs):
    CONFIRMS.append((args, kwargs))
    return False


dialog_module.confirm = _confirm
wxhud.confirm = _confirm

from wxhud import HudFrame, Tabs  # noqa: E402
from wxhud.testing import shortcut, type_text  # noqa: E402

from helpers.realtime.wings import Wings  # noqa: E402
from helpers.core.app_services import SWITCH_KEYS  # noqa: E402
from helpers.core.channels import FRAME_CHANNEL, STATUS_CHANNEL  # noqa: E402
from helpers.core.message_bus import MessageBus  # noqa: E402

try:
    from helpers.ui import main_window  # noqa: E402
    from helpers.ui.main_window import MainWindow  # noqa: E402
except ImportError as exc:
    check("helpers.ui.main_window imports", False, f"{type(exc).__name__}: {exc}")
    finish()

TEMPLATE = json.loads((ROOT / "src" / "config.json.template").read_text(encoding="utf-8"))
SYNC = "test.sync"


# -- fakes ----------------------------------------------------------------------------------

class RecordingBus(MessageBus):
    def __init__(self):
        super().__init__()
        self.live = {}

    def subscribe(self, channel, callback):
        subscription_id = super().subscribe(channel, callback)
        self.live[subscription_id] = channel
        return subscription_id

    def unsubscribe(self, subscription_id):
        self.live.pop(subscription_id, None)
        return super().unsubscribe(subscription_id)


class FakeConfig:
    """get/set/all/shared_values over a nested dict; every set() is an EVENT."""

    def __init__(self, values):
        self.values = copy.deepcopy(values)

    def get(self, key, default=None):
        node = self.values
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, key, value, save=True):
        EVENTS.append(("set", key))
        node = self.values
        *parents, last = key.split(".")
        for part in parents:
            node = node.setdefault(part, {})
        node[last] = copy.deepcopy(value)

    def all(self):
        return copy.deepcopy(self.values)

    def shared_values(self):
        return {}


class FakeServices:
    def __init__(self, config, running=("overlay",)):
        self.config = config
        self.on = set(running)
        self.calls = []
        self.web, self.web_error = None, ""
        self.wings = Wings(config, lambda _group: False)

    def running(self, part):
        return part in self.on

    def last_error(self, part):
        return self.web_error if part == "web" else ""

    def list_actions(self):
        return [{"name": "v_lights", "category": "lights_controller", "holdable": False}]

    def trigger_action(self, name, hold_ms=None):
        raise AssertionError("nobody clicked: no action may be sent")

    def start(self, part):
        self.calls.append(("start", part))
        self.on.add(part)

    def stop(self, part):
        self.calls.append(("stop", part))
        self.on.discard(part)

    def set_enabled(self, part, on):
        self.calls.append(("set_enabled", part, bool(on)))
        self.config.set(SWITCH_KEYS[part], bool(on))
        (self.on.add if on else self.on.discard)(part)
        if part == "web":
            address = "http://192.168.1.20:8765"
            self.web = types.SimpleNamespace(address=address, invitation=address + "/4821", code="4821", pages=0) if on and not self.web_error else None

    def close(self):
        self.calls.append("close")
        EVENTS.append("services.close")


class FakeCaptures:
    def __init__(self):
        self.calls = []
        self.recording = self.playing = False
        self.player = None
        self.recorder = types.SimpleNamespace(path=None, frames=0, error=None)

    def record(self):
        if self.playing:
            raise RuntimeError("cannot record while a capture plays")
        self.calls.append("record")
        self.recording = True
        self.recorder.path = Path("20261220-190000.jsonl")
        return self.recorder.path

    def stop_recording(self):
        self.calls.append("stop_recording")
        self.recording = False
        return self.recorder.path, self.recorder.frames

    def play_records(self, records, name):
        self.calls.append(("play", name))
        self.playing = True

    def stop_playback(self):
        self.calls.append("stop_playback")
        self.playing = False

    def close(self):
        self.calls.append("close")
        EVENTS.append("captures.close")


WINDOWS = []
BUSES = []
LIVE_FOLDER = tempfile.mkdtemp(prefix="scdash-live-")


def make(values=None, running=("overlay",), version="1.2.3", **more):
    config_values = copy.deepcopy(TEMPLATE)
    config_values["game"]["installs"] = {"LIVE": LIVE_FOLDER, "PTU": "", "EPTU": "", "TECH-PREVIEW": "",
                                         "HOTFIX": ""}
    for key, value in (values or {}).items():
        node = config_values
        *parents, last = key.split(".")
        for part in parents:
            node = node.setdefault(part, {})
        node[last] = value
    bus = RecordingBus()
    bus.start()
    BUSES.append(bus)
    config = FakeConfig(config_values)
    services = FakeServices(config, running)
    captures = FakeCaptures()
    window = MainWindow(bus, config, services, captures, version, **more)
    WINDOWS.append(window)
    return types.SimpleNamespace(window=window, bus=bus, config=config, services=services, captures=captures)


def pump_until(predicate, timeout=3.0):
    end = time.monotonic() + timeout
    while True:
        app.ProcessPendingEvents()
        wx.Yield()
        if predicate():
            return True
        if time.monotonic() > end:
            return False
        time.sleep(0.005)


def settle(bus):
    arrived = []
    subscription = bus.subscribe(SYNC, lambda _message: wx.CallAfter(arrived.append, True))
    bus.publish(SYNC, None)
    ok = pump_until(lambda: bool(arrived))
    bus.unsubscribe(subscription)
    return ok


def labels(items):
    return [entry.label for entry in items if entry is not None]


def item(items, label):
    return next((entry for entry in items if entry is not None and entry.label == label), None)


def edit_position(env, text):
    """Type into the SETTINGS position field, focused, without committing."""
    window = env.window
    window.tabs.select(3)
    field = window.settings.rows["overlay.position"].control
    surface = window.frame.window.surface
    surface.focus(field)
    shortcut(surface, "a", "ctrl")
    type_text(surface, text)
    return field


def alive(frame):
    try:
        return not frame.IsBeingDeleted()
    except RuntimeError:
        return False


def destroyed(frame, timeout=2.0):
    """wx deletes a destroyed top-level window at idle time, not in Destroy()
    itself: pump the events until the wrapper is dead; without a running
    main loop the deletion may wait, and then Destroy() has at least taken
    the frame out of wx's top-level windows."""
    if pump_until(lambda: not alive(frame), timeout=timeout):
        return True
    try:
        return all(window is not frame for window in wx.GetTopLevelWindows())
    except RuntimeError:
        return True


# 1. What the window is made of ------------------------------------------------------------

def build_checks():
    env = make()
    window = env.window
    frame = window.frame
    check("the frame is a wxhud HudFrame", isinstance(frame, HudFrame), type(frame).__name__)
    check("building it shows nothing", SHOWN == [] and not native_visible(frame), (SHOWN, native_visible(frame)))
    check("the title is SCDASHBOARD", frame.chrome.title == "SCDASHBOARD", frame.chrome.title)
    check("the subtitle is the version and the install in use", frame.chrome.subtitle == "v1.2.3 \u00b7 LIVE",
          frame.chrome.subtitle)
    check("the chrome's body is a wxhud Tabs", isinstance(window.tabs, Tabs) and frame.chrome.children[0] is window.tabs)
    check("the tabs are Status, Groups, Actions, Settings and Captures",
          [label for label, _page in window.tabs.pages] == ["Status", "Groups", "Actions", "Settings", "Captures"],
          [label for label, _page in window.tabs.pages])
    check("each tab holds its page", [page for _label, page in window.tabs.pages]
          == [window.status.widget, window.groups.widget, window.actions.widget, window.settings.widget,
              window.captures_page.widget])
    scale = frame.window.scale
    size = tuple(frame.GetSize())
    check("820 x 640 when no geometry is saved", size == (round(820 * scale), round(640 * scale)), (size, scale))
    check("at least 560 x 420", tuple(frame.GetMinSize()) == (round(560 * scale), round(420 * scale)),
          tuple(frame.GetMinSize()))
    check("one 250 ms timer runs", window.timer.IsRunning() and window.timer.GetInterval() == 250,
          window.timer.GetInterval())
    shows = [args for name, icon, args in TRAY_CALLS if name == "SetIcon" and icon == id(window.tray)]
    check("the tray icon is put in the tray once, with the tooltip scDashBoard",
          len(shows) == 1 and "scDashBoard" in shows[0], shows)


def tick_checks():
    env = make(running=("overlay",))
    window = env.window
    counts = {"status": 0, "captures": 0, "actions": 0}
    real_status, real_captures, real_actions = window.status.refresh, window.captures_page.refresh, window.actions.tick
    window.actions.tick = lambda: counts.__setitem__("actions", counts["actions"] + 1) or real_actions()
    window.status.refresh = lambda: counts.__setitem__("status", counts["status"] + 1) or real_status()
    window.captures_page.refresh = lambda: counts.__setitem__("captures", counts["captures"] + 1) or real_captures()
    window.tick()
    check("a tick refreshes STATUS, CAPTURES and ACTIONS once each", counts == {"status": 1, "captures": 1, "actions": 1}, counts)
    check("telemetry stopped: the title dot is off", window.frame.chrome._status == "off", window.frame.chrome._status)
    env.services.on.add("telemetry")
    window.tick()
    check("telemetry connecting: the title dot is busy", window.frame.chrome._status == "busy",
          window.frame.chrome._status)
    env.bus.publish(STATUS_CHANNEL, {"state": "connected", "target": "127.0.0.1:2942"})
    settle(env.bus)
    window.tick()
    check("telemetry connected: the title dot is ok", window.frame.chrome._status == "ok", window.frame.chrome._status)
    pump_until(lambda: window.actions.groups)
    check("... and ACTIONS has the game's list, with its tab closed", list(window.actions.groups) == ["LIGHTS CONTROLLER"],
          list(window.actions.groups))


def tab_checks():
    env = make()
    window = env.window
    calls = []
    real_settings, real_list = window.settings.refresh, window.captures_page.refresh_list
    real_groups = window.groups.show
    window.settings.refresh = lambda: calls.append("settings") or real_settings()
    window.captures_page.refresh_list = lambda: calls.append("captures") or real_list()
    window.groups.show = lambda: calls.append("groups") or real_groups()
    window.tabs.select(1)
    check("showing GROUPS reads the groups again", calls == ["groups"], calls)
    window.tabs.select(2)
    check("showing ACTIONS reads nothing: its list comes with telemetry", calls == ["groups"], calls)
    window.tabs.select(3)
    check("showing SETTINGS reads the values again", calls == ["groups", "settings"], calls)
    window.tabs.select(4)
    check("showing CAPTURES reads the folder again", calls == ["groups", "settings", "captures"], calls)
    ticks = []
    window.groups.tick = lambda visible: ticks.append(visible)
    settings_ticks = []
    window.settings.tick = lambda visible: settings_ticks.append(visible)
    frame = {"shown": True, "iconized": False}
    window.frame.IsShown = lambda: frame["shown"]
    window.frame.IsIconized = lambda: frame["iconized"]
    window.tick()  # CAPTURES is the tab
    window.tabs.select(1)
    window.tick()  # GROUPS is the tab, the window is on screen
    check("each tick tells GROUPS whether it is shown", ticks == [False, True], ticks)
    window.tabs.select(3)
    window.tick()  # SETTINGS is the tab
    window.tabs.select(1)
    check("... and SETTINGS, which follows the overlay's buttons then", settings_ticks == [False, False, True], settings_ticks)
    frame["shown"] = False
    window.tick()  # the window waits in the tray
    check("GROUPS in a window hidden in the tray is not shown: no polling", ticks[-1] is False, ticks)
    frame["shown"], frame["iconized"] = True, True
    window.tick()  # minimised to the taskbar
    check("GROUPS in a minimised window is not shown: no polling", ticks[-1] is False, ticks)


# 2. Closing hides to the tray ---------------------------------------------------------------

def close_checks():
    env = make()
    window = env.window
    edit_position(env, "1,2")
    shown_before = list(SHOWN)
    window.frame.chrome.on_close()
    check("an edited settings field commits before the window hides",
          ("set", "overlay.position") in EVENTS and env.config.get("overlay.position") == "1,2",
          env.config.get("overlay.position"))
    balloons = [args for name, icon, args in TRAY_CALLS if name == "ShowBalloon" and icon == id(window.tray)]
    check("the first close says scDashBoard is still running", len(balloons) == 1
          and any("still running" in str(arg) for arg in balloons[0]), balloons)
    window.Close()
    window.frame.Close()  # wx's own close (Alt+F4): the same hide
    balloons = [args for name, icon, args in TRAY_CALLS if name == "ShowBalloon" and icon == id(window.tray)]
    check("the balloon comes once per run", len(balloons) == 1, balloons)
    check("closing never destroys the window", not destroyed(window.frame, timeout=0.3))
    check("closing never shows anything", SHOWN == shown_before, SHOWN[len(shown_before):])
    check("closing stops nothing", "close" not in env.services.calls and "close" not in env.captures.calls,
          (env.services.calls, env.captures.calls))


# 3. The tray menu ---------------------------------------------------------------------------

def tray_checks():
    env = make()
    window = env.window
    items = window.menu_items()
    check("the tray menu, in its order", labels(items) == ["Show window", "Reset window position", "Overlay", "Web panel", "Record", "Check for updates", "About", "Quit"],
          labels(items))
    overlay = item(items, "Overlay")
    check("Overlay is checked while the overlay switch is on", overlay is not None and overlay.checked is True,
          overlay and overlay.checked)
    overlay.callback()
    check("Overlay goes through set_enabled", env.services.calls[-1:] == [("set_enabled", "overlay", False)],
          env.services.calls)
    check("the menu is built fresh: Overlay unchecked now", item(window.menu_items(), "Overlay").checked is False)
    # 2026-12-28 (user): the web panel is switched on and off from here too
    balloons = lambda: [args for name, icon, args in TRAY_CALLS if name == "ShowBalloon" and icon == id(window.tray)]  # noqa: E731
    before = len(balloons())
    web = item(window.menu_items(), "Web panel")
    check("Web panel is unchecked while its switch is off", web is not None and web.checked is False)
    web.callback()
    said = " ".join(str(word) for word in balloons()[-1]) if len(balloons()) > before else ""
    check("Web panel goes through set_enabled", env.services.calls[-1:] == [("set_enabled", "web", True)], env.services.calls)
    check("... a balloon says where it is, and not the code", "http://192.168.1.20:8765" in said and "The code is in SETTINGS" in said and "4821" not in said, said)
    before = len(balloons())
    check("... checked now", item(window.menu_items(), "Web panel").checked is True)
    item(window.menu_items(), "Web panel").callback()
    check("switched off again, with no balloon", env.services.calls[-1:] == [("set_enabled", "web", False)] and len(balloons()) == before, env.services.calls)
    env.services.web_error = "port 8765 is in use"
    item(window.menu_items(), "Web panel").callback()
    said = " ".join(str(word) for word in balloons()[-1])
    check("it could not start: the balloon says why", len(balloons()) == before + 1 and "port 8765 is in use" in said, said)
    item(window.menu_items(), "Web panel").callback()
    # 2026-12-28 (user): what version it is, and whether there is another
    check("Check for updates waits for somebody who can look", item(items, "Check for updates").enabled is False)
    looked = []
    window.check_for_updates = lambda: looked.append(True)
    item(window.menu_items(), "Check for updates").callback()
    check("... and asks them", looked == [True] and item(window.menu_items(), "Check for updates").enabled is True)
    before = len(balloons())
    window.tell("Update", "words")
    check("what they find is told in a balloon", len(balloons()) == before + 1 and "words" in " ".join(map(str, balloons()[-1])))
    asked, opened, answer = [], [], [False]
    real = main_window.hud_confirm, main_window.webbrowser.open
    main_window.hud_confirm = lambda parent, title, message, **more: (asked.append((title, message, more)), answer[0])[1]
    main_window.webbrowser.open = opened.append
    try:
        item(window.menu_items(), "About").callback()
        title, message, more = asked[-1]
        check("About: the app, its version, who made it and what it is not", title == "About scDashBoard" and all(
            words in message for words in ("v1.2.3", "gutiforall", "not affiliated with")), message)
        check("... closed, it opens nothing", opened == [] and more.get("cancel") == "CLOSE", more)
        check("... with no changes known, it says nothing of them", more.get("details") is None, more)
        other = make(changes=["77aa048: What the review of LOCATIONS found", "1d9a3aa: LOCATIONS: a page of the web panel", "The spots: without a hash"])
        item(other.window.menu_items(), "About").callback()
        check("... what has changed since the version before: the words of each commit, without its number (user, 2026-12-31)", asked[-1][2].get("details")
              == ("Recent changes", ["What the review of LOCATIONS found", "LOCATIONS: a page of the web panel", "The spots: without a hash"]), asked[-1][2])
        answer[0] = True
        item(window.menu_items(), "About").callback()
        check("... and GITHUB opens its page", opened == ["https://github.com/IJOL/scDashBoard"], opened)
    finally:
        main_window.hud_confirm, main_window.webbrowser.open = real
    record = item(window.menu_items(), "Record")
    check("Record is enabled while no capture plays", record.enabled is True)
    record.callback()
    check("Record starts a recording", env.captures.calls[-1:] == ["record"], env.captures.calls)
    check("then the entry offers Stop recording", "Stop recording" in labels(window.menu_items()),
          labels(window.menu_items()))
    item(window.menu_items(), "Stop recording").callback()
    env.captures.playing = True
    check("Record is disabled while a capture plays", item(window.menu_items(), "Record").enabled is False)
    count = len(SHOWN)
    item(window.menu_items(), "Show window").callback()
    check("Show window shows the frame (recorded here, never on screen)", "HudFrame.Show" in SHOWN[count:],
          SHOWN[count:])
    count = len(SHOWN)
    window.tray.on_activate()
    check("a left click on the tray shows the window", "HudFrame.Show" in SHOWN[count:], SHOWN[count:])
    menu = window.tray.build_menu()
    try:
        entries = [entry for entry in menu.GetMenuItems() if not entry.IsSeparator()]
        names = [entry.GetItemLabelText() for entry in entries]
        check("the real tray menu has the same entries", names == labels(window.menu_items()), names)
        overlay_entry = next((entry for entry in entries if entry.GetItemLabelText() == "Overlay"), None)
        check("its Overlay entry is a check item", overlay_entry is not None and overlay_entry.IsCheckable())
    finally:
        menu.Destroy()


# 4. The geometry ----------------------------------------------------------------------------

def geometry_checks():
    area = wx.Display(0).GetClientArea()
    saved = [area.x + 40, area.y + 30, min(900, area.width - 80), min(700, area.height - 60)]  # one that is on the screen, whatever it is
    env = make(values={"ui.window": saved})
    frame = env.window.frame
    check("a saved geometry is restored", list(frame.GetRect()) == saved, list(frame.GetRect()))
    frame.on_geometry((area.x + 10, area.y + 20, 800, 600))
    check("a move or a resize saves the geometry as four ints",
          env.config.get("ui.window") == [area.x + 10, area.y + 20, 800, 600], env.config.get("ui.window"))
    frame.SetRect((area.x + 5, area.y + 5, 600, 500))
    count = len(SHOWN)
    item(env.window.menu_items(), "Reset window position").callback()
    first = [round(820 * frame.window.scale), round(640 * frame.window.scale)]
    check("Reset window position: its first size, shown and saved",
          list(frame.GetSize()) == first and "HudFrame.Show" in SHOWN[count:] and env.config.get("ui.window") == list(frame.GetRect()),
          (list(frame.GetRect()), env.config.get("ui.window")))
    rect = list(frame.GetRect())
    env.window.quit()
    check("Quit saves the frame's rect", env.config.get("ui.window") == rect, (env.config.get("ui.window"), rect))
    for bad in ("garbage", [1, 2], ["a", "b", "c", "d"], [True, False, True, False], None):
        broken = make(values={"ui.window": bad})
        check(f"a broken saved geometry {bad!r} falls back to the default size",
              tuple(broken.window.frame.GetSize()) == (round(820 * broken.window.frame.window.scale),
                                                       round(640 * broken.window.frame.window.scale)))


# 5. Quit ----------------------------------------------------------------------------------

def quit_checks():
    env = make()
    window = env.window
    closed = []
    for name, page in (("status", window.status), ("groups", window.groups), ("actions", window.actions),
                       ("settings", window.settings), ("captures", window.captures_page)):
        real = page.close
        page.close = (lambda name, real: lambda: (EVENTS.append(("page", name)), real())[1])(name, real)
        closed.append(name)
    edit_position(env, "3,4")
    start = len(EVENTS)
    item(window.menu_items(), "Quit").callback()
    order = [event for event in EVENTS[start:]
             if event in ("services.close", "captures.close", "tray.Destroy", "ExitMainLoop")
             or (isinstance(event, tuple) and (event[0] == "page" or event in (("set", "overlay.position"),
                                                                               ("set", "ui.window"))))]
    expected_head = [("set", "overlay.position"), ("set", "ui.window")]
    pages = [event for event in order if isinstance(event, tuple) and event[0] == "page"]
    tail = [event for event in order if not isinstance(event, tuple)]
    check("Quit commits the edited field, then saves the geometry", order[:2] == expected_head, order)
    check("then closes every page", sorted(name for _kind, name in pages) == sorted(closed)
          and order[2:2 + len(pages)] == pages, order)
    check("then closes the services, the captures, the tray, and ends the main loop",
          tail == ["services.close", "captures.close", "tray.Destroy", "ExitMainLoop"], tail)
    check("the services are closed once", env.services.calls.count("close") == 1, env.services.calls)
    check("the frame is destroyed", destroyed(window.frame))
    check("no subscription is left on the bus", env.bus.live == {}, env.bus.live)
    check("the timer is stopped", not window.timer.IsRunning())
    count = len(EVENTS)
    window.quit()
    check("a second quit() does nothing", len(EVENTS) == count, EVENTS[count:])


def update_checks():
    """The updater waits for this exe to be free: the app quits, whole, and does not go to the
    tray, where a balloon said that it was still running while it closed (2026-12-26)."""
    import gui
    env = make()
    window, ended = env.window, []
    EVENTS.clear()
    gui._quit_for_update(types.SimpleNamespace(ExitMainLoop=lambda: ended.append(1)), window)
    balloons = [args for name, icon, args in TRAY_CALLS if name == "ShowBalloon" and icon == id(window.tray)]
    check("an update that goes ahead: no balloon says that the app is still running", balloons == [], balloons)
    check("... everything closes, once, and the main loop ends", env.services.calls.count("close") == 1
          and EVENTS.count("services.close") == EVENTS.count("captures.close") == EVENTS.count("tray.Destroy") == 1
          and (ended or "ExitMainLoop" in EVENTS), (EVENTS, ended))
    count = len(EVENTS)
    window.quit()  # what gui.py does after the main loop, whatever ended it
    check("... and the quit() that comes after the main loop finds nothing to do", len(EVENTS) == count, EVENTS[count:])


# 6. The rest of the app follows ------------------------------------------------------------

def app_checks():
    check("helpers.ui.main_frame no longer exists", importlib.util.find_spec("helpers.ui.main_frame") is None)
    gui = (ROOT / "src" / "gui.py").read_text(encoding="utf-8")
    check("gui.py builds the MainWindow", "MainWindow(" in gui and "MainFrame" not in gui)
    check("gui.py has no --hud switch", "--hud" not in gui)
    check("... and gives it what this version has changed", re.search(r"MainWindow\([^\n]*changes=COMMIT_MESSAGES\)", gui) is not None)
    body = gui[gui.find("def main("):]
    check("gui.py builds the window before it starts the parts (it hears their first messages)",
          0 <= body.find("MainWindow(") < body.find("start_configured()"),
          (body.find("MainWindow("), body.find("start_configured()")))
    # 2026-12-22, user: "de inicio solo se ve overlay, la ventana siempre inicia oculta"
    shown = re.search(r"\bwindow\b[\w.]*\.Show\(", body)
    check("gui.py never shows the window at start: only the overlay", shown is None,
          shown.group(0) if shown else "")
    loop = gui.find("app.MainLoop()")
    check("gui.py runs quit() after the main loop, whatever ended it",
          loop != -1 and "window.quit()" in gui[loop:], gui[loop:loop + 200] if loop != -1 else "no MainLoop")
    check("the frozen self-test imports the new window and wxhud",
          '"helpers.ui.main_window"' in gui and '"wxhud"' in gui and '"helpers.ui.main_frame"' not in gui)
    template = json.loads((ROOT / "src" / "config.json.template").read_text(encoding="utf-8"))
    check("the template has the ui.window key", "window" in (template.get("ui") or {}), template.get("ui"))
    from helpers.ui.settings_schema import SCHEMA
    check("ui.window is hidden from SETTINGS", "ui.window" in SCHEMA and SCHEMA["ui.window"].hidden is True)
    env = make()
    check("the SETTINGS page has no row for it", "ui.window" not in env.window.settings.rows)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    check("the README describes the five tabs", all(re.search(rf"\b{tab}\b", readme) for tab in
                                                    ("STATUS", "GROUPS", "ACTIONS", "SETTINGS", "CAPTURES")))
    check("the README says that one click sends one action",
          re.search(r"one click[^.]*one action", " ".join(readme.split()), re.IGNORECASE) is not None)
    guide = (ROOT / "docs" / "GUIDE.md").read_text(encoding="utf-8")
    check("the guide says how to try ACTIONS without the game", "--actions" in guide and "actions-example.json" in guide)
    check("the README describes the tray", "tray" in readme.lower())
    check("the README says the settings are never edited by hand",
          re.search(r"never edit\w*[^.]*by hand|never[^.]*edited by hand", readme, re.IGNORECASE) is not None)


def nothing_shown_checks():
    for window in WINDOWS:
        if alive(window.frame):
            check("no frame is shown natively", not native_visible(window.frame))
    allowed = {"HudFrame.Show", "HudFrame.Raise"}
    check("only the test's own Show calls reached a show path, and were recorded",
          set(SHOWN) <= allowed, sorted(set(SHOWN) - allowed))
    check("no wx focus, capture or popup call", WX_CALLS == [], WX_CALLS)
    check("no Win32 show, focus or tray call", WIN32_CALLS == [], WIN32_CALLS)
    check("no native drag", DRAGS == [], DRAGS)
    check("no confirm dialog", CONFIRMS == [], CONFIRMS)
    check("no tray popup", not any(name == "PopupMenu" for name, _icon, _args in TRAY_CALLS))


section("build", build_checks)
section("tick", tick_checks)
section("tabs", tab_checks)
section("close", close_checks)
section("tray", tray_checks)
section("geometry", geometry_checks)
section("quit", quit_checks)
section("an update", update_checks)
section("app", app_checks)


def session_checks():
    # wx's default END_SESSION handler calls exit(): a handler bound before the
    # window's (so called after it) swallows the event when nothing else does,
    # so this test always reports instead of the process just vanishing
    swallowed = []

    def swallow(event):
        swallowed.append(True)

    app.Bind(wx.EVT_END_SESSION, swallow)
    try:
        _session_body()
    finally:
        app.Unbind(wx.EVT_END_SESSION, handler=swallow)


def _session_body():
    env = make()
    window = env.window
    check("the window is the app's top window (the one a session end reaches)", app.GetTopWindow() is window.frame)
    before = sum(1 for name, icon, _args in TRAY_CALLS if name == "ShowBalloon" and icon == id(window.tray))
    query = wx.CloseEvent(wx.wxEVT_QUERY_END_SESSION)
    query.SetCanVeto(True)
    app.ProcessEvent(query)
    check("a log off or shut down query is never refused", query.GetVeto() is False, query.GetVeto())
    after = sum(1 for name, icon, _args in TRAY_CALLS if name == "ShowBalloon" and icon == id(window.tray))
    check("the query shows no balloon and closes nothing",
          after == before and "close" not in env.services.calls and alive(window.frame),
          (after - before, env.services.calls))
    app.ProcessEvent(wx.CloseEvent(wx.wxEVT_END_SESSION))
    check("the session's end quits: the services are closed once", env.services.calls.count("close") == 1,
          env.services.calls)


section("session end", session_checks)


def subtitle_mode_checks():
    env = make(running=("overlay", "telemetry"))
    window = env.window
    env.bus.publish(FRAME_CHANNEL, {"header": {"sequence": "1"},
                                    "game": {"state": "GAME_STATE_IN_GAME", "game_mode": "SC_Default"}})
    settle(env.bus)
    window.tick()
    check("the subtitle adds where I am: PU", window.frame.chrome.subtitle == "v1.2.3 \u00b7 LIVE \u00b7 PU",
          window.frame.chrome.subtitle)


section("game mode in the subtitle", subtitle_mode_checks)


def version_v_checks():
    # 2026-12-21 (user): "en el título de la ventana se ve vv0.1.2" — version.VERSION
    # already starts with v.
    window = make(version="v1.2.3").window
    check("a version that already starts with v gets no second one in the subtitle",
          window.frame.chrome.subtitle == "v1.2.3 \u00b7 LIVE", window.frame.chrome.subtitle)


section("one v in the version", version_v_checks)


def game_setup_checks():
    # Zero setup (2026-12-25): what helpers.services.game_setup found or did, told by the
    # window, which starts hidden: the balloons come from the tray.
    from helpers.core.channels import GAME_SETUP_CHANNEL

    def balloons(window):
        return [args for name, icon, args in TRAY_CALLS if name == "ShowBalloon" and icon == id(window.tray)]

    env = make(values={"game.installs.LIVE": "", "telemetry.passphrase": ""})
    window = env.window
    row = window.settings.rows["game.installs.LIVE"].control
    secret = window.settings.rows["telemetry.passphrase"].control
    threads, show = [], window.tray.balloon
    window.tray.balloon = lambda *said: (threads.append(threading.current_thread()), show(*said))
    check("before the game is found the subtitle says so", "no game install" in window.frame.chrome.subtitle,
          window.frame.chrome.subtitle)
    env.config.set("game.installs.LIVE", LIVE_FOLDER)
    env.bus.publish(GAME_SETUP_CHANNEL, {"kind": "installs", "names": ["LIVE"]})
    settle(env.bus)
    check("an install found: the subtitle names it at once", window.frame.chrome.subtitle == "v1.2.3 \u00b7 LIVE",
          window.frame.chrome.subtitle)
    check("... SETTINGS shows its folder", row.field.text == LIVE_FOLDER, row.field.text)
    check("... and there is no balloon for it", balloons(window) == [], balloons(window))
    for kind, typed in (("passphrase", "one-two-three"), ("on", "four-five-six")):
        env.config.set("telemetry.passphrase", typed)
        env.bus.publish(GAME_SETUP_CHANNEL, {"kind": kind, "names": ["LIVE"]})
        settle(env.bus)
        check(f"after a notice '{kind}' SETTINGS shows the passphrase in use, hidden", secret.text == typed and secret.masked)
    env.bus.publish(GAME_SETUP_CHANNEL, {"kind": "failed", "name": "LIVE", "reason": "its USER.cfg could not be read"})
    settle(env.bus)
    said = [args[0] for args in balloons(window)]
    check("telemetry switched on, or not: a balloon each, the window hidden",
          said == ["Game telemetry is on", "Game telemetry could not be switched on"]
          and not native_visible(window.frame), said)
    check("... from the main thread, the only one that may touch the window", set(threads) == {threading.main_thread()},
          [thread.name for thread in threads])
    delivered = threading.Event()
    env.bus.subscribe(GAME_SETUP_CHANNEL, lambda _message: delivered.set())  # after the window's own
    env.bus.publish(GAME_SETUP_CHANNEL, {"kind": "on", "names": ["LIVE"]})
    delivered.wait(5)
    window.quit()  # the notice is on its way to the main thread
    settle(env.bus)
    check("a notice on its way when the window quits shows nothing", len(threads) == 2, len(threads))
    env.bus.publish(GAME_SETUP_CHANNEL, {"kind": "on", "names": ["LIVE"]})
    settle(env.bus)
    check("after quit() a notice reaches nothing", len(balloons(window)) == 2 and len(threads) == 2
          and list(env.bus.live.values()).count(GAME_SETUP_CHANNEL) == 1, (len(balloons(window)), sorted(env.bus.live.values())))


section("the game setup's notices", game_setup_checks)
for _window in WINDOWS:
    try:
        _window.quit()
    except Exception as exc:  # reported, never a traceback
        check("every window quits cleanly", False, f"{type(exc).__name__}: {exc}")
def back_from_tray_checks():
    """What changed while the window waited in the tray is there when it comes back."""
    env = make()
    window = env.window
    tab = [label for label, _page in window.tabs.pages].index("Settings")
    window.tabs.select(tab)
    switch = window.settings.rows["overlay.enabled"].control
    window.Close()
    before = switch.value
    env.config.set("overlay.enabled", not before)  # the tray's Show overlay, with the window hidden
    window.Show()
    check("back from the tray, SETTINGS shows what the tray's menu changed meanwhile", switch.value is not before,
          (before, switch.value))
    read = []
    window.settings.refresh = lambda: read.append("settings")
    window.groups.show = lambda: read.append("groups")
    window.captures_page.refresh_list = lambda: read.append("captures")
    window.frame.IsShown = lambda: True
    window.Show()
    check("a window already on the screen is only raised: nothing typed in SETTINGS is lost", read == [], read)
    window.quit()


section("back from the tray", back_from_tray_checks)


def keys_checks():
    """What each of the three keys opens (helpers.core.hotkeys; 2026-12-29, user)."""
    env = make()
    window, game, other = env.window, 111, 222
    here, front, given, shown = window.frame.GetHandle(), [game], [], [False]
    window.frame.IsShown = lambda: shown[0]  # it is never shown here: only what is asked of it is kept
    window.frame.Show = lambda on=True: shown.__setitem__(0, bool(on))
    window.frame.Hide = lambda: shown.__setitem__(0, False)

    def give(hwnd):
        given.append(hwnd)
        front[0] = hwnd
        return True
    window._desktop = types.SimpleNamespace(foreground=lambda: front[0], give=give)
    window.toggle()
    check("the window's key: it is here, with the keyboard", window.frame.IsShown() and given == [here], (window.frame.IsShown(), given))
    window.toggle()
    check("... and again: away, and the keyboard back to the game", not window.frame.IsShown() and given == [here, game], (window.frame.IsShown(), given))
    window.toggle()
    front[0] = other
    window.toggle()
    check("open, but with another one in front, it comes to the front", window.frame.IsShown() and front == [here], front)
    window.toggle()
    check("... and goes back to that one", not window.frame.IsShown() and front == [other], front)

    env.services.calls.clear()
    window.toggle_overlay()
    window.toggle_overlay()
    check("the overlay's key is its switch", env.services.calls == [("set_enabled", "overlay", False), ("set_enabled", "overlay", True)], env.services.calls)

    done, browsed = [], []
    screen = types.SimpleNamespace(state="", has_a_place=True, open=lambda: done.append("open"), close=lambda: done.append("close"))
    env.services.web, window._browse = types.SimpleNamespace(screen=screen, here="http://localhost:8765"), browsed.append
    env.services.on.add("web")
    window.toggle_panel()
    screen.state = "open"
    window.toggle_panel()
    check("the web panel's key: on its screen, and closed", (done, browsed) == (["open", "close"], []), (done, browsed))
    screen.state, screen.has_a_place = "", False
    window.toggle_panel()
    check("... with no screen for it, in the browser", (done, browsed) == (["open", "close"], ["http://localhost:8765"]), (done, browsed))
    env.services.on.discard("web")
    started, real = [], env.services.set_enabled
    env.services.set_enabled = lambda part, on: (started.append((part, on)), env.services.on.add(part))
    screen.state, screen.has_a_place = "opening", True  # it opens by itself when it starts
    window.toggle_panel()
    check("... off, it is switched on first, and what opens then is not closed", started == [("web", True)] and done[2:] == ["open"], (started, done))
    env.services.set_enabled = real
    pressed = []
    env.services.spots = types.SimpleNamespace(save=lambda: pressed.append("save"), ask=lambda: pressed.append("ask"))
    window.save_spot()
    window.locate()
    check("the two of the saved spots ask for them (2026-12-30)", pressed == ["save", "ask"], pressed)
    window.quit()
    window.save_spot()
    window.locate()
    check("... and not once it has quitted", pressed == ["save", "ask"], pressed)
    source = (ROOT / "src" / "gui.py").read_text(encoding="utf-8")
    import re
    wired = dict(re.findall(r'"(keys\.\w+)": window\.(\w+)', source))
    check("gui.py gives each key of the settings what it opens", set(wired) == {f"keys.{name}" for name in TEMPLATE["keys"]} and all(callable(getattr(window, name, None)) for name in wired.values()), wired)
    before = list(given)
    window.toggle()
    window.toggle_overlay()
    window.toggle_panel()
    check("after quitting they do nothing", given == before)


section("the windows' keys", keys_checks)


def action_question_checks():
    """ACTIONS asks over the window before what cannot be undone."""
    env = make()
    say = env.window.actions._confirm("Self destruct", "Send it to the game?")
    asked = CONFIRMS.pop() if CONFIRMS else None
    check("the question is the window's own dialog, with SEND in red", say is False and asked is not None
          and asked[0][0] is env.window.frame and asked[0][1:] == ("Self destruct", "Send it to the game?")
          and asked[1] == {"ok": "Send", "danger": True}, asked)
    env.window.quit()


section("the question of ACTIONS", action_question_checks)


def join_question_checks():
    """GROUPS asks before a group whose creator will press in one's game."""
    env = make()
    say = env.window.groups._confirm("Join Parade Unit?", "This group takes orders")
    asked = CONFIRMS.pop() if CONFIRMS else None
    check("the question is the window's own dialog, with ACCEPT AND JOIN and CANCEL", say is False and asked is not None
          and asked[0][0] is env.window.frame and asked[0][1:] == ("Join Parade Unit?", "This group takes orders")
          and asked[1] == {"ok": "ACCEPT AND JOIN", "cancel": "CANCEL"}, asked)
    env.window.quit()


section("the question of GROUPS", join_question_checks)
section("nothing shown", nothing_shown_checks)
check("every tray icon built here is destroyed", all(id(window.tray) in DESTROYED for window in WINDOWS))
for _bus in BUSES:
    _bus.stop()
finish()
