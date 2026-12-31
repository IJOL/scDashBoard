r"""Tests for AppServices (helpers.core.app_services), the one owner of the
app's parts: telemetry, the group (realtime), Game.log and the overlay.

Run from the project root:  .venv\Scripts\python.exe tests\test_app_services.py

Plan 4, Task 1. Every part is a fake handed in through `factories` (the
telemetry service and the capture controller are fakes too), the config is
a fake that never touches config.json, and the bus is a real MessageBus.
A wx.App exists only so the overlay hop (wx.CallAfter) can run; nothing is
ever shown. The last section checks that gui.py, imported from source, puts
wxhud on the path (in a child process, since this script puts it there
itself).
"""

import logging
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WXHUD_SRC = ROOT / "packages" / "wxhud" / "src"
sys.path.insert(0, str(WXHUD_SRC))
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


# 1. gui.py puts wxhud on the path when run from source ------------------------------
# wxhud is never installed (plan 4, "wxhud on the path"); this script puts it on
# sys.path itself, so the check runs in a child process that does not.

def _child(code):
    return subprocess.run(
        [sys.executable, "-B", "-I", "-c", code, str(ROOT / "src")],
        cwd=str(ROOT), capture_output=True, text=True, timeout=120,
    )


def _last_line(text):
    """The error line of a child's stderr (not its whole traceback)."""
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return lines[-1] if lines else ""


def gui_path_checks():
    bare = _child("import sys; sys.path.insert(0, sys.argv[1]); import wxhud")
    check("without gui.py wxhud is not importable (it is never installed)",
          bare.returncode != 0 and "wxhud" in _last_line(bare.stderr), (bare.returncode, _last_line(bare.stderr)))
    with_gui = _child("import sys; sys.path.insert(0, sys.argv[1]); import gui; import wxhud; "
                      "print(wxhud.__file__)")
    printed = with_gui.stdout.strip().splitlines()[-1] if with_gui.stdout.strip() else ""
    inside = False
    if printed:
        try:
            Path(printed).resolve().relative_to(WXHUD_SRC.resolve())
            inside = True
        except ValueError:
            inside = False
    check("importing gui.py from source makes `import wxhud` work, from packages/wxhud/src",
          with_gui.returncode == 0 and inside,
          (with_gui.returncode, printed or _last_line(with_gui.stderr)))


section("gui.py and wxhud", gui_path_checks)


# gui.py's main() cannot run here (it opens the app), so this reads its code:
# it hands the parts to AppServices instead of making them itself.

def gui_wiring_checks():
    import ast

    tree = ast.parse((ROOT / "src" / "gui.py").read_text(encoding="utf-8"))
    called = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            called.add(func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else "")
    makes_parts = sorted(called & {"Overlay", "RealtimeBridge", "GameLogService"})
    check("gui.py builds AppServices and calls start_configured()",
          "AppServices" in called and "start_configured" in called, sorted(called & {"AppServices", "start_configured"}))
    check("gui.py no longer makes the overlay, the realtime bridge or the Game.log service itself",
          not makes_parts, makes_parts)


section("gui.py wiring", gui_wiring_checks)


def game_setup_wiring_checks():
    # Zero setup (2026-12-25): the window hears the first notice, the parts start knowing
    # the install, and the thread ends before the bus it publishes on.
    import ast

    source = (ROOT / "src" / "gui.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main")
    lines = {}
    for node in ast.walk(main):
        if isinstance(node, ast.Call):
            lines.setdefault(ast.unparse(node.func), node.lineno)
    order = [lines.get(name) for name in ("MainWindow", "setup.start", "services.start_configured", "app.MainLoop",
                                          "window.quit", "setup.stop", "bus.stop")]
    check("the game setup starts after the window is built and before the parts, and stops before the bus",
          None not in order and order == sorted(order), order)
    left = lines.get("remove_browser_folder")
    check("what the panel's browser left behind goes before the parts start, which may open it again", left is not None and left < lines["services.start_configured"], left)
    made = [ast.unparse(node) for node in ast.walk(main)
            if isinstance(node, ast.Call) and ast.unparse(node.func) == "GameSetup"]
    check("only the packaged exe looks at its own folder",
          len(made) == 1 and "app_dir() if is_frozen() else None" in made[0], made)
    check("the exe's self-test imports it", '"helpers.services.game_setup"' in source)


section("the game setup in gui.py", game_setup_wiring_checks)


# 2026-12-21 (user): "cuando la ventana está visible no tiene el icono de la app
# sino el genérico". From source the window belongs to the base Python's
# pythonw.exe, and Windows groups taskbar buttons by the process's application
# id: the app takes an id of its own before any window exists.

class FakeShell32:
    def __init__(self, result=0, error=None):
        self.result, self.error, self.ids = result, error, []

    def SetCurrentProcessExplicitAppUserModelID(self, app_id):  # noqa: N802 - the Win32 name
        self.ids.append(app_id)
        if self.error is not None:
            raise self.error
        return self.result


def app_id_checks():
    import ast

    import gui

    shell = FakeShell32()
    check("set_app_id gives the process the app's own taskbar identity",
          gui.set_app_id(shell) is True and shell.ids == ["IJOL.scDashBoard"], shell.ids)
    check("an HRESULT error is False, never raised", gui.set_app_id(FakeShell32(result=-2147024809)) is False)
    check("a call that raises is False, never raised", gui.set_app_id(FakeShell32(error=OSError("no shell32"))) is False)

    tree = ast.parse((ROOT / "src" / "gui.py").read_text(encoding="utf-8"))
    main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main")
    lines = {}
    for node in ast.walk(main):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
            lines.setdefault(name, node.lineno)
    order = (lines.get("set_app_id"), lines.get("App"), lines.get("MainWindow"))
    check("main() takes the identity before wx.App() and before the window",
          None not in order and order[0] < order[1] < order[2], order)


section("the taskbar identity", app_id_checks)

# 2. The module ----------------------------------------------------------------------

try:
    from helpers.core.app_services import PARTS, SWITCH_KEYS, AppServices
except ImportError as exc:
    check("helpers.core.app_services imports AppServices, PARTS and SWITCH_KEYS", False,
          f"{type(exc).__name__}: {exc}")
    finish()

check("helpers.core.app_services imports AppServices, PARTS and SWITCH_KEYS", True)

import wx  # noqa: E402

from helpers.core.channels import GAMELOG_CHANNEL, PARTICIPANTS_CHANNEL  # noqa: E402
from helpers.core.message_bus import MessageBus  # noqa: E402

app = wx.App(False)
wx.Log.SetActiveTarget(wx.LogStderr())  # a wx log error must never become a message box


class Collect(logging.Handler):
    """Keeps every log record (the services warn on a part that fails; the
    bus logs a subscriber that raises) instead of printing it."""

    def __init__(self):
        super().__init__(logging.DEBUG)
        self.records = []

    def emit(self, record):
        self.records.append(record)

    def bus_errors(self):
        return [r for r in self.records if r.name == "helpers.core.message_bus" and r.levelno >= logging.ERROR]


collected = Collect()
logging.getLogger().addHandler(collected)

SYNC = "test.sync"
OVERLAY_CHANNELS = (PARTICIPANTS_CHANNEL, GAMELOG_CHANNEL)
ALL_OFF = {"telemetry.auto_connect": False, "realtime.enabled": False,
           "gamelog.enabled": False, "overlay.enabled": False, "web.enabled": False}
ALL_ON = {key: True for key in ALL_OFF}
FACTORY_PARTS = ("realtime", "gamelog", "overlay", "web")


# 3. Fakes -----------------------------------------------------------------------------

class RecordingBus(MessageBus):
    """A real MessageBus that also keeps which subscriptions are live, seen
    only through its public subscribe/unsubscribe."""

    def __init__(self):
        super().__init__()
        self._live_lock = threading.Lock()
        self.live = {}

    def subscribe(self, channel, callback):
        subscription = super().subscribe(channel, callback)
        with self._live_lock:
            self.live[subscription] = channel
        return subscription

    def unsubscribe(self, subscription_id):
        super().unsubscribe(subscription_id)
        with self._live_lock:
            self.live.pop(subscription_id, None)

    def count(self, *channels):
        with self._live_lock:
            return sum(1 for channel in self.live.values() if channel in channels)

    def count_all(self):
        with self._live_lock:
            return sum(1 for channel in self.live.values() if channel != SYNC)


class FakeConfig:
    """get/set/save/all over a dict; `saved` is what would be on disk
    (ConfigManager.set saves unless save=False)."""

    def __init__(self, values):
        self.values = dict(values)
        self.saved = dict(values)
        self.writes = []

    def get(self, path, default=None):
        return self.values.get(path, default)

    def set(self, path, value, save=True):
        self.values[path] = value
        self.writes.append(path)
        if save:
            self.saved = dict(self.values)

    def save(self):
        self.saved = dict(self.values)

    def all(self):
        return dict(self.values)


class FakeService:
    """The TelemetryService as AppServices sees it."""

    def __init__(self):
        self.is_running = False
        self.starts = 0
        self.stops = 0
        self.start_error = None
        self.stop_error = None

    def start(self):
        self.starts += 1
        if self.start_error is not None:
            raise self.start_error
        self.is_running = True

    def stop(self):
        self.stops += 1
        if self.stop_error is not None:
            raise self.stop_error  # like the real one: still running when its client's stop raised
        self.is_running = False


class FakeCaptures:
    def __init__(self):
        self.playing = False


class FakePart:
    """A realtime bridge or a Game.log service: start() and stop(timeout)."""

    def __init__(self, name, bus, config, start_error=None, stop_error=None):
        self.name, self.bus, self.config = name, bus, config
        self.start_error, self.stop_error = start_error, stop_error
        self.starts = 0
        self.stops = 0
        self.leave_group = []  # the leave_group of each stop

    def start(self):
        self.starts += 1
        if self.start_error is not None:
            raise self.start_error

    def stop(self, timeout=5.0, leave_group=False):
        self.stops += 1
        self.leave_group.append(leave_group)
        if self.stop_error is not None:
            raise self.stop_error


class FakeOverlay:
    """The Overlay's interface: show(), set_participants(), add_event(),
    stop() -- and no start(), like the real one (its factory shows it)."""

    def __init__(self, bus, config, stop_error=None):
        self.name, self.bus, self.config = "overlay", bus, config
        self.stop_error = stop_error
        self.shows = 0
        self.stops = 0
        self.participants = []
        self.events = []
        self.off_main_thread = 0

    def _note_thread(self):
        if threading.current_thread() is not threading.main_thread():
            self.off_main_thread += 1

    def show(self):
        self.shows += 1

    def set_participants(self, participants):
        self._note_thread()
        self.participants.append(participants)

    def add_event(self, kind, text, replay=False):
        self._note_thread()
        self.events.append((kind, text))

    def stop(self):
        self.stops += 1
        if self.stop_error is not None:
            raise self.stop_error


class Factories:
    """The `factories` mapping, recording every part it makes."""

    def __init__(self):
        self.calls = {name: [] for name in FACTORY_PARTS}
        self.made = {name: [] for name in FACTORY_PARTS}
        self.factory_error = {name: None for name in FACTORY_PARTS}
        self.start_error = {name: None for name in FACTORY_PARTS}
        self.stop_error = {name: None for name in FACTORY_PARTS}

    def mapping(self):
        return {name: self._factory(name) for name in FACTORY_PARTS}

    def _factory(self, name):
        def make(bus, config):
            self.calls[name].append((bus, config))
            if self.factory_error[name] is not None:
                raise self.factory_error[name]
            if name == "overlay":
                part = FakeOverlay(bus, config, stop_error=self.stop_error[name])
                part.show()  # as the default overlay factory does
            else:
                part = FakePart(name, bus, config, start_error=self.start_error[name],
                                stop_error=self.stop_error[name])
            self.made[name].append(part)
            return part
        return make

    def last(self, name):
        return self.made[name][-1] if self.made[name] else None

    def starts(self, name):
        return sum(part.starts for part in self.made[name] if hasattr(part, "starts"))

    def stops(self, name):
        return sum(part.stops for part in self.made[name])


buses = []


class Env:
    def __init__(self, values=ALL_OFF):
        self.bus = RecordingBus()
        self.bus.start()
        buses.append(self.bus)
        self.config = FakeConfig(values)
        self.service = FakeService()
        self.captures = FakeCaptures()
        self.parts = Factories()
        self.services = AppServices(self.bus, self.config, self.service, self.captures,
                                    factories=self.parts.mapping())

    def stops(self, part):
        return self.service.stops if part == "telemetry" else self.parts.stops(part)


def attempt(fn, *args):
    """(result, exception): a call that raises fails its check, never the script."""
    try:
        return fn(*args), None
    except Exception as exc:
        return None, exc


def pump_until(predicate, timeout=3.0):
    """Run the wx hops (wx.CallAfter) until `predicate` holds."""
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
    """Wait until the bus delivered everything published so far and every
    wx.CallAfter its subscribers posted has run (both queues are FIFO)."""
    arrived = []
    subscription = bus.subscribe(SYNC, lambda _message: wx.CallAfter(arrived.append, True))
    bus.publish(SYNC, None)
    ok = pump_until(lambda: bool(arrived))
    bus.unsubscribe(subscription)
    return ok


def errors_of(services):
    return {part: services.last_error(part) for part in PARTS}


# 4. The names -----------------------------------------------------------------------------

check("PARTS are telemetry, realtime, gamelog, overlay, web in that order",
      tuple(PARTS) == ("telemetry", "realtime", "gamelog", "overlay", "web"), PARTS)
check("SWITCH_KEYS name the switch settings",
      dict(SWITCH_KEYS) == {"telemetry": "telemetry.auto_connect", "realtime": "realtime.enabled",
                            "gamelog": "gamelog.enabled", "overlay": "overlay.enabled", "web": "web.enabled"}, SWITCH_KEYS)


# 5. Building it starts nothing ---------------------------------------------------------------

def construction_checks():
    env = Env(ALL_ON)
    s = env.services
    check("building AppServices starts nothing",
          all(not env.parts.calls[name] for name in FACTORY_PARTS) and env.service.starts == 0
          and not any(s.running(part) for part in PARTS) and s.overlay is None,
          (env.parts.calls, env.service.starts, [s.running(p) for p in PARTS]))
    check("no part has an error at first", errors_of(s) == {part: "" for part in PARTS}, errors_of(s))
    check("no overlay subscription before the overlay runs", env.bus.count(*OVERLAY_CHANNELS) == 0,
          env.bus.live)
    other = AppServices(env.bus, env.config, env.service, env.captures,
                        factories=env.parts.mapping(), channel_override="t1-test-channel")
    check("AppServices takes channel_override and still starts nothing",
          not other.running("realtime") and not env.parts.calls["realtime"])


section("construction", construction_checks)


# 6. start, stop and running, part by part ------------------------------------------------------

def factory_part_checks(name):
    env = Env()
    s = env.services
    _, exc = attempt(s.start, name)
    part = env.parts.last(name)
    check(f"start({name}) makes the part with the bus and the config, and it runs",
          exc is None and s.running(name) and env.parts.calls[name] == [(env.bus, env.config)],
          (exc, s.running(name), len(env.parts.calls[name]), s.last_error(name)))
    if name != "overlay":
        check(f"start({name}) starts the part once", part is not None and part.starts == 1,
              part and part.starts)
    else:
        check("start(overlay) makes `overlay` the live overlay", part is not None and s.overlay is part,
              (s.overlay, part))
    check(f"start({name}) leaves the other parts alone",
          not any(s.running(other) for other in PARTS if other != name)
          and all(not env.parts.calls[other] for other in FACTORY_PARTS if other != name),
          [s.running(p) for p in PARTS])
    _, exc = attempt(s.start, name)
    check(f"start({name}) of a running part does nothing",
          exc is None and s.running(name) and len(env.parts.calls[name]) == 1
          and env.parts.starts(name) == (0 if name == "overlay" else 1)
          and env.parts.stops(name) == 0,
          (exc, len(env.parts.calls[name]), env.parts.starts(name), env.parts.stops(name)))
    _, exc = attempt(s.stop, name)
    check(f"stop({name}) stops the part once and it no longer runs",
          exc is None and not s.running(name) and part is not None and part.stops == 1,
          (exc, s.running(name), part and part.stops))
    if name == "overlay":
        check("stop(overlay) leaves `overlay` None", s.overlay is None, s.overlay)
    _, exc = attempt(s.stop, name)
    check(f"stop({name}) of a stopped part does nothing",
          exc is None and not s.running(name) and env.parts.stops(name) == 1
          and len(env.parts.calls[name]) == 1,
          (exc, env.parts.stops(name), len(env.parts.calls[name])))
    _, exc = attempt(s.start, name)
    check(f"start({name}) after a stop makes a fresh part",
          exc is None and s.running(name) and len(env.parts.calls[name]) == 2
          and env.parts.last(name) is not part,
          (exc, s.running(name), len(env.parts.calls[name])))
    attempt(s.stop, name)


for _name in FACTORY_PARTS:
    section(f"start/stop {_name}", lambda name=_name: factory_part_checks(name))


def telemetry_checks():
    env = Env()
    s = env.services
    _, exc = attempt(s.start, "telemetry")
    check("start(telemetry) starts the telemetry service",
          exc is None and env.service.starts == 1 and s.running("telemetry"),
          (exc, env.service.starts, s.running("telemetry"), s.last_error("telemetry")))
    check("start(telemetry) makes no other part", all(not env.parts.calls[n] for n in FACTORY_PARTS))
    _, exc = attempt(s.start, "telemetry")
    check("start(telemetry) of a running service does nothing",
          exc is None and env.service.starts == 1 and env.service.stops == 0,
          (exc, env.service.starts, env.service.stops))
    _, exc = attempt(s.stop, "telemetry")
    check("stop(telemetry) stops the service", exc is None and env.service.stops == 1
          and not s.running("telemetry"), (exc, env.service.stops))
    _, exc = attempt(s.stop, "telemetry")
    check("stop(telemetry) of a stopped service does nothing", exc is None and env.service.stops == 1,
          (exc, env.service.stops))
    # The capture controller starts and stops the service itself (Stop after a
    # replay brings it back): running() follows the service, not a copy.
    env.service.is_running = True
    check("running(telemetry) follows the service when someone else started it", s.running("telemetry"))
    _, exc = attempt(s.stop, "telemetry")
    check("stop(telemetry) stops a service someone else started",
          exc is None and env.service.stops == 2 and not s.running("telemetry"), (exc, env.service.stops))


section("telemetry", telemetry_checks)


# 7. The telemetry lock while a capture plays --------------------------------------------------

def lock_checks():
    env = Env()
    s = env.services
    env.captures.playing = True
    _, exc = attempt(s.start, "telemetry")
    check("start(telemetry) while a capture plays does nothing",
          exc is None and env.service.starts == 0 and not s.running("telemetry"),
          (exc, env.service.starts))
    message = s.last_error("telemetry")
    check("last_error(telemetry) says a capture is playing",
          isinstance(message, str) and "capture" in message.lower() and "play" in message.lower(), message)
    _, exc = attempt(s.start, "realtime")
    check("the lock is telemetry's only: the group still starts while a capture plays",
          exc is None and s.running("realtime"), (exc, s.last_error("realtime")))
    _, exc = attempt(s.set_enabled, "telemetry", True)
    check("set_enabled(telemetry, True) while a capture plays saves the switch and starts nothing",
          exc is None and env.config.saved.get("telemetry.auto_connect") is True and env.service.starts == 0,
          (exc, env.config.saved.get("telemetry.auto_connect"), env.service.starts))
    env.captures.playing = False
    _, exc = attempt(s.start, "telemetry")
    check("once the capture stops, start(telemetry) starts it",
          exc is None and env.service.starts == 1 and s.running("telemetry"), (exc, env.service.starts))
    attempt(s.close)


section("telemetry lock", lock_checks)


# 8. set_enabled: the switch is the setting -----------------------------------------------------

def set_enabled_checks(part):
    env = Env()
    s = env.services
    key = SWITCH_KEYS[part]
    _, exc = attempt(s.set_enabled, part, True)
    check(f"set_enabled({part}, True) saves {key} and starts it",
          exc is None and env.config.saved.get(key) is True and set(env.config.writes) == {key}
          and s.running(part),
          (exc, env.config.saved.get(key), env.config.writes, s.running(part), s.last_error(part)))
    _, exc = attempt(s.set_enabled, part, True)
    started = env.service.starts if part == "telemetry" else len(env.parts.calls[part])
    check(f"set_enabled({part}, True) on a running part saves and does not start it again",
          exc is None and env.config.saved.get(key) is True and started == 1 and s.running(part),
          (exc, started))
    _, exc = attempt(s.set_enabled, part, False)
    check(f"set_enabled({part}, False) saves {key} off and stops it",
          exc is None and env.config.saved.get(key) is False and set(env.config.writes) == {key}
          and not s.running(part) and env.stops(part) == 1,
          (exc, env.config.saved.get(key), env.config.writes, s.running(part), env.stops(part)))
    _, exc = attempt(s.set_enabled, part, False)
    check(f"set_enabled({part}, False) on a stopped part saves and stops nothing",
          exc is None and env.config.saved.get(key) is False and env.stops(part) == 1, (exc, env.stops(part)))


for _part in PARTS:
    section(f"set_enabled {_part}", lambda part=_part: set_enabled_checks(part))


# 9. A part that cannot start ------------------------------------------------------------------

def failure_checks():
    env = Env()
    s = env.services
    env.parts.factory_error["realtime"] = RuntimeError("no server")
    _, exc = attempt(s.start, "realtime")
    check("a factory that raises raises nothing to the caller", exc is None, repr(exc))
    check("a factory that raises leaves the part stopped and the message in last_error",
          not s.running("realtime") and "no server" in s.last_error("realtime"),
          (s.running("realtime"), s.last_error("realtime")))

    env.parts.start_error["gamelog"] = OSError("no install folder")
    _, exc = attempt(s.start, "gamelog")
    check("a start() that raises raises nothing to the caller", exc is None, repr(exc))
    check("a start() that raises leaves the part stopped and the message in last_error",
          not s.running("gamelog") and "no install folder" in s.last_error("gamelog"),
          (s.running("gamelog"), s.last_error("gamelog")))

    env.service.start_error = RuntimeError("telemetry would not start")
    _, exc = attempt(s.start, "telemetry")
    check("a telemetry start that raises raises nothing, leaves it stopped, keeps the message",
          exc is None and not s.running("telemetry") and "telemetry would not start" in s.last_error("telemetry"),
          (exc, s.running("telemetry"), s.last_error("telemetry")))

    env.parts.factory_error["overlay"] = RuntimeError("no screen")
    _, exc = attempt(s.start, "overlay")
    check("an overlay that cannot be made: nothing raised, no overlay, the message kept",
          exc is None and not s.running("overlay") and s.overlay is None and "no screen" in s.last_error("overlay"),
          (exc, s.running("overlay"), s.overlay, s.last_error("overlay")))
    check("an overlay that cannot be made leaves no overlay subscription",
          env.bus.count(*OVERLAY_CHANNELS) == 0, env.bus.live)

    env2 = Env()
    s2 = env2.services
    env2.parts.factory_error["realtime"] = RuntimeError("no server")
    _, exc = attempt(s2.set_enabled, "realtime", True)
    check("set_enabled on a part whose factory raises raises nothing", exc is None, repr(exc))
    check("set_enabled saves the switch even when the part cannot start",
          env2.config.saved.get("realtime.enabled") is True and not s2.running("realtime")
          and "no server" in s2.last_error("realtime"),
          (env2.config.saved.get("realtime.enabled"), s2.running("realtime"), s2.last_error("realtime")))
    env2.parts.start_error["gamelog"] = OSError("no install folder")
    _, exc = attempt(s2.set_enabled, "gamelog", True)
    check("set_enabled saves the switch even when the part's start() raises",
          exc is None and env2.config.saved.get("gamelog.enabled") is True and not s2.running("gamelog"),
          (exc, env2.config.saved.get("gamelog.enabled"), s2.running("gamelog")))
    env2.service.start_error = RuntimeError("telemetry would not start")
    _, exc = attempt(s2.set_enabled, "telemetry", True)
    check("set_enabled saves the switch even when telemetry cannot start",
          exc is None and env2.config.saved.get("telemetry.auto_connect") is True and not s2.running("telemetry"),
          (exc, env2.config.saved.get("telemetry.auto_connect"), s2.running("telemetry")))
    check("a part that never failed has no error", s2.last_error("overlay") == "", s2.last_error("overlay"))

    env2.parts.factory_error["realtime"] = None
    _, exc = attempt(s2.start, "realtime")
    check("a part that failed starts once the cause is gone", exc is None and s2.running("realtime"),
          (exc, s2.last_error("realtime")))
    attempt(s2.close)


section("failures", failure_checks)


# 10. The overlay's feeds: group rows and Game.log events -------------------------------------

def overlay_wiring_checks():
    errors_before = len(collected.bus_errors())
    env = Env()
    s = env.services
    rows = [{"handle": "Ally", "ship": "Cutlass"}]
    attempt(s.start, "realtime")
    env.bus.publish(PARTICIPANTS_CHANNEL, rows)
    check("the bus and the wx hop settle", settle(env.bus))
    check("no overlay subscription while only the group runs", env.bus.count(*OVERLAY_CHANNELS) == 0,
          env.bus.live)
    attempt(s.stop, "realtime")

    _, exc = attempt(s.start, "overlay")
    first = env.parts.last("overlay")
    check("the overlay runs for the wiring checks", exc is None and first is not None and s.running("overlay"),
          (exc, s.last_error("overlay")))
    if first is None:
        return
    check("while the overlay runs it is subscribed to the group rows and the Game.log events",
          env.bus.count(PARTICIPANTS_CHANNEL) >= 1 and env.bus.count(GAMELOG_CHANNEL) >= 1, env.bus.live)
    env.bus.publish(PARTICIPANTS_CHANNEL, rows)
    env.bus.publish(GAMELOG_CHANNEL, {"kind": "kill", "text": "Ally destroyed a Buccaneer"})
    settle(env.bus)
    check("group rows reach overlay.set_participants (the overlay alone, no group needed)",
          first.participants == [rows], first.participants)
    check("Game.log events reach overlay.add_event(kind, text)",
          first.events == [("kill", "Ally destroyed a Buccaneer")], first.events)
    played = []
    first.add_event = lambda kind, text, replay=False: played.append((text, replay))
    env.bus.publish(GAMELOG_CHANNEL, {"kind": "kill", "text": "played", "_replay": True})
    settle(env.bus)
    check("... and one of a capture says so (2026-12-30)", played == [("played", True)], played)
    del first.add_event
    check("the overlay is fed on the wx main thread (wx.CallAfter)", first.off_main_thread == 0,
          first.off_main_thread)

    attempt(s.stop, "overlay")
    check("stopping the overlay removes both subscriptions", env.bus.count(*OVERLAY_CHANNELS) == 0,
          env.bus.live)
    env.bus.publish(PARTICIPANTS_CHANNEL, [{"handle": "Late"}])
    env.bus.publish(GAMELOG_CHANNEL, {"kind": "kill", "text": "late event"})
    settle(env.bus)
    check("a stopped overlay gets nothing more",
          first.participants == [rows] and len(first.events) == 1, (first.participants, first.events))

    attempt(s.start, "overlay")
    second = env.parts.last("overlay")
    check("the overlay runs again", second is not None and second is not first and s.running("overlay"))
    if second is None or second is first:
        return
    env.bus.publish(PARTICIPANTS_CHANNEL, [{"handle": "Again"}])
    env.bus.publish(GAMELOG_CHANNEL, {"kind": "death", "text": "again"})
    settle(env.bus)
    check("a restarted overlay is fed exactly once per message",
          second.participants == [[{"handle": "Again"}]] and second.events == [("death", "again")],
          (second.participants, second.events))
    check("the first overlay stays out of it after the restart",
          first.participants == [rows] and len(first.events) == 1, (first.participants, first.events))
    attempt(s.stop, "overlay")
    check("no bus subscriber raised during the wiring checks", len(collected.bus_errors()) == errors_before,
          [r.getMessage() for r in collected.bus_errors()[errors_before:]])


section("overlay wiring", overlay_wiring_checks)


# 11. start_configured follows the switches ---------------------------------------------------

def start_configured_checks():
    env = Env({"telemetry.auto_connect": True, "realtime.enabled": False,
               "gamelog.enabled": True, "overlay.enabled": False})
    s = env.services
    _, exc = attempt(s.start_configured)
    check("start_configured starts the parts switched on and only those",
          exc is None and s.running("telemetry") and s.running("gamelog")
          and not s.running("realtime") and not s.running("overlay")
          and not env.parts.calls["realtime"] and not env.parts.calls["overlay"],
          (exc, [s.running(p) for p in PARTS]))
    attempt(s.close)

    env = Env({"telemetry.auto_connect": False, "realtime.enabled": True,
               "gamelog.enabled": False, "overlay.enabled": True})
    s = env.services
    _, exc = attempt(s.start_configured)
    check("start_configured with the other switches on starts the other parts",
          exc is None and s.running("realtime") and s.running("overlay")
          and not s.running("telemetry") and not s.running("gamelog") and env.service.starts == 0,
          (exc, [s.running(p) for p in PARTS]))
    attempt(s.close)

    env = Env(ALL_ON)
    s = env.services
    env.parts.factory_error["realtime"] = RuntimeError("no server")
    _, exc = attempt(s.start_configured)
    check("start_configured with a part that cannot start raises nothing and starts the rest",
          exc is None and s.running("telemetry") and s.running("gamelog") and s.running("overlay")
          and not s.running("realtime") and "no server" in s.last_error("realtime"),
          (exc, [s.running(p) for p in PARTS], s.last_error("realtime")))
    attempt(s.close)

    env = Env(ALL_ON)
    s = env.services
    env.captures.playing = True
    attempt(s.start_configured)
    check("start_configured while a capture plays leaves telemetry off",
          env.service.starts == 0 and s.running("overlay"), env.service.starts)
    attempt(s.close)


section("start_configured", start_configured_checks)


# 12. close: every running part stopped once ---------------------------------------------------

def close_checks(raising):
    env = Env(ALL_ON)
    s = env.services
    if raising is not None:
        env.parts.stop_error[raising] = RuntimeError(f"{raising} stuck")
    attempt(s.start_configured)
    started = [part for part in PARTS if s.running(part)]
    check(f"close setup ({raising or 'no'} stop raising): all four parts run", started == list(PARTS), started)
    _, exc = attempt(s.close)
    label = f"{raising} raises" if raising else "no stop raises"
    check(f"close() raises nothing ({label})", exc is None, repr(exc))
    counts = {part: env.stops(part) for part in PARTS}
    check(f"close() stops every running part exactly once ({label})",
          counts == {part: 1 for part in PARTS}, counts)
    still = [part for part in PARTS if part != raising and s.running(part)]
    check(f"after close() the parts no longer run ({label})", not still, still)
    check(f"close() leaves no subscription behind ({label})",
          env.bus.count_all() == 0 and s.overlay is None, (env.bus.live, s.overlay))
    _, exc = attempt(s.close)
    again = {part: env.stops(part) for part in PARTS}
    check(f"a second close() does nothing ({label})", exc is None and again == counts, (exc, again))


for _raising in (None, "realtime", "gamelog", "overlay", "web"):
    section(f"close ({_raising})", lambda raising=_raising: close_checks(raising))


def close_more_checks():
    env = Env(ALL_ON)
    s = env.services
    order, real_stop = [], s.stop
    s.stop = lambda part, **how: (order.append(part), real_stop(part, **how))[1]
    attempt(s.start_configured)
    attempt(s.close)
    check("the overlay goes first: the line on it may have the keyboard, and the group takes a while to say goodbye",
          order[:1] == ["overlay"] and sorted(order) == sorted(PARTS), order)

    env = Env(ALL_ON)
    s = env.services
    env.service.stop_error = RuntimeError("telemetry stuck")
    attempt(s.start_configured)
    _, exc = attempt(s.close)
    counts = {part: env.stops(part) for part in PARTS}
    check("close() with a telemetry stop that raises raises nothing and stops each part once",
          exc is None and counts == {part: 1 for part in PARTS}, (exc, counts))

    env = Env()
    s = env.services
    _, exc = attempt(s.close)
    check("close() with nothing running stops nothing",
          exc is None and env.service.stops == 0 and all(env.parts.stops(n) == 0 for n in FACTORY_PARTS),
          (exc, env.service.stops))

    env = Env()
    s = env.services
    attempt(s.start, "overlay")
    first = env.parts.last("overlay")
    attempt(s.close)
    env.bus.publish(PARTICIPANTS_CHANNEL, [{"handle": "After close"}])
    settle(env.bus)
    check("after close() the overlay gets no more group rows",
          first is not None and first.participants == [], first and first.participants)


section("close (more)", close_more_checks)


# 13. The final review's fixes ---------------------------------------------------------------

def review_fix_checks():
    env = Env(ALL_ON)
    s = env.services
    env.parts.factory_error["realtime"] = RuntimeError("no server")
    attempt(s.start, "realtime")
    attempt(s.set_enabled, "realtime", False)
    check("a part switched off keeps no start error", s.last_error("realtime") == "", s.last_error("realtime"))
    attempt(s.close)

    env = Env()
    s = env.services
    env.captures.playing = True
    attempt(s.start, "telemetry")  # refused: a capture plays
    _, exc = attempt(s.set_enabled, "telemetry", True)
    check("the telemetry switch on while a capture plays: Stop will bring it back, and no error is left",
          exc is None and getattr(env.captures, "resume_live", None) is True and s.last_error("telemetry") == ""
          and env.service.starts == 0,
          (exc, getattr(env.captures, "resume_live", None), s.last_error("telemetry"), env.service.starts))
    attempt(s.set_enabled, "telemetry", False)
    check("the telemetry switch off while a capture plays: Stop will leave it off",
          getattr(env.captures, "resume_live", None) is False and env.service.stops == 0,
          (getattr(env.captures, "resume_live", None), env.service.stops))
    attempt(s.close)

    env = Env(ALL_ON)
    s = env.services
    order = []
    real_start = s.start
    s.start = lambda part: (order.append(part), real_start(part))[1]
    attempt(s.start_configured)
    check("start_configured starts the overlay first, so it hears telemetry's first status",
          order[:1] == ["overlay"] and sorted(order) == sorted(PARTS), order)
    attempt(s.close)


section("final review fixes", review_fix_checks)


# 14. Quitting leaves the group; switching it off does not (user decision 2026-12-22) ---------

def leave_checks():
    env = Env(ALL_ON)
    s = env.services
    attempt(s.start_configured)
    realtime, gamelog = env.parts.last("realtime"), env.parts.last("gamelog")
    attempt(s.close)
    check("close() (the app quits) stops the group with leave_group",
          realtime is not None and realtime.leave_group == [True], realtime and realtime.leave_group)
    check("close() stops the other parts as before", gamelog is not None and gamelog.leave_group == [False],
          gamelog and gamelog.leave_group)

    env = Env(ALL_ON)
    s = env.services
    attempt(s.start_configured)
    realtime = env.parts.last("realtime")
    attempt(s.set_enabled, "realtime", False)
    check("switching the group off keeps the group: no leave_group, a quick off and on stays in",
          realtime is not None and realtime.leave_group == [False], realtime and realtime.leave_group)
    attempt(s.close)


section("quit leaves the group", leave_checks)


# 15. The desk of the orders lives as long as the app (2026-12-25) ----------------------------

def desk_checks():
    env = Env(ALL_ON)
    s = env.services
    desk = getattr(s, "orders", None)
    check("the app has one desk for the orders, from the start", desk is not None and desk.state.role == "", desk)
    check("... that presses in the game through the services, and knows of the captures", desk._services is s and s.captures is env.captures)
    made = s._default_factories()["realtime"](env.bus, env.config)
    check("the group's bridge gets it", made._desk is desk and desk.send == made.send_order)
    from helpers.overlay import overlay as overlay_module
    real, asked = overlay_module.Overlay, []

    class Shown:
        def __init__(self, _bus, _config, **how):
            asked.append(how)

        def show(self):
            pass

    overlay_module.Overlay = Shown
    try:
        s._default_factories()["overlay"](env.bus, env.config)
    finally:
        overlay_module.Overlay = real
    check("... and the overlay reads its state", asked and asked[0]["orders"]() is desk.state and set(asked[0]) == {"say", "orders", "places", "maps", "turns", "meeting", "log", "spots", "shared"} and asked[0]["shared"] is s.shared and asked[0]["spots"] is s.spots, asked)
    order, closes = [], desk.close
    desk.close = lambda: (order.append(("orders", env.service.is_running)), closes())
    stop = s.stop
    s.stop = lambda part, **how: (order.append((part, None)), stop(part, **how))[1]
    attempt(s.start_configured)
    attempt(s.close)
    check("the app closes: the desk is the first, while the game still answers", order[:1] == [("orders", True)] and len(order) == 6, order)
    check("... and leaves no subscription", env.bus.count_all() == 0, env.bus.live)

    env = Env(ALL_ON)
    s = env.services

    def breaks():
        raise RuntimeError("stuck")

    s.orders.close = breaks
    attempt(s.start_configured)
    _, exc = attempt(s.close)
    counts = {part: env.stops(part) for part in PARTS}
    check("one that breaks does not keep the rest running", exc is None and counts == {part: 1 for part in PARTS}, (exc, counts))


section("the orders", desk_checks)


def log_says_checks():
    # 2026-12-30 (user): a capture has what the Game.log said, and while it plays the screens have that.
    env = Env(ALL_ON)
    s = env.services
    check("with no Game.log reader there is nothing to say", s.live_log() is None and s._log_says() is None)
    attempt(s.start_configured)
    env.parts.last("gamelog").seen = lambda: "live"
    check("the screens have what the live log says", s._log_says() == "live")
    env.captures.playing, env.captures.seen = True, "the capture's"
    check("while a capture plays they have the capture's", s._log_says() == "the capture's", s._log_says())
    check("... and a recording never asks for that one", s.live_log() == "live")
    env.captures.seen = None
    check("... nor is the live one shown in a capture that has none", s._log_says() is None, s._log_says())
    env.captures.playing = False
    check("... and the live one is back after it", s._log_says() == "live")
    attempt(s.close)
    source = (ROOT / "src" / "gui.py").read_text(encoding="utf-8")
    check("gui.py gives the recorder the live one", "captures.hears(services.live_log)" in source)


section("what the Game.log says", log_says_checks)


def spots_checks():
    env = Env()
    s = env.services
    attempt(s.start_configured)
    check("the saved spots listen to the readings from the start, whichever parts run", env.bus.count("point.reading") == 1, env.bus.live)
    attempt(s.close)
    check("... until the app closes", env.bus.count("point.reading") == 0, env.bus.live)


section("the saved spots", spots_checks)

for _bus in buses:
    _bus.stop()

finish()
