"""The desktop guards of tests/test_main_window.py, before wx is imported: nothing can
show, raise or activate a window, take the focus or the mouse, or use the tray. Then a
made-up game (gRPC, on a free port), a config without a file, and a real MainWindow."""

import copy
import ctypes
import json
import sys
import threading
import time
from concurrent import futures
from pathlib import Path

REVIEW = Path(__file__).resolve().parents[1]
import os
ROOT = REVIEW / os.environ.get("REVIEW_TREE", "tree")
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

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
    return _REAL_SET_WINDOW_POS(hwnd, after, x, y, cx, cy, int(flags) & ~SWP_SHOWWINDOW)


def _set_window_long(hwnd, index, value):
    value = int(value)
    if int(index) == GWL_STYLE:
        value &= ~WS_VISIBLE
    return _REAL_SET_WINDOW_LONG(hwnd, index, value)


_USER32.SetWindowPos = _set_window_pos
_USER32.SetWindowLongW = _set_window_long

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
            return False
        SHOWN.append(f"{type(self).__name__}.{name}")
        return wx.ID_CANCEL if name == "ShowModal" else False

    setattr(cls, name, fake)


for _module in (wx, wx.adv):
    for _cls in list(vars(_module).values()):
        if isinstance(_cls, type) and issubclass(_cls, wx.TopLevelWindow):
            for _method in _GUARD_NAMES:
                if _cls in (wx.TopLevelWindow, wx.Frame, wx.Dialog) and hasattr(_cls, _method) or _method in _cls.__dict__:
                    _guard(_cls, _method)
wx.MessageBox = lambda *args, **kwargs: SHOWN.append("wx.MessageBox") or wx.CANCEL
wx.adv.NotificationMessage.Show = lambda self, *args, **kwargs: SHOWN.append("NotificationMessage.Show") or False
WX_CALLS = []
for _cls in (wx.Window, wx.Control, wx.Panel, wx.TopLevelWindow, wx.Frame, wx.Dialog):
    for _method in ("SetFocus", "SetFocusFromKbd", "CaptureMouse", "PopupMenu"):
        if _method in _cls.__dict__:
            setattr(_cls, _method, (lambda label: lambda self, *args, **kwargs: WX_CALLS.append(label) or False)(
                f"{_cls.__name__}.{_method}"))
for _name in ("SetIcon", "RemoveIcon", "ShowBalloon", "PopupMenu"):
    setattr(wx.adv.TaskBarIcon, _name, lambda self, *args, **kwargs: True)

app = wx.App(False)
wx.Log.SetActiveTarget(wx.LogStderr())

from wxhud import chrome as chrome_module  # noqa: E402

chrome_module.native_drag = lambda hwnd, hit: None

import grpc  # noqa: E402

from helpers.core.app_services import AppServices  # noqa: E402
from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.services.capture import CaptureController  # noqa: E402
from helpers.services.telemetry_service import TelemetryService  # noqa: E402
from helpers.ui.main_window import ACTIONS_TAB, MainWindow  # noqa: E402
from sc.game.telemetry.v1 import api_pb2, api_pb2_grpc  # noqa: E402

Status = api_pb2.TriggerGameActionStatus
TEMPLATE = json.loads((ROOT / "src" / "config.json.template").read_text(encoding="utf-8"))
LIST = [("v_toggle_landing_system", "spaceship_movement", False), ("v_toggle_autoland", "spaceship_movement", True),
        ("v_invoke_ping", "spaceship_scanning", True), ("pl_exit", "player", False)]


class Game(api_pb2_grpc.GameTelemetryServiceServicer):
    """The made-up game: it answers a press after `delay` s, and refuses the same action
    again within 200 ms, as the SDK's document says the real one does."""

    def __init__(self, delay=0.0, listed=LIST, port=0, limit=0.2):
        self.delay, self.listed, self.limit = delay, list(listed), limit
        self.calls, self.last = [], {}
        self.closing = threading.Event()
        self.silent = False
        self.list_delay = 0.0
        self.server = grpc.server(futures.ThreadPoolExecutor(max_workers=16))
        api_pb2_grpc.add_GameTelemetryServiceServicer_to_server(self, self.server)
        self.port = self.server.add_insecure_port(f"127.0.0.1:{port}")
        self.server.start()

    def TelemetryStream(self, _request, _context):
        while not self.closing.is_set():
            yield api_pb2.TelemetryStreamResponse()
            time.sleep(0.05)

    def ListTriggerableActions(self, _request, _context):
        self.calls.append((time.monotonic(), "list", None))
        self.closing.wait(self.list_delay)
        return api_pb2.ListTriggerableActionsResponse(actions=[
            api_pb2.TriggerableAction(action_name=name, category=category, holdable=holdable)
            for name, category, holdable in self.listed])

    def TriggerGameAction(self, request, _context):
        now = time.monotonic()
        too_soon = now - self.last.get(request.action_name, -9) < self.limit
        self.calls.append((now, request.action_name, "RATE_LIMITED" if too_soon else "OK"))
        if self.silent:
            self.closing.wait(30)
        self.closing.wait(self.delay)
        if too_soon:
            return api_pb2.TriggerGameActionResponse(status=Status.TRIGGER_GAME_ACTION_STATUS_RATE_LIMITED)
        self.last[request.action_name] = now
        return api_pb2.TriggerGameActionResponse(status=Status.TRIGGER_GAME_ACTION_STATUS_OK)

    @property
    def presses(self):
        return [(name, said) for _at, name, said in self.calls if name != "list"]

    def close(self):
        self.closing.set()
        self.server.stop(0).wait()


class Config:
    """get / set / all / shared_values over the template; no file behind it."""

    def __init__(self, port, **values):
        self.values = copy.deepcopy(TEMPLATE)
        self.values["telemetry"]["target"] = f"127.0.0.1:{port}"
        self.values["telemetry"]["passphrase"] = "made-up-words"
        self.values["telemetry"]["passphrase_env"] = "SCDASH_REVIEW_NO_SUCH_VARIABLE"
        for key, value in values.items():
            group, name = key.split("__")
            self.values[group][name] = value
        self.lock = threading.Lock()

    def get(self, key, default=None):
        with self.lock:
            node = self.values
            for part in key.split("."):
                if not isinstance(node, dict) or part not in node:
                    return default
                node = node[part]
            return node

    def set(self, key, value, save=True):
        with self.lock:
            node = self.values
            *parents, last = key.split(".")
            for part in parents:
                node = node.setdefault(part, {})
            node[last] = copy.deepcopy(value)

    def all(self):
        return copy.deepcopy(self.values)

    def shared_values(self):
        return {}


class NoTray:
    def __init__(self, tooltip, items, on_activate=None):
        pass

    def show(self, icon):
        pass

    def balloon(self, *args):
        pass

    def destroy(self):
        pass


class App:
    """The app as gui.py builds it, without the overlay, the group and Game.log."""

    def __init__(self, game, **values):
        self.game = game
        self.config = Config(game.port, **values)
        self.bus = MessageBus()
        self.bus.start()
        self.service = TelemetryService(self.bus, self.config)
        self.captures = CaptureController(self.bus, self.service, folder=REVIEW / "out" / "captures")
        self.services = AppServices(self.bus, self.config, self.service, self.captures)
        self.window = MainWindow(self.bus, self.config, self.services, self.captures, "1.2.3", tray_factory=NoTray)
        self.page = self.window.actions
        self.surface = self.window.frame.window.surface
        self.window.tabs.select(ACTIONS_TAB)

    def connect(self):
        self.services.start("telemetry")
        return self.until(lambda: self.page.groups and self.page._usable())

    def until(self, condition, seconds=5.0):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.pump()
            if condition():
                return True
            time.sleep(0.002)
        return False

    @staticmethod
    def pump():
        app.ProcessPendingEvents()
        wx.Yield()

    def wait(self, until_at):
        while time.monotonic() < until_at:
            self.pump()
            time.sleep(0.001)

    def mouse(self, kind, x, y):
        """A mouse message as wx hands it to the window, in logical coordinates."""
        pane = self.window.frame.window
        event = wx.MouseEvent(kind)
        event.SetEventObject(pane)
        event.SetPosition(wx.Point(round(x * pane.scale), round(y * pane.scale)))
        pane.ProcessEvent(event)

    def centre(self, widget):
        x, y, w, h = widget.rect
        return x + w / 2, y + h / 2

    def click(self, x, y):
        self.mouse(wx.wxEVT_MOTION, x, y)
        self.mouse(wx.wxEVT_LEFT_DOWN, x, y)
        self.mouse(wx.wxEVT_LEFT_UP, x, y)

    def double_click(self, x, y, interval, held=0.06):
        """The four messages of a double click, `interval` s from press to press."""
        start = time.monotonic()
        self.mouse(wx.wxEVT_MOTION, x, y)
        self.mouse(wx.wxEVT_LEFT_DOWN, x, y)
        self.wait(start + held)
        self.mouse(wx.wxEVT_LEFT_UP, x, y)
        self.wait(start + interval)
        self.mouse(wx.wxEVT_LEFT_DCLICK, x, y)
        self.wait(start + interval + held)
        self.mouse(wx.wxEVT_LEFT_UP, x, y)

    def open(self, title):
        x, y, w, _h = self.page.groups[title].rect
        self.click(x + 60, y + 11)

    def close(self):
        self.game.closing.set()
        self.window.quit()
        self.bus.stop()
        self.game.close()


def say(*parts):
    print(" ".join(str(part) for part in parts).encode("ascii", "backslashreplace").decode("ascii"), flush=True)


def nothing_shown():
    say("shown on the desktop:", SHOWN, "| win32:", sorted(set(WIN32_CALLS)), "| wx focus and capture (recorded, not run):",
        sorted(set(WX_CALLS)))
