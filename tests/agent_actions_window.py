r"""Edge cases of the ACTIONS tab in the window (item 292) that the reviewer's
test leaves out — protocol "Before coding a task item", step 3:

- each tab's number after the change: the constants, the tab's index once
  shown, and what showing each tab reads;
- a page that fails in the tick or while quitting: the window survives and
  the other steps still run;
- telemetry that connects before the window has ever been shown: the
  ACTIONS list arrives with it, and the tab shows it when opened.

Nothing reaches the user's desktop: every entry point that could show a
window, put an icon in the tray, pop a menu or a balloon, take the focus or
the mouse, or drag a window is a recorder; the frame is built and never
shown. Run from the project root:

    .venv\Scripts\python.exe -B tests\agent_actions_window.py
"""

import copy
import ctypes
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


def finish():
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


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

import wx  # noqa: E402

SHOWN = []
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
            return False
        SHOWN.append(f"{type(self).__name__}.{name}")
        return wx.ID_CANCEL if name == "ShowModal" else False

    setattr(cls, name, fake)


for _cls in (wx.TopLevelWindow, wx.Frame, wx.Dialog):
    for _method in _GUARD_NAMES:
        _guard(_cls, _method)

TRAY_CALLS = []
import wx.adv  # noqa: E402
_REAL_TBI_DESTROY = wx.adv.TaskBarIcon.Destroy


def _tray_recorder(name):
    def fake(self, *args, **kwargs):
        TRAY_CALLS.append((name, args))
        return True
    return fake


for _name in ("SetIcon", "RemoveIcon", "ShowBalloon", "PopupMenu"):
    setattr(wx.adv.TaskBarIcon, _name, _tray_recorder(_name))


def _destroy(self):
    TRAY_CALLS.append(("Destroy", ()))
    return _REAL_TBI_DESTROY(self)


wx.adv.TaskBarIcon.Destroy = _destroy

import wxhud  # noqa: E402
from wxhud import chrome as chrome_module  # noqa: E402

DRAGS = []
chrome_module.native_drag = lambda hwnd, hit: DRAGS.append((int(hwnd), hit))

import wxhud.dialog as dialog_module  # noqa: E402
CONFIRMS = []
dialog_module.confirm = lambda *args, **kwargs: CONFIRMS.append((args, kwargs)) or False
wxhud.confirm = dialog_module.confirm

app = wx.App(False)
wx.Log.SetActiveTarget(wx.LogStderr())  # a wx log error never becomes a message box

from helpers.ui import main_window as mw_module  # noqa: E402
mw_module.hud_confirm = lambda *args, **kwargs: CONFIRMS.append((args, kwargs)) or False
from helpers.ui.main_window import (  # noqa: E402
    ACTIONS_TAB, CAPTURES_TAB, GROUPS_TAB, SETTINGS_TAB, MainWindow)

TEMPLATE = json.loads((ROOT / "src" / "config.json.template").read_text(encoding="utf-8"))


class FakeConfig:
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
    def __init__(self, config, actions=None):
        from helpers.realtime.wings import Wings
        self.config = config
        self.wings = Wings(config, lambda _group: False)
        self.on = {"overlay"}
        self.calls = []
        self.actions = actions or [{"name": "v_lights", "category": "lights_controller",
                                    "holdable": False}]

    def running(self, part):
        return part in self.on

    def last_error(self, part):
        return ""

    def list_actions(self):
        return list(self.actions)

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
        self.config.set(mw_module.SWITCH_KEYS[part], bool(on))
        (self.on.add if on else self.on.discard)(part)

    def close(self):
        self.calls.append("close")


class FakeCaptures:
    def __init__(self):
        import types
        self.calls = []
        self.recording = self.playing = False
        self.player = None
        self.recorder = types.SimpleNamespace(path=None, frames=0, error=None)

    def close(self):
        self.calls.append("close")


WINDOWS = []


def make():
    from helpers.core.message_bus import MessageBus
    bus = MessageBus()
    bus.start()
    config = FakeConfig(TEMPLATE)
    services = FakeServices(config)
    captures = FakeCaptures()
    window = MainWindow(bus, config, services, captures, "1.2.3")
    WINDOWS.append(window)
    return window, bus, services, captures


def pump(times=6):
    for _ in range(times):
        app.ProcessPendingEvents()
        wx.Yield()
        time.sleep(0.005)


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


# 1. Each tab's number after the change ----------------------------------------------------------
def tab_numbers():
    check("the tab constants are Groups 1, Actions 2, Settings 3, Captures 4",
          (GROUPS_TAB, ACTIONS_TAB, SETTINGS_TAB, CAPTURES_TAB) == (1, 2, 3, 4),
          (GROUPS_TAB, ACTIONS_TAB, SETTINGS_TAB, CAPTURES_TAB))
    window, bus, services, captures = make()
    labels = [label for label, _page in window.tabs.pages]
    check("the tabs are Status, Groups, Actions, Settings and Captures",
          labels == ["Status", "Groups", "Actions", "Settings", "Captures"], labels)
    check("the Actions tab holds the actions page's widget",
          window.tabs.pages[ACTIONS_TAB][1] is window.actions.widget,
          window.tabs.pages[ACTIONS_TAB])
    calls = []
    window.settings.refresh = lambda: calls.append("settings")
    window.captures_page.refresh_list = lambda: calls.append("captures")
    window.tabs.select(ACTIONS_TAB)
    check("showing ACTIONS reads nothing", calls == [], calls)
    window.tabs.select(SETTINGS_TAB)
    check("showing SETTINGS refreshes it", calls == ["settings"], calls)
    window.tabs.select(CAPTURES_TAB)
    check("showing CAPTURES refreshes the list", calls == ["settings", "captures"], calls)
    window.tabs.select(GROUPS_TAB)
    check("the tab index follows the selection", window.tabs.index == GROUPS_TAB, window.tabs.index)


# 2. A page that fails in the tick or while quitting ------------------------------------------------
def failing_page():
    window, bus, services, captures = make()
    real_tick = window.actions.tick

    def broken_tick():
        real_tick()
        raise RuntimeError("actions tick broke")

    window.actions.tick = broken_tick
    raised = None
    try:
        window.tick()
    except RuntimeError as exc:
        raised = exc
    check("a page that fails in the tick raises out of it, and the window survives",
          isinstance(raised, RuntimeError) and not window._quitted, raised)
    window.actions.tick = real_tick
    window.tick()  # the next tick works again
    check("... and the next tick works", not window._quitted, window._quitted)

    # quitting: the actions page's close raises; the other steps still run
    def broken_close():
        raise RuntimeError("actions close broke")

    window.actions.close = broken_close
    window.quit()
    check("quitting closes the services even when the actions page fails",
          "close" in services.calls, services.calls)
    check("... and the captures too", "close" in captures.calls, captures.calls)
    check("... and the tray icon is destroyed",
          any(name == "Destroy" for name, _args in TRAY_CALLS), TRAY_CALLS)


# 3. Telemetry before the window has ever been shown -------------------------------------------------
def telemetry_before_show():
    window, bus, services, captures = make()
    check("(precondition) the window has never been shown", SHOWN == [], SHOWN)
    from helpers.core.channels import STATUS_CHANNEL
    bus.publish(STATUS_CHANNEL, {"state": "connected", "target": "127.0.0.1:2942"})
    pump()
    window.tick()  # the page's tick pulls the list once telemetry connects
    arrived = pump_until(lambda: bool(window.actions.groups), timeout=3.0)
    check("the ACTIONS list arrives with telemetry before the window is shown",
          arrived and list(window.actions.groups) == ["LIGHTS CONTROLLER"],
          list(window.actions.groups))
    check("... and the window is still not shown", SHOWN == [], SHOWN)


section("tab numbers", tab_numbers)
section("the failing page", failing_page)
section("telemetry before show", telemetry_before_show)

# -- the desktop rule held -------------------------------------------------------------------------
check("nothing showed a window", SHOWN == [], SHOWN)
check("no Win32 show, activate, focus, capture, message or tray call ran", WIN32_CALLS == [], WIN32_CALLS)
check("no native drag ran", DRAGS == [], DRAGS)

print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")