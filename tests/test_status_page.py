r"""Tests for the STATUS page (helpers.ui.status_page): POWER, MISSION + EVENTS
and GROUP drawn with wxhud and fed by the message bus. ME is gone (2026-12-21,
user: "que repita el estado del overlay en ME es un desperdicio de espacio").

Run from the project root:  .venv\Scripts\python.exe tests\test_status_page.py

Plan 4, Task 4. The page is built on a headless wxhud Surface and never
shown; the bus is a real MessageBus, the services, the captures and the
config are fakes, and the clock is a fake the test moves. Frames are built
in the MessageToDict shape the game sends, as tests/test_overlay.py builds
them (no capture file is checked in: captures\ is git-ignored).
"""

import re
import sys
import tempfile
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


import wx  # noqa: E402

app = wx.App(False)
wx.Log.SetActiveTarget(wx.LogStderr())  # a wx log error never becomes a message box

from wxhud import Bar, Section, StatusDot, Table, Toggle  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click  # noqa: E402

from helpers.core.app_services import PARTS, SWITCH_KEYS  # noqa: E402
from helpers.core.channels import (  # noqa: E402
    FRAME_CHANNEL, GAMELOG_CHANNEL, GAMELOG_MISSION_CHANNEL, PARTICIPANTS_CHANNEL,
    PLAYBACK_CHANNEL, REALTIME_STATUS_CHANNEL, STATUS_CHANNEL,
)
from helpers.core.message_bus import MessageBus  # noqa: E402

try:
    from helpers.ui import status_page  # noqa: E402
    from helpers.ui.status_page import StatusPage  # noqa: E402
except ImportError as exc:
    check("helpers.ui.status_page imports", False, f"{type(exc).__name__}: {exc}")
    finish()

AMBER = (255, 176, 0)
SYNC = "test.sync"
HINT = "The game is not reachable with telemetry on"


# -- fakes --------------------------------------------------------------------------

class RecordingBus(MessageBus):
    """A real MessageBus that remembers which subscriptions are still live."""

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
    """get() over a flat dict of dotted keys; never touches config.json."""

    def __init__(self, values):
        self.values = dict(values)

    def get(self, key, default=None):
        return self.values.get(key, default)


class FakeServices:
    """AppServices' reading side plus set_enabled, which records the call,
    saves the switch and starts or stops the part, as AppServices does."""

    def __init__(self, config, running=None, errors=None):
        self.config = config
        self.on = dict(running or {})
        self.errors = dict(errors or {})
        self.calls = []

    def running(self, part):
        return bool(self.on.get(part, False))

    def last_error(self, part):
        return self.errors.get(part, "")

    def set_enabled(self, part, on):
        self.calls.append((part, bool(on)))
        self.config.values[SWITCH_KEYS[part]] = bool(on)
        self.on[part] = bool(on)


class FakeCaptures:
    def __init__(self, playing=False):
        self.playing = playing


BASE = {
    "telemetry.auto_connect": True, "realtime.enabled": False, "gamelog.enabled": False,
    "overlay.enabled": True, "telemetry.target": "127.0.0.1:2942",
    "realtime.channel": "scdashboard", "game.installs": {}, "game.environment": "auto",
}
BUSES = []


class Env:
    def __init__(self, values=None, running=None, errors=None, playing=False):
        self.bus = RecordingBus()
        self.bus.start()
        BUSES.append(self.bus)
        self.config = FakeConfig(dict(BASE, **(values or {})))
        self.services = FakeServices(self.config, {"telemetry": True, "overlay": True}
                                     if running is None else running, errors)
        self.captures = FakeCaptures(playing)
        self.now = [1000.0]
        self.page = StatusPage(self.bus, self.config, self.services, self.captures,
                               clock=lambda: self.now[0])
        self.invalidations = 0
        self.surface = Surface(self.page.widget, on_invalidate=self._invalidated)
        self.surface.resize(820, 2400)

    def _invalidated(self, _rect):
        self.invalidations += 1

    def send(self, channel, content):
        self.bus.publish(channel, content)
        check_settled = settle(self.bus)
        if not check_settled:
            check(f"the bus delivered {channel}", False)

    def line(self, part):
        return self.page.power[part].line.text

    def dot(self, part):
        return self.page.power[part].dot.state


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


def walk(widget):
    """Every widget of the tree, in tree order."""
    out, stack = [], [widget]
    while stack:
        node = stack.pop()
        out.append(node)
        stack.extend(reversed(node.children))
    return out


def texts(widget):
    """The non-empty texts of the tree's widgets, in tree order."""
    return [node.text for node in walk(widget)
            if isinstance(getattr(node, "text", None), str) and node.text]


def centre(widget):
    x, y, w, h = widget.rect
    return x + w / 2, y + h / 2


_SEQUENCE = [0]


def frame(ship=True, location=None, shard=None, crime_stat=0, armistice=False, missile=False,
          contract=None, replay=False, events=None, speed=120.0, hull=0.9, on_foot=False, details=True):
    """A frame in MessageToDict shape (test_overlay.frame's calm SCM Taurus),
    each with its own header.sequence."""
    _SEQUENCE[0] += 1
    actor_state = {"locomotion": "ACTOR_LOCOMOTION_STATE_ON_FOOT" if on_foot
                   else "ACTOR_LOCOMOTION_STATE_SEATED", "player_name": "Nachito"}
    if location or armistice:
        actor_state["location"] = {"hierarchy": [{"display_name": name} for name in (location or [])]}
        if armistice:
            actor_state["location"]["armistice_zone"] = True
    if crime_stat:
        actor_state["crime_stat"] = crime_stat
    if contract:
        actor_state["tracked_contract"] = {"revision": "1"}
        if details:  # the game sends them only when the revision changes
            actor_state["tracked_contract"]["details"] = {
                "title": contract[0], "objectives_total": 2, "objectives_completed": 0,
                "current_objective": {"text": contract[1]}}
    built = {
        "header": {"sequence": str(_SEQUENCE[0])},
        "game": {"state": "GAME_STATE_IN_GAME", "game_mode": "SC_Default"},
        "actor": {"vitals": {"health": {"current": 100.0, "max": 100.0}}, "state": actor_state},
    }
    if shard:
        built["game"]["debug"] = {"shard_id": shard}
    if ship:
        built["vehicle"] = {"state": {
            "name": "RSI Constellation Taurus GS", "class_name": "RSI_Constellation_Taurus_GS",
            "health": hull, "shields": {"level": 0.9, "faces": [0.95, 0.9, 1.0, 0.85]},
            "power": {"powerplants": True, "engines": True, "weapons": True, "coolers": True,
                      "life_support": True, "sensors": True, "shield_generators": True},
            "annunciators": ({"misl": "ANNUNCIATOR_STATE_MAJOR_FLASHING"} if missile
                             else {"pwr": "ANNUNCIATOR_STATE_NOMINAL"}),
            "master_mode": {"mode": "VEHICLE_MASTER_MODE_SCM", "spooled": True},
            "flight": {"state": {"is_landed": False}, "instruments": {
                "speed": speed, "hydrogen_fuel": 0.8, "boost": {"engaged": False, "reserves": 0.7},
                "g_meter": {"current": 1.1}}},
        }}
    if events:
        built["events"] = {"events": [{"type": kind} for kind in events]}
    if replay:
        built["_replay"] = True
    return built


def participant(handle, shard, ship="TAURUS", status="FLYING", mission=None, location="Nyx \u203a Levski",
                crime_stat=0, armistice=False, hull=0.85):
    return {"handle": handle, "ship": ship, "faces": [0.9, 0.8, 1.0, 0.7], "hull": hull,
            "health": 100.0, "status": status, "mission": mission, "location": location,
            "shard": shard, "crime_stat": crime_stat, "armistice": armistice}


# 1. What the page is made of ----------------------------------------------------------

def build_checks():
    env = Env()
    page = env.page
    check("widget is a wxhud ScrollView", isinstance(page.widget, ScrollView), type(page.widget).__name__)
    titles = [node.title.upper() for node in walk(page.widget) if isinstance(node, Section)]
    check("sections POWER, MISSION + EVENTS, GROUP in that order (no ME: the overlay shows it)",
          titles == ["POWER", "MISSION + EVENTS", "GROUP"], titles)
    check("one POWER row per part", tuple(page.power) == tuple(PARTS), tuple(page.power))
    check("every POWER row has a dot, a line and a switch",
          all(isinstance(row.dot, StatusDot) and isinstance(row.switch, Toggle) and hasattr(row.line, "text")
              for row in page.power.values()))
    group = page.group
    check("GROUP is a wxhud Table", isinstance(group, Table), type(group).__name__)
    check("GROUP has 8 columns", len(group.columns) == 8, len(group.columns))
    kinds = [column.kind for column in group.columns]
    check("GROUP's fourth column is the hull bar", kinds[3:4] == ["bar"], kinds)
    check("GROUP shows at most 8 rows", group.max_rows == 8, group.max_rows)
    check("GROUP's empty text", group.empty == "Nobody else in the group right now", group.empty)
    left = [name for name in ("ship", "motion", "hull", "hull_text", "location", "shard", "game_mode_label")
            if hasattr(page, name)]
    check("no ME widget is left on the page", left == [], left)
    check("no Bar is left on the page (ME's hull was the only one)",
          not any(isinstance(node, Bar) for node in walk(page.widget)))
    check("constants: 6 events, 6 objectives",
          (status_page.MAX_EVENTS, status_page.MAX_OBJECTIVES) == (6, 6),
          (getattr(status_page, "MAX_EVENTS", None), getattr(status_page, "MAX_OBJECTIVES", None)))


# 2. POWER before any message ------------------------------------------------------------

def power_initial_checks():
    env = Env(values={"realtime.enabled": False, "gamelog.enabled": False})
    env.page.refresh()
    switches = {part: env.page.power[part].switch.value for part in PARTS}
    check("the switches show the saved settings",
          switches == {"telemetry": True, "realtime": False, "gamelog": False, "overlay": True, "web": False}, switches)
    check("telemetry running with no status yet: connecting to the configured target",
          env.line("telemetry") == "Connecting to 127.0.0.1:2942\u2026", env.line("telemetry"))
    check("telemetry dot busy while connecting", env.dot("telemetry") == "busy", env.dot("telemetry"))
    check("group off: 'Off'", env.line("realtime") == "Off" and env.dot("realtime") == "off",
          (env.line("realtime"), env.dot("realtime")))
    check("Game.log off: 'Off'", env.line("gamelog") == "Off" and env.dot("gamelog") == "off",
          (env.line("gamelog"), env.dot("gamelog")))
    check("overlay running: 'On screen'", env.line("overlay") == "On screen" and env.dot("overlay") == "ok",
          (env.line("overlay"), env.dot("overlay")))
    check("title dot busy while telemetry connects", env.page.chrome_state() == "busy", env.page.chrome_state())


# 3. The telemetry line, the fps and the title dot --------------------------------------

def telemetry_checks():
    env = Env()
    env.send(STATUS_CHANNEL, {"state": "connecting", "target": "127.0.0.1:2942"})
    env.page.refresh()
    check("connecting: 'Connecting to 127.0.0.1:2942\u2026'",
          env.line("telemetry") == "Connecting to 127.0.0.1:2942\u2026", env.line("telemetry"))
    env.send(STATUS_CHANNEL, {"state": "connected", "target": "127.0.0.1:2942"})
    base = env.now[0]
    for i in range(20):
        env.now[0] = base + i * 0.05
        env.send(FRAME_CHANNEL, frame())
    env.now[0] = base + 0.96
    env.page.refresh()
    check("20 frames in one second: '\u00b7 20 fps'",
          env.line("telemetry") == "Connected to 127.0.0.1:2942 \u00b7 20 fps", env.line("telemetry"))
    check("connected: dot ok, title dot ok", (env.dot("telemetry"), env.page.chrome_state()) == ("ok", "ok"),
          (env.dot("telemetry"), env.page.chrome_state()))
    duplicate = frame()
    env.send(FRAME_CHANNEL, duplicate)
    env.send(FRAME_CHANNEL, duplicate)
    env.page.refresh()
    check("a frame delivered twice counts once", env.line("telemetry").endswith("\u00b7 21 fps"),
          env.line("telemetry"))
    env.now[0] = base + 3.0
    env.page.refresh()
    check("no frame for a second: '\u00b7 0 fps'", env.line("telemetry").endswith("\u00b7 0 fps"),
          env.line("telemetry"))
    env.send(STATUS_CHANNEL, {"state": "error", "code": "UNAVAILABLE", "details": "Connection refused",
                              "hint": HINT})
    env.page.refresh()
    line = env.line("telemetry")
    check("error: the code first, then the hint", line.startswith("UNAVAILABLE") and HINT in line, line)
    check("error: dot error, title dot error", (env.dot("telemetry"), env.page.chrome_state()) == ("error", "error"),
          (env.dot("telemetry"), env.page.chrome_state()))
    env.send(STATUS_CHANNEL, {"state": "connecting", "target": "127.0.0.1:2942"})
    env.page.refresh()
    check("a retry right after an error keeps the error on screen",
          env.line("telemetry").startswith("UNAVAILABLE") and env.dot("telemetry") == "error",
          (env.line("telemetry"), env.dot("telemetry")))
    no_hint = Env()
    no_hint.send(STATUS_CHANNEL, {"state": "error", "code": "LOCAL", "details": "boom"})
    no_hint.page.refresh()
    check("an error without a hint shows its details",
          no_hint.line("telemetry").startswith("LOCAL") and "boom" in no_hint.line("telemetry"),
          no_hint.line("telemetry"))


def telemetry_stopped_checks():
    env = Env(running={"telemetry": False, "overlay": True})
    env.send(STATUS_CHANNEL, {"state": "connected", "target": "127.0.0.1:2942"})
    env.page.refresh()
    check("not running: 'Stopped' (a stale status does not count)",
          env.line("telemetry") == "Stopped" and env.dot("telemetry") == "off",
          (env.line("telemetry"), env.dot("telemetry")))
    check("not running: title dot off", env.page.chrome_state() == "off", env.page.chrome_state())
    failed = Env(running={"telemetry": False}, errors={"telemetry": "could not start: boom"})
    failed.page.refresh()
    check("a start that failed shows last_error",
          failed.line("telemetry") == "could not start: boom" and failed.dot("telemetry") == "error",
          (failed.line("telemetry"), failed.dot("telemetry")))
    playing = Env(running={"telemetry": False, "overlay": True}, playing=True)
    playing.page.refresh()
    check("while a capture plays: 'Off while a capture plays'",
          playing.line("telemetry") == "Off while a capture plays", playing.line("telemetry"))
    check("while a capture plays the telemetry switch is disabled",
          playing.page.power["telemetry"].switch.enabled is False)
    click(playing.surface, *centre(playing.page.power["telemetry"].switch))
    check("a click on the disabled switch calls nothing", playing.services.calls == [], playing.services.calls)
    playing.captures.playing = False
    playing.page.refresh()
    check("the switch comes back when the capture stops", playing.page.power["telemetry"].switch.enabled is True)


# 4. The group, Game.log and overlay lines ---------------------------------------------

def group_checks():
    env = Env(values={"realtime.enabled": True}, running={"telemetry": True, "realtime": True})
    env.page.refresh()
    check("group running, no status yet: connecting", env.dot("realtime") == "busy", env.dot("realtime"))
    env.send(REALTIME_STATUS_CHANNEL, {"state": "connected", "channel": "scdashboard", "handle": "Nachito"})
    env.send(PARTICIPANTS_CHANNEL, [participant("Pepe", "s1"), participant("Ana", "s1"),
                                    participant("Luis", "s2")])
    env.page.refresh()
    check("connected: channel and participant count", env.line("realtime") == "scdashboard \u00b7 3 online",
          env.line("realtime"))
    check("connected: dot ok", env.dot("realtime") == "ok", env.dot("realtime"))
    env.send(REALTIME_STATUS_CHANNEL, {"state": "shared_config", "result": "fetched"})
    env.page.refresh()
    check("the shared-config result does not replace the connection line",
          env.line("realtime") == "scdashboard \u00b7 3 online", env.line("realtime"))
    env.send(REALTIME_STATUS_CHANNEL, {"state": "error", "code": "SUBSCRIBE_TIMEOUT"})
    env.page.refresh()
    check("error: its code, dot error", "SUBSCRIBE_TIMEOUT" in env.line("realtime") and env.dot("realtime") == "error",
          (env.line("realtime"), env.dot("realtime")))
    env.send(REALTIME_STATUS_CHANNEL, {"state": "disabled", "detail": "no connection yet: use PASTE CONNECTION in SETTINGS"})
    env.page.refresh()
    check("disabled: its detail, dot warn",
          (env.line("realtime"), env.dot("realtime")) == ("no connection yet: use PASTE CONNECTION in SETTINGS", "warn"),
          (env.line("realtime"), env.dot("realtime")))
    env.send(REALTIME_STATUS_CHANNEL, {"state": "connecting"})
    env.page.refresh()
    check("a connection just pasted: what was said without one goes at once",
          (env.line("realtime"), env.dot("realtime")) == ("Connecting\u2026", "busy"), (env.line("realtime"), env.dot("realtime")))
    env.send(REALTIME_STATUS_CHANNEL, {"state": "error", "code": "network", "details": "the server cannot be reached"})
    env.page.refresh()
    check("a failure that has its words: they, and not its code", env.line("realtime") == "the server cannot be reached", env.line("realtime"))
    failed = Env(values={"realtime.enabled": True}, running={"telemetry": True},
                 errors={"realtime": "no server"})
    failed.page.refresh()
    check("switched on but could not start: the switch on, last_error on the line",
          failed.page.power["realtime"].switch.value is True and failed.line("realtime") == "no server"
          and failed.dot("realtime") == "error",
          (failed.page.power["realtime"].switch.value, failed.line("realtime"), failed.dot("realtime")))


def group_name_checks():
    """Groups (2026-12-22): STATUS names the group you are in."""
    env = Env(values={"realtime.enabled": True}, running={"telemetry": True, "realtime": True})
    env.page.refresh()
    check("connecting: in no group yet", env.page.group_label.text == "In no group yet", env.page.group_label.text)
    env.send(REALTIME_STATUS_CHANNEL, {"state": "connected", "channel": "grp-x", "handle": "Vexa", "group": "Bounty"})
    env.send(PARTICIPANTS_CHANNEL, [participant("Pepe", "s1"), participant("Ana", "s1")])
    env.page.refresh()
    check("connected to a group: its name and the pilots online",
          env.line("realtime") == "Bounty \u00b7 2 online" and env.dot("realtime") == "ok",
          (env.line("realtime"), env.dot("realtime")))
    check("the GROUP section says which group", env.page.group_label.text == "In Bounty", env.page.group_label.text)
    check("the label sits first in the GROUP section",
          env.page.group_section.children[0] is env.page.group_label,
          type(env.page.group_section.children[0]).__name__)
    env.send(REALTIME_STATUS_CHANNEL, {"state": "group_gone", "group": "Bounty"})
    env.page.refresh()
    check("a group that is gone: warn, and back in Everyone",
          (env.line("realtime"), env.dot("realtime")) == ("Bounty is gone: back in Everyone", "warn")
          and env.page.group_label.text == "In Everyone",
          (env.line("realtime"), env.dot("realtime"), env.page.group_label.text))
    old = Env(values={"realtime.enabled": True}, running={"telemetry": True, "realtime": True})
    old.send(REALTIME_STATUS_CHANNEL, {"state": "connected", "channel": "scdashboard", "handle": "Vexa"})
    old.page.refresh()
    check("a status without a group: the channel, as before",
          old.line("realtime").startswith("scdashboard \u00b7") and old.page.group_label.text == "In scdashboard",
          (old.line("realtime"), old.page.group_label.text))
    off = Env(values={"realtime.enabled": False}, running={"telemetry": True})
    off.page.refresh()
    check("the group switched off: in no group", off.page.group_label.text == "In no group (the group is off)",
          off.page.group_label.text)


def gamelog_overlay_checks():
    folder = tempfile.mkdtemp(prefix="scdash-status-")
    (Path(folder) / "Game.log").write_text("x", encoding="utf-8")
    env = Env(values={"gamelog.enabled": True, "game.installs": {"LIVE": folder, "PTU": ""}},
              running={"telemetry": True, "gamelog": True, "overlay": False})
    env.page.refresh()
    check("Game.log running: 'Reading LIVE'", env.line("gamelog") == "Reading LIVE", env.line("gamelog"))
    check("Game.log running: dot ok", env.dot("gamelog") == "ok", env.dot("gamelog"))
    check("overlay not running: 'Off'", env.line("overlay") == "Off" and env.dot("overlay") == "off",
          (env.line("overlay"), env.dot("overlay")))


def switch_checks():
    env = Env(values={"realtime.enabled": False})
    click(env.surface, *centre(env.page.power["realtime"].switch))
    check("a click on the group switch calls set_enabled('realtime', True) once",
          env.services.calls == [("realtime", True)], env.services.calls)
    click(env.surface, *centre(env.page.power["overlay"].switch))
    check("a click on the overlay switch calls set_enabled('overlay', False)",
          env.services.calls[-1:] == [("overlay", False)], env.services.calls)
    env.page.refresh()
    check("after the flip the switch shows the saved setting",
          env.page.power["overlay"].switch.value is False)


# 5. MISSION + EVENTS ----------------------------------------------------------------------

def mission_checks():
    env = Env()
    env.send(GAMELOG_MISSION_CHANNEL, {"title": "Stop the attack",
                                       "objectives": [["Go to Kee", False], ["Destroy the ships", False]]})
    env.page.refresh()
    shown = texts(env.page.widget)
    check("the Game.log mission's title", any(t.startswith("Stop the attack") for t in shown),
          [t for t in shown if "attack" in t])
    check("its objectives as mission_lines", {"[ ] Go to Kee", "[ ] Destroy the ships"} <= set(shown))
    env.send(FRAME_CHANNEL, frame(contract=("Stop the attack", "Go to Kee")))
    env.page.refresh()
    shown = texts(env.page.widget)
    check("same title in telemetry: the detailed Game.log list stays",
          "[ ] Destroy the ships" in shown)
    env.send(FRAME_CHANNEL, frame(contract=("Patrol Levski", "Go to Levski")))
    env.page.refresh()
    shown = texts(env.page.widget)
    check("another title in telemetry: the tracked contract wins",
          any(t.startswith("Patrol Levski") for t in shown) and "[ ] Destroy the ships" not in shown,
          [t for t in shown if "Patrol" in t or "attack" in t])
    empty = Env()
    empty.page.refresh()
    check("no mission: 'No mission tracked'", "No mission tracked" in texts(empty.page.widget))


def events_checks():
    env = Env()
    for i in range(1, 9):
        env.send(GAMELOG_CHANNEL, {"kind": "kill", "text": f"event {i}"})
    env.page.refresh()
    lines = [t for t in texts(env.page.widget) if re.match(r"^\d\d:\d\d:\d\d  event \d$", t)]
    order = [line.rsplit(" ", 1)[1] for line in lines]
    check("the last 6 events, newest first, each with its time",
          order == ["8", "7", "6", "5", "4", "3"], lines)
    env.send(FRAME_CHANNEL, frame(events=["GAME_EVENT_TYPE_ACTOR_DOWNED"]))
    env.page.refresh()
    newest = [t for t in texts(env.page.widget) if re.match(r"^\d\d:\d\d:\d\d  ", t)]
    check("a telemetry event joins the list on top", bool(newest) and newest[0].endswith("PILOT DOWN"), newest[:2])


# 7. GROUP ---------------------------------------------------------------------------------

def group_table_checks():
    env = Env(values={"realtime.enabled": True}, running={"telemetry": True, "realtime": True})
    env.send(FRAME_CHANNEL, frame(shard="pub_euw1b_13459838_230"))
    env.send(PARTICIPANTS_CHANNEL, [
        participant("Pepe", "pub_euw1b_13459838_230", mission=("Patrol", "Go to Levski")),
        participant("Ana", "pub_euw1b_13459838_117", status="LANDED", crime_stat=3, armistice=True, hull=0.5),
    ])
    rows_before = list(env.page.group._rows)
    check("participants change the table only in refresh()", rows_before == [], rows_before)
    env.page.refresh()
    rows = dict(env.page.group._rows)
    check("one row per participant, keyed by handle", list(rows) == ["Pepe", "Ana"], list(rows))

    def value(cell):
        return cell[0] if isinstance(cell, tuple) else cell

    pepe, ana = rows.get("Pepe", []), rows.get("Ana", [])
    check("cells: handle, ship, status", [value(c) for c in pepe[:3]] == ["Pepe", "TAURUS", "FLYING"],
          [value(c) for c in pepe[:3]])
    check("the hull cell is the hull fraction", abs(float(value(ana[3])) - 0.5) < 1e-9 if len(ana) > 3 else False,
          ana[3:4])
    check("mission cell 'Patrol \u203a Go to Levski'", value(pepe[4]) == "Patrol \u203a Go to Levski",
          pepe[4:5])
    check("location cell", value(pepe[5]) == "Nyx \u203a Levski", pepe[5:6])
    check("shard cells short", (value(pepe[6]), value(ana[6])) == ("euw1b-230", "euw1b-117"),
          (pepe[6:7], ana[6:7]))
    check("the shard cell is AMBER when it differs from mine",
          isinstance(ana[6], tuple) and tuple(ana[6][1]) == AMBER, ana[6:7])
    check("the shard cell is not AMBER on my shard",
          not (isinstance(pepe[6], tuple) and tuple(pepe[6][1]) == AMBER), pepe[6:7])
    check("tags cell 'ARM  CS 3'", value(ana[7]) == "ARM  CS 3", ana[7:8])
    env.send(PARTICIPANTS_CHANNEL, [])
    env.page.refresh()
    check("nobody else: the table is empty", list(env.page.group._rows) == [], env.page.group._rows)


# 8. refresh() is the only writer, and does nothing when nothing changed ----------------------

def group_columns_checks():
    """The words the group table lives on are read whole in the window the app opens, and in its smallest."""
    from wxhud import Tabs
    from wxhud.chrome import Chrome
    from wxhud.painter import Painter
    from wxhud.testing import paint
    from helpers.overlay.panel import STATUS_COLORS
    from helpers.ui.main_window import MIN_SIZE, SIZE

    def drawn(size, peers):
        """Every text the window paints at that width."""
        env = Env(values={"realtime.enabled": True}, running={"telemetry": True, "realtime": True})
        env.send(PARTICIPANTS_CHANNEL, peers)
        env.page.refresh()
        surface = Surface(Chrome("SCDASHBOARD", Tabs([("Status", env.page.widget)])))
        surface.resize(size[0], 2400)  # as wide as the window, tall enough to see every row
        out, real = [], Painter.text

        def recording(self, x, y, text, *args, **kwargs):
            out.append(text)
            return real(self, x, y, text, *args, **kwargs)

        Painter.text = recording
        try:
            paint(surface)
        finally:
            Painter.text = real
        check(f"(precondition) the table and its {len(peers)} pilots are drawn at {size[0]} px",
              "PILOT" in out and len(env.page.group._rows) == len(peers), out[-12:])
        return out

    statuses = list(STATUS_COLORS)
    for size in (SIZE, MIN_SIZE):
        for part in (statuses[:8], statuses[8:]):
            out = drawn(size, [participant(f"P{i}", "pub_apse2b_13459838_120", status=status) for i, status in enumerate(part)])
            cut = [status for status in part if status not in out]
            check(f"at {size[0]} px every status is read whole: {', '.join(part)}", cut == [], (cut, out[-16:]))
        check(f"at {size[0]} px the shard is read whole", "apse2b-120" in out, out[-16:])
        out = drawn(size, [dict(participant("Vexa_Nova", "s"), armistice=True, crime_stat=5)])
        check(f"at {size[0]} px the tags are read whole", "ARM  CS 5" in out, out[-10:])
        check(f"at {size[0]} px a pilot's name of nine letters is read whole", "Vexa_Nova" in out, out[-10:])
    out = drawn(SIZE, [participant("A_twenty_char_handle", "s", ship="STARLANCER MAX")])
    check("in the window the app opens, a name of twenty letters is read whole", "A_twenty_char_handle" in out, out[-10:])
    check("... and so is a long ship name", "STARLANCER MAX" in out, out[-10:])


def refresh_checks():
    env = Env()
    env.send(STATUS_CHANNEL, {"state": "connected", "target": "127.0.0.1:2942"})
    env.page.refresh()
    env.send(FRAME_CHANNEL, frame(contract=("Patrol Levski", "Go to Levski")))
    check("a frame alone changes no widget", "No mission tracked" in texts(env.page.widget))
    env.page.refresh()
    check("refresh() shows it", any(t.startswith("Patrol Levski") for t in texts(env.page.widget)),
          [t for t in texts(env.page.widget) if "ission" in t or "Patrol" in t])
    env.invalidations = 0
    env.page.refresh()
    check("a second refresh() with nothing new changes nothing", env.invalidations == 0, env.invalidations)


def playback_checks():
    env = Env()
    env.send(FRAME_CHANNEL, frame())
    env.page.refresh()
    check("a live frame: the page knows where I am", env.page.game_mode == "SC_Default", env.page.game_mode)
    env.send(PLAYBACK_CHANNEL, {"state": "playing", "file": "x.jsonl", "position_s": 0.0,
                                "duration_s": 10.0, "speed": 1.0, "ended": False})
    env.page.refresh()
    check("a playback start drops the live state", env.page.game_mode == "", env.page.game_mode)
    env.send(FRAME_CHANNEL, frame(replay=True, contract=("Replayed patrol", "Go")))
    env.page.refresh()
    check("replayed frames show: their state and their mission",
          env.page.game_mode == "SC_Default"
          and any(t.startswith("Replayed patrol") for t in texts(env.page.widget)),
          (env.page.game_mode, [t for t in texts(env.page.widget) if "atrol" in t]))
    env.send(PLAYBACK_CHANNEL, {"state": "paused", "file": "x.jsonl", "position_s": 1.0,
                                "duration_s": 10.0, "speed": 1.0, "ended": False})
    env.page.refresh()
    check("a pause is not a new start", env.page.game_mode == "SC_Default", env.page.game_mode)
    env.send(PLAYBACK_CHANNEL, {"state": "stopped", "file": "x.jsonl", "position_s": 1.0,
                                "duration_s": 10.0, "speed": 1.0, "ended": False})
    env.page.refresh()
    check("a playback stop drops the replayed state", env.page.game_mode == "", env.page.game_mode)


def close_checks():
    env = Env()
    check("the page subscribes to the seven channels",
          sorted(set(env.bus.live.values())) == sorted({FRAME_CHANNEL, STATUS_CHANNEL, PARTICIPANTS_CHANNEL,
                                                         REALTIME_STATUS_CHANNEL, GAMELOG_CHANNEL,
                                                         GAMELOG_MISSION_CHANNEL, PLAYBACK_CHANNEL}),
          sorted(set(env.bus.live.values())))
    env.page.close()
    check("close() leaves no subscription", env.bus.live == {}, env.bus.live)
    env.page.close()
    check("a second close() does nothing", env.bus.live == {})
    env.send(FRAME_CHANNEL, frame())
    env.page.refresh()
    check("after close() a frame changes nothing", env.page.game_mode == "", env.page.game_mode)


PLAYING = {"state": "playing", "file": "x.jsonl", "position_s": 0.0, "duration_s": 10.0, "speed": 1.0,
           "ended": False}


def review_checks():
    env = Env(values={"realtime.enabled": True}, running={"telemetry": True})
    env.page.refresh()
    env.services.on["realtime"] = True
    env.send(REALTIME_STATUS_CHANNEL, {"state": "disabled", "detail": "no connection yet: use PASTE CONNECTION in SETTINGS"})
    env.page.refresh()
    check("a group status that lands before the tick that sees the group start is kept",
          (env.line("realtime"), env.dot("realtime")) == ("no connection yet: use PASTE CONNECTION in SETTINGS", "warn"),
          (env.line("realtime"), env.dot("realtime")))
    off = Env(values={"realtime.enabled": False}, running={"telemetry": True},
              errors={"realtime": "could not reach the group"})
    off.page.refresh()
    check("a part switched off shows Off, not its last start error",
          (off.line("realtime"), off.dot("realtime")) == ("Off", "off"), (off.line("realtime"), off.dot("realtime")))
    none = Env(values={"gamelog.enabled": True, "game.installs": {"LIVE": "", "PTU": ""}},
               running={"telemetry": True, "gamelog": True})
    none.page.refresh()
    check("Game.log on with no install known says how it is found, and where to set it by hand",
          (none.dot("gamelog"), none.line("gamelog")) == (
              "warn", "Game not found yet: open it once, or set its folder (SETTINGS > GAME)"),
          (none.line("gamelog"), none.dot("gamelog")))
    from helpers.core.telemetry_client import STATUS_HINTS
    from wxhud.painter import measuring_painter
    from wxhud.theme import DEFAULT_THEME
    for code in ("UNAVAILABLE", "UNAUTHENTICATED"):
        env = Env(running={"telemetry": True})
        env.page._on_status({"state": "error", "code": code, "hint": STATUS_HINTS[code]})
        env.page.refresh()
        label = env.page.power["telemetry"].line
        room = measuring_painter().text_width(label.text, label.size or DEFAULT_THEME.size_body, label.weight)
        check(f"what to do about {code} is read whole at the window's own size", label.text.endswith("restart the game.")
              and room <= label.rect[2], (round(room), label.rect[2]))
    from helpers.realtime.connection import NOT_YET, WRONG_KEY
    from helpers.realtime.groups import ERROR_TEXT, GroupsError
    said = [{"state": "disabled", "detail": NOT_YET}, {"state": "error", "detail": WRONG_KEY},
            *({"state": "error", "code": code, "details": str(GroupsError(code))} for code in ERROR_TEXT)]
    short = []
    for status in said:
        env = Env(values={"realtime.enabled": True}, running={"telemetry": True, "realtime": True})
        env.send(REALTIME_STATUS_CHANNEL, status)
        env.page.refresh()
        label = env.page.power["realtime"].line
        room = measuring_painter().text_width(label.text, label.size or DEFAULT_THEME.size_body, label.weight)
        if room > label.rect[2] or label.text != (status.get("details") or status["detail"]):
            short.append((label.text, round(room), label.rect[2]))
    check("whatever the app says of the group's server is read whole at the window's own size", short == [], short)
    folder = Path(tempfile.mkdtemp(prefix="scdash-nolog-"))
    empty = Env(values={"gamelog.enabled": True, "game.installs": {"LIVE": str(folder)}},
                running={"telemetry": True, "gamelog": True})
    empty.page.refresh()
    check("a game folder without its Game.log warns", empty.dot("gamelog") == "warn"
          and "Game.log" in empty.line("gamelog"), (empty.line("gamelog"), empty.dot("gamelog")))
    (folder / "Game.log").write_text("x", encoding="utf-8")
    empty.page.refresh()
    check("once the Game.log is there it reads it", (empty.line("gamelog"), empty.dot("gamelog")) == ("Reading LIVE", "ok"),
          (empty.line("gamelog"), empty.dot("gamelog")))

    mission = Env()
    mission.send(GAMELOG_MISSION_CHANNEL, {"title": "Stop the attack",
                                           "objectives": [["Go to Kee", True], ["Destroy the ships", False]]})
    mission.send(FRAME_CHANNEL, frame(contract=("Stop the attack", "Destroy the ships")))
    mission.page.refresh()
    before = any(t.startswith("Stop the attack") for t in texts(mission.page.widget))
    mission.send(FRAME_CHANNEL, frame())  # in game, no tracked contract: it ended
    mission.page.refresh()
    check("in game, telemetry without the contract clears the Game.log mission",
          before and "No mission tracked" in texts(mission.page.widget), [t for t in texts(mission.page.widget) if "ission" in t or "attack" in t])

    replay = Env()
    replay.send(FRAME_CHANNEL, frame(contract=("Seeded mission", "Go"), replay=True))
    replay.send(PLAYBACK_CHANNEL, PLAYING)
    replay.send(FRAME_CHANNEL, frame(contract=("Seeded mission", "Go"), details=False, replay=True))
    replay.page.refresh()
    check("a replay keeps the mission seeded into its first frame, sent before the playing state",
          any(t.startswith("Seeded mission") for t in texts(replay.page.widget)),
          [t for t in texts(replay.page.widget) if "ission" in t])

    mixed = Env()
    mixed.send(GAMELOG_MISSION_CHANNEL, {"title": "Live mission", "objectives": [["Go", False]]})
    mixed.send(PLAYBACK_CHANNEL, PLAYING)
    mixed.send(FRAME_CHANNEL, frame(replay=True))
    mixed.page.refresh()
    check("during a replay the live Game.log mission is not shown",
          "No mission tracked" in texts(mixed.page.widget)
          and not any(t.startswith("Live mission") for t in texts(mixed.page.widget)),
          [t for t in texts(mixed.page.widget) if "ission" in t])
    mixed.send(PLAYBACK_CHANNEL, dict(PLAYING, state="stopped"))
    mixed.page.refresh()
    check("after the replay the live Game.log mission is back",
          any(t.startswith("Live mission") for t in texts(mixed.page.widget)),
          [t for t in texts(mixed.page.widget) if "ission" in t])


section("build", build_checks)
section("power before any message", power_initial_checks)
section("telemetry", telemetry_checks)
section("telemetry stopped", telemetry_stopped_checks)
section("group", group_checks)
section("group names", group_name_checks)
section("Game.log and overlay", gamelog_overlay_checks)
section("switches", switch_checks)
section("mission", mission_checks)
section("events", events_checks)
section("group table", group_table_checks)
section("group columns", group_columns_checks)
section("refresh", refresh_checks)
section("playback", playback_checks)
section("close", close_checks)
section("final review fixes", review_checks)


def game_mode_checks():
    env = Env(values={"realtime.enabled": True}, running={"telemetry": True, "realtime": True})
    env.send(FRAME_CHANNEL, frame())
    env.send(PARTICIPANTS_CHANNEL, [dict(participant("Ana", "s1"), game_mode="EA_SquadronBattle"),
                                    dict(participant("Pepe", "s1"), game_mode="SC_Default")])
    env.page.refresh()
    check("the page tells the window the game mode", getattr(env.page, "game_mode", None) == "SC_Default",
          getattr(env.page, "game_mode", None))
    rows = dict(env.page.group._rows)

    def value(cell):
        return cell[0] if isinstance(cell, tuple) else cell

    check("a participant in Arena Commander has the AC tag", value(rows["Ana"][7]) == "AC", rows.get("Ana"))
    check("one in the PU has none", value(rows["Pepe"][7]) == "", rows.get("Pepe"))
    menu = frame()
    menu["game"] = {"state": "GAME_STATE_FRONT_END", "game_mode": "SC_Frontend"}
    env.send(FRAME_CHANNEL, menu)
    env.page.refresh()
    check("at the main menu the page tells the window so", env.page.game_mode == "SC_Frontend", env.page.game_mode)


section("game mode", game_mode_checks)


def menu_group_checks():
    # 2026-12-21: a peer at the main menu sends MENU (not DOWN); at the menu my own
    # shard is only local_shard, which must not paint every peer's shard amber.
    dim = (126, 152, 166)
    env = Env(values={"realtime.enabled": True}, running={"telemetry": True, "realtime": True})
    menu = {"header": {"sequence": "menu-1"},
            "game": {"state": "GAME_STATE_FRONT_END", "game_mode": "SC_Frontend", "debug": {"shard_id": "local_shard"}}}
    env.send(FRAME_CHANNEL, menu)
    env.send(PARTICIPANTS_CHANNEL, [dict(participant("Ana", "pub_euw1b_13459838_230", ship="", status="MENU",
                                                     location="", hull=0.0), game_mode="SC_Frontend")])
    env.page.refresh()
    ana = dict(env.page.group._rows).get("Ana", [])
    status_cell = ana[2] if len(ana) > 2 else None
    check("a MENU peer's status cell is MENU in grey",
          isinstance(status_cell, tuple) and status_cell[0] == "MENU" and tuple(status_cell[1]) == dim, status_cell)
    check("... its hull cell is an empty track", ana[3:4] == [0.0], ana[3:4])
    check("... and no MENU tag next to it", ana[7:8] == [""], ana[7:8])
    shard_cell = ana[6] if len(ana) > 6 else None
    check("at the menu my local_shard does not paint the peer's shard amber",
          not (isinstance(shard_cell, tuple) and tuple(shard_cell[1]) == AMBER), shard_cell)

    # Final review: a v0.1.2 peer at the menu sends DOWN and local_shard; the rows
    # come from the realtime bridge (participant_from_envelope), which drops it.
    from helpers.realtime.payload import participant_from_envelope

    playing = Env(values={"realtime.enabled": True}, running={"telemetry": True, "realtime": True})
    playing.send(FRAME_CHANNEL, frame(shard="pub_euw1b_13459838_230"))
    old = participant_from_envelope("Old", {"type": "player_state", "status": "DOWN", "shard": "local_shard",
                                            "game_mode": "SC_Frontend", "health": 0.0})
    playing.send(PARTICIPANTS_CHANNEL, [old])
    playing.page.refresh()
    old_row = dict(playing.page.group._rows).get("Old", [])
    check("a v0.1.2 friend at the menu has no local_shard in the GROUP table", old_row[6:7] == [""], old_row[6:7])


section("group at the menu", menu_group_checks)

for bus in BUSES:
    bus.stop()
finish()
