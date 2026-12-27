"""The whole app, started by gui.main() as the player starts it, with everything that is seen or touched
replaced by a recorder: no window, tray, balloon or overlay, no real game folder, process, config or port 2942.

A made-up game folder with a USER.cfg of its own; the app starts with the game closed, writes its lines there,
the made-up game starts and takes the passphrase from them, and the app connects, shows the group rows... and
sends one action for a double click. usage: whole_app.py <tree>
"""
import json
import os
import sys
import tempfile
import threading
import time
from functools import partial
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = Path(sys.argv[1]).resolve()
os.environ["REVIEW_TREE"] = str(TREE)
sys.argv = [sys.argv[0]]
sys.path.insert(0, str(HERE))
import guards  # noqa: E402 - the desktop guards, before anything of the app
from guards import NoTray, SHOWN, WIN32_CALLS, wx  # noqa: E402

import grpc  # noqa: E402
import gui  # noqa: E402
from helpers.core import config_utils  # noqa: E402
from helpers.core.game_cfg import cfg_passphrase  # noqa: E402
from helpers.overlay import overlay as overlay_module  # noqa: E402
from helpers.services import game_setup as setup_module  # noqa: E402
from helpers.ui import main_window as window_module  # noqa: E402
from wxhud.testing import double_click  # noqa: E402

bad = []


def check(name, ok, detail=""):
    print(f"{'OK  ' if ok else 'FAIL'} {name}  {detail}".encode("ascii", "backslashreplace").decode("ascii"), flush=True)
    if not ok:
        bad.append(name)


class NoOverlayWindow:
    """What LayeredWindow is to the overlay, in memory."""
    made = []

    def __init__(self, x, y, width, height, title=""):
        import ctypes
        self.stride = width * 4
        self.bits = (ctypes.c_ubyte * (self.stride * height))()
        self.x, self.y, self.width, self.height, self.presents, self.on_mouse = x, y, width, height, 0, None
        NoOverlayWindow.made.append(self)

    def rect(self):
        return self.x, self.y, self.width, self.height

    def present(self, *_args, **_kwargs):
        self.presents += 1

    def __getattr__(self, name):
        if name in ("show", "hide", "move", "set_click_through", "capture", "destroy"):
            return lambda *_args, **_kwargs: None
        raise AttributeError(name)


class Tray(NoTray):
    balloons = []

    def balloon(self, *args):
        Tray.balloons.append(args)


class LockedGame(guards.Game):
    """The made-up game with a passphrase: it takes the one its USER.cfg has when it starts."""

    def __init__(self, install, port):
        self.words = cfg_passphrase(install)
        super().__init__(port=port, listed=[("v_lights", "lights_controller", False), ("v_eject", "seat_general", False)])

    def TelemetryStream(self, request, context):
        if dict(context.invocation_metadata()).get("authorization") != f"Bearer {self.words}":
            context.abort(grpc.StatusCode.UNAUTHENTICATED, "no")
        yield from super().TelemetryStream(request, context)


def free_port():
    import socket
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


wx.App.MainLoop  # the real loop runs: only what shows is replaced
overlay_module.LayeredWindow = NoOverlayWindow
setup_module.GameSetup = partial(setup_module.GameSetup, processes=lambda _exe: [])  # never the real processes
RealWindow, windows = window_module.MainWindow, []


def main_window(*args, **kwargs):
    windows.append(RealWindow(*args, tray_factory=Tray, **kwargs))
    return windows[-1]


window_module.MainWindow = main_window
gui.guard_single_instance = lambda *_args, **_kwargs: True  # the player's own app keeps its mutex
gui.set_app_id = lambda *_args, **_kwargs: None

with tempfile.TemporaryDirectory(dir=HERE) as tmp:
    live = Path(tmp) / "StarCitizen" / "LIVE"
    (live / "Bin64").mkdir(parents=True)
    (live / "Bin64" / "StarCitizen.exe").write_bytes(b"")
    (live / "Game.log").write_text("<2026-12-25T12:00:00.000Z> Log started\n", encoding="utf-8")
    (live / "USER.cfg").write_bytes(b"g_language = english\r\n")
    config_utils.CONFIG_PATH = Path(tmp) / "config.json"
    port = free_port()
    config_utils.CONFIG_PATH.write_text(json.dumps({
        "config_version": "v0.1.0-old", "gone_since": {"long": 1}, "telemetry": {"target": f"127.0.0.1:{port}",
        "passphrase_env": "SCDASH_NO_SUCH"}, "game": {"installs": {"LIVE": str(live)}}, "realtime": {"enabled": False},
        "actions": {"favourites": ["v_lights"]}}), encoding="utf-8")
    config_utils.ConfigManager._instance = None
    game, steps, times = [], [], {}
    began = time.monotonic()

    def saved():
        return json.loads(config_utils.CONFIG_PATH.read_text(encoding="utf-8"))

    def step():
        """Runs every 50 ms inside the app's own loop; one thing after another."""
        window = windows[-1]
        now = time.monotonic() - began
        if {"atlas-keeper", "point-watcher"} <= {thread.name for thread in threading.enumerate()}:
            times.setdefault("atlas", now)
        if now > 40:
            check("it all happens in time", False, steps)
            window.quit()
            wx.GetApp().ExitMainLoop()
            return
        if "lines" not in times:
            if b"server.game.telemetry.passphrase" in (live / "USER.cfg").read_bytes():
                times["lines"] = now
                game.append(LockedGame(live, port))  # the player starts the game
        elif "actions" not in times:
            if window.actions.groups and window.actions._usable():
                times["actions"] = now
                window.tabs.select(window_module.ACTIONS_TAB)
        elif "sent" not in times:
            surface = window.frame.window.surface
            press = window.actions.rows["v_lights"][0].press
            x, y, w, h = press.rect
            double_click(surface, x + w / 2, y + h / 2)
            times["sent"] = now
        elif now - times["sent"] > 1.0:
            window.quit()
            wx.GetApp().ExitMainLoop()
            return
        wx.CallLater(50, step)

    real_app = wx.App
    wx.App = lambda *_args, **_kwargs: (wx.CallLater(50, step), guards.app)[1]  # one wx.App in a process
    try:
        gui.main()
    finally:
        wx.App = real_app
    config = saved()
    words = cfg_passphrase(live)
    check("the app's lines are in USER.cfg, after what the player had",
          (live / "USER.cfg").read_bytes().startswith(b"g_language = english\r\n") and bool(words), f"{times.get('lines', -1):.1f} s")
    check("the balloon says so", any("telemetry" in str(b).lower() for b in Tray.balloons), Tray.balloons)
    check("the passphrase is in SETTINGS' key too", config["telemetry"].get("passphrase") == words)
    check("the old version's leftover is gone and the rest stays", "gone_since" not in config and config["config_version"] != "v0.1.0-old"
          and config["actions"]["favourites"] == ["v_lights"], sorted(config))
    check("the app connects to the game and has its actions", "actions" in times,
          f"{times.get('actions', -1) - times.get('lines', 0):.1f} s after the game started")
    check("a double click on PRESS reaches the game once", game and game[0].presses == [("v_lights", "OK")], game and game[0].presses)
    check("the overlay drew", NoOverlayWindow.made and NoOverlayWindow.made[0].presents > 0,
          [w.presents for w in NoOverlayWindow.made])
    check("the keeper of the atlas and who hears /showlocation ran, and ended with the app", "atlas" in times and
          not [t.name for t in threading.enumerate() if t.name in ("atlas-keeper", "point-watcher")], times.get("atlas"))
    check("it ended by itself, with no thread of the app left", not [t.name for t in threading.enumerate() if t is not threading.main_thread()
          and not t.daemon and "ThreadPool" not in t.name], [t.name for t in threading.enumerate()][:12])
    if game:
        game[0].close()
check("nothing reached the desktop", not [s for s in SHOWN if s != "HudFrame.Raise"] and not [c for c in WIN32_CALLS if "Show" in c or "Notify" in c],
      (SHOWN, sorted(set(WIN32_CALLS))))
print("all good" if not bad else f"FAILED: {bad}")
sys.stdout.flush()
os._exit(1 if bad else 0)
