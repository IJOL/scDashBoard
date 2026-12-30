r"""The lead's own checks for AppServices (helpers.core.app_services): the
edge cases the reviewer's tests leave out — unknown part names, the error
message fallback, a part whose start() raised is dropped, start_configured
run twice and with a config that has no switch keys, the exact overlay
subscription counts, a malformed Game.log event, the telemetry lock being
start-only, and the telemetry running state following the service through a
stop that raises.

Run from the project root:  .venv\Scripts\python.exe tests\agent_app_services.py

Every part is a fake handed in through `factories`; the config is a fake
that never touches config.json; the bus is a real MessageBus. A wx.App
exists only so the overlay hop (wx.CallAfter) can run: nothing is shown and
no real overlay, bridge, Game.log service or telemetry client starts.
"""

import logging
import sys
import threading
import time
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


try:
    from helpers.core.app_services import PARTS, AppServices
except ImportError as exc:
    check("helpers.core.app_services imports", False, f"{type(exc).__name__}: {exc}")
    finish()

check("helpers.core.app_services imports", True)

import wx  # noqa: E402

from helpers.core.channels import GAMELOG_CHANNEL, PARTICIPANTS_CHANNEL  # noqa: E402
from helpers.core.message_bus import MessageBus  # noqa: E402

app = wx.App(False)
wx.Log.SetActiveTarget(wx.LogStderr())  # a wx log error must never become a message box


class Collect(logging.Handler):
    """Keeps every log record (the bus logs a subscriber that raises) instead
    of printing it."""

    def __init__(self):
        super().__init__(logging.DEBUG)
        self.records = []

    def emit(self, record):
        self.records.append(record)

    def bus_errors(self):
        return [r for r in self.records
                if r.name == "helpers.core.message_bus" and r.levelno >= logging.ERROR]


collected = Collect()
logging.getLogger().addHandler(collected)

OVERLAY_CHANNELS = (PARTICIPANTS_CHANNEL, GAMELOG_CHANNEL)
ALL_OFF = {"telemetry.auto_connect": False, "realtime.enabled": False,
           "gamelog.enabled": False, "overlay.enabled": False}
ALL_ON = {key: True for key in ALL_OFF}
FACTORY_PARTS = ("realtime", "gamelog", "overlay")


class RecordingBus(MessageBus):
    """A real MessageBus that also keeps which subscriptions are live."""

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
            return len(self.live)


class FakeConfig:
    """get/set/save/all over a dict; never touches config.json."""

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
    """A realtime bridge or a Game.log service: start() and stop()."""

    def __init__(self, name, bus, config, start_error=None):
        self.name, self.bus, self.config = name, bus, config
        self.start_error = start_error
        self.starts = 0
        self.stops = 0

    def start(self):
        self.starts += 1
        if self.start_error is not None:
            raise self.start_error

    def stop(self, timeout=5.0):
        self.stops += 1


class FakeOverlay:
    """The Overlay's interface: show(), set_participants(), add_event(),
    stop() -- and no start(), like the real one (its factory shows it)."""

    def __init__(self, bus, config):
        self.name, self.bus, self.config = "overlay", bus, config
        self.shows = 0
        self.stops = 0
        self.participants = []
        self.events = []

    def show(self):
        self.shows += 1

    def set_participants(self, participants):
        self.participants.append(participants)

    def add_event(self, kind, text, replay=False):
        self.events.append((kind, text))

    def stop(self):
        self.stops += 1


class Factories:
    """The `factories` mapping, recording every part it makes."""

    def __init__(self):
        self.calls = {name: [] for name in FACTORY_PARTS}
        self.made = {name: [] for name in FACTORY_PARTS}
        self.factory_error = {name: None for name in FACTORY_PARTS}
        self.start_error = {name: None for name in FACTORY_PARTS}

    def mapping(self):
        return {name: self._factory(name) for name in FACTORY_PARTS}

    def _factory(self, name):
        def make(bus, config):
            self.calls[name].append((bus, config))
            if self.factory_error[name] is not None:
                raise self.factory_error[name]
            if name == "overlay":
                part = FakeOverlay(bus, config)
                part.show()  # as the default overlay factory does
            else:
                part = FakePart(name, bus, config, start_error=self.start_error[name])
            self.made[name].append(part)
            return part
        return make

    def last(self, name):
        return self.made[name][-1] if self.made[name] else None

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
    wx.CallAfter its subscribers posted has run."""
    arrived = []
    subscription = bus.subscribe("test.sync", lambda _message: wx.CallAfter(arrived.append, True))
    bus.publish("test.sync", None)
    ok = pump_until(lambda: bool(arrived))
    bus.unsubscribe(subscription)
    return ok


# 1. Unknown part names ------------------------------------------------------------

def unknown_part_checks():
    env = Env()
    s = env.services
    for call in (lambda: s.start("bogus"), lambda: s.stop("bogus"),
                 lambda: s.running("bogus"), lambda: s.last_error("bogus"),
                 lambda: s.set_enabled("bogus", True)):
        _, exc = attempt(call)
        check(f"an unknown part raises ValueError, never touches the config",
              isinstance(exc, ValueError), repr(exc))
    check("set_enabled of an unknown part writes no key", env.config.writes == [], env.config.writes)


section("unknown parts", unknown_part_checks)


# 2. Building with the default factories starts nothing and makes no real part ---------

def default_construction_checks():
    env = Env()
    s = AppServices(env.bus, env.config, env.service, env.captures)
    check("building AppServices with factories=None starts nothing",
          not any(s.running(part) for part in PARTS) and s.overlay is None
          and env.service.starts == 0 and env.config.writes == [],
          ([s.running(p) for p in PARTS], env.service.starts))


section("default construction", default_construction_checks)


# 3. The error message fallback --------------------------------------------------------

def message_fallback_checks():
    env = Env()
    s = env.services
    env.parts.factory_error["realtime"] = RuntimeError()  # no message of its own
    attempt(s.start, "realtime")
    check("an exception with no message falls back to its type name",
          s.last_error("realtime") == "RuntimeError", s.last_error("realtime"))
    env.parts.start_error["gamelog"] = ValueError("")
    attempt(s.start, "gamelog")
    check("a start() with no message falls back to its type name",
          s.last_error("gamelog") == "ValueError", s.last_error("gamelog"))
    attempt(s.close)


section("message fallback", message_fallback_checks)


# 4. A failed start is dropped; a later start makes a fresh part ------------------------

def dropped_part_checks():
    env = Env()
    s = env.services
    env.parts.start_error["gamelog"] = OSError("no install folder")
    attempt(s.start, "gamelog")
    check("a part whose start() raised is not running and says why",
          not s.running("gamelog") and "no install folder" in s.last_error("gamelog"),
          (s.running("gamelog"), s.last_error("gamelog")))
    attempt(s.stop, "gamelog")
    check("stopping a dropped part stops nothing (it never ran)",
          env.parts.stops("gamelog") == 0, env.parts.stops("gamelog"))
    env.parts.start_error["gamelog"] = None
    attempt(s.start, "gamelog")
    check("once the cause is gone a fresh part starts, and the error is cleared",
          s.running("gamelog") and len(env.parts.calls["gamelog"]) == 2
          and env.parts.last("gamelog") is not env.parts.made["gamelog"][0]
          and s.last_error("gamelog") == "",
          (s.running("gamelog"), len(env.parts.calls["gamelog"]), s.last_error("gamelog")))
    attempt(s.close)
    check("close stops the fresh part once and the dropped one never",
          env.parts.stops("gamelog") == 1 and env.parts.made["gamelog"][0].stops == 0,
          (env.parts.stops("gamelog"), env.parts.made["gamelog"][0].stops))


section("dropped part", dropped_part_checks)


# 5. start_configured: twice, and with no switch keys -----------------------------------

def start_configured_more_checks():
    env = Env(ALL_ON)
    s = env.services
    attempt(s.start_configured)
    attempt(s.start_configured)
    check("start_configured run twice starts each part once",
          env.service.starts == 1 and all(len(env.parts.calls[name]) == 1 for name in FACTORY_PARTS),
          (env.service.starts, {name: len(env.parts.calls[name]) for name in FACTORY_PARTS}))
    attempt(s.close)

    env = Env({})  # a config without any switch key
    s = env.services
    _, exc = attempt(s.start_configured)
    check("start_configured with a config without the switch keys starts nothing",
          exc is None and not any(s.running(part) for part in PARTS)
          and env.service.starts == 0 and not any(env.parts.calls[name] for name in FACTORY_PARTS),
          [s.running(p) for p in PARTS])
    attempt(s.close)


section("start_configured (more)", start_configured_more_checks)


# 6. The overlay subscriptions: exactly one per channel, gone with the overlay -----------

def subscription_count_checks():
    errors_before = len(collected.bus_errors())
    env = Env()
    s = env.services
    attempt(s.start, "overlay")
    check("a running overlay is subscribed exactly once per channel",
          env.bus.count(PARTICIPANTS_CHANNEL) == 1 and env.bus.count(GAMELOG_CHANNEL) == 1,
          env.bus.live)
    attempt(s.stop, "overlay")
    check("stopping the overlay leaves no subscription",
          env.bus.count(*OVERLAY_CHANNELS) == 0 and env.bus.count_all() == 0, env.bus.live)
    attempt(s.start, "overlay")
    check("a restarted overlay subscribes exactly once per channel again",
          env.bus.count(PARTICIPANTS_CHANNEL) == 1 and env.bus.count(GAMELOG_CHANNEL) == 1,
          env.bus.live)
    attempt(s.close)
    check("close leaves no subscription behind", env.bus.count_all() == 0 and s.overlay is None,
          (env.bus.live, s.overlay))
    check("no bus subscriber raised during the subscription checks",
          len(collected.bus_errors()) == errors_before,
          [r.getMessage() for r in collected.bus_errors()[errors_before:]])


section("overlay subscriptions (more)", subscription_count_checks)


# 7. A malformed Game.log event: the bus stays quiet -------------------------------------

def malformed_event_checks():
    errors_before = len(collected.bus_errors())
    env = Env()
    s = env.services
    attempt(s.start, "overlay")
    env.bus.publish(GAMELOG_CHANNEL, {})  # no kind, no text
    env.bus.publish(PARTICIPANTS_CHANNEL, [])
    ok = settle(env.bus)
    check("a malformed Game.log event raises nothing and the bus stays quiet",
          ok and len(collected.bus_errors()) == errors_before,
          [r.getMessage() for r in collected.bus_errors()[errors_before:]])
    attempt(s.close)


section("malformed event", malformed_event_checks)


# 8. The telemetry lock is start-only ------------------------------------------------------

def lock_more_checks():
    env = Env()
    s = env.services
    attempt(s.start, "telemetry")
    env.captures.playing = True
    _, exc = attempt(s.stop, "telemetry")
    check("the lock is start-only: stopping telemetry while a capture plays works",
          exc is None and env.service.stops == 1 and not s.running("telemetry"),
          (exc, env.service.stops, s.running("telemetry")))
    _, exc = attempt(s.set_enabled, "telemetry", False)
    check("set_enabled(telemetry, False) while a capture plays saves and stops nothing twice",
          exc is None and env.config.saved.get("telemetry.auto_connect") is False
          and env.service.stops == 1,
          (exc, env.config.saved.get("telemetry.auto_connect"), env.service.stops))
    env.captures.playing = False
    attempt(s.set_enabled, "telemetry", True)
    check("set_enabled(telemetry, True) after the capture stops starts it",
          s.running("telemetry") and env.service.starts == 2, env.service.starts)
    attempt(s.close)

    env = Env(ALL_ON)
    s = env.services
    env.captures.playing = True
    attempt(s.start_configured)
    check("start_configured while a capture plays leaves telemetry stopped and says why",
          env.service.starts == 0 and not s.running("telemetry")
          and "capture" in s.last_error("telemetry").lower()
          and "play" in s.last_error("telemetry").lower(),
          (env.service.starts, s.last_error("telemetry")))
    attempt(s.close)


section("telemetry lock (more)", lock_more_checks)


# 9. Telemetry follows the service through a stop that raises ------------------------------

def telemetry_stop_error_checks():
    env = Env()
    s = env.services
    attempt(s.start, "telemetry")
    env.service.stop_error = RuntimeError("client stuck")
    _, exc = attempt(s.stop, "telemetry")
    check("a telemetry stop that raises raises nothing, keeps the message, and the service still runs",
          exc is None and env.service.stops == 1 and s.running("telemetry")
          and "client stuck" in s.last_error("telemetry"),
          (exc, env.service.stops, s.running("telemetry"), s.last_error("telemetry")))
    env.service.stop_error = None
    _, exc = attempt(s.stop, "telemetry")
    check("once the stop works, telemetry stops and follows the service down",
          exc is None and env.service.stops == 2 and not s.running("telemetry"),
          (exc, env.service.stops, s.running("telemetry")))
    attempt(s.close)


section("telemetry stop error", telemetry_stop_error_checks)


# 10. close after a failed start, and of an externally started service ----------------------

def close_edge_checks():
    env = Env()
    s = env.services
    env.parts.factory_error["realtime"] = RuntimeError("no server")
    attempt(s.start, "realtime")
    _, exc = attempt(s.close)
    check("close after a failed start raises nothing and stops nothing",
          exc is None and env.parts.stops("realtime") == 0 and env.service.stops == 0
          and env.bus.count_all() == 0 and s.overlay is None,
          (exc, env.parts.stops("realtime"), env.service.stops))

    env = Env()
    s = env.services
    env.service.is_running = True  # started by someone else (the capture controller)
    _, exc = attempt(s.close)
    check("close stops a telemetry service someone else started",
          exc is None and env.service.stops == 1 and not s.running("telemetry"),
          (exc, env.service.stops, s.running("telemetry")))


section("close edges", close_edge_checks)


# 11. The switch value is saved as a bool ----------------------------------------------------

def bool_switch_checks():
    env = Env()
    s = env.services
    _, exc = attempt(s.set_enabled, "overlay", 1)  # a truthy non-bool
    check("set_enabled saves the switch as a bool even for a truthy non-bool",
          exc is None and env.config.saved.get("overlay.enabled") is True and s.running("overlay"),
          (exc, env.config.saved.get("overlay.enabled"), s.running("overlay")))
    _, exc = attempt(s.set_enabled, "overlay", 0)
    check("set_enabled saves the switch as a bool even for a falsy non-bool",
          exc is None and env.config.saved.get("overlay.enabled") is False
          and not s.running("overlay"),
          (exc, env.config.saved.get("overlay.enabled"), s.running("overlay")))
    attempt(s.close)


section("bool switch", bool_switch_checks)


for _bus in buses:
    _bus.stop()

finish()
