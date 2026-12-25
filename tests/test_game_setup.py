r"""Tests for GameSetup (helpers.services.game_setup): it learns where the game is
and switches the game's telemetry on while the game is closed.

Run from the project root:  .venv\Scripts\python.exe tests\test_game_setup.py

Zero setup (2026-12-25). Every install is invented (a temporary folder with an
empty Bin64\StarCitizen.exe and a made-up profile), the process list is whatever
each check says, and the bus and the config are fakes: neither the real game's
files nor src\config.json are ever touched. step() is one lookup, so the checks
count lookups instead of waiting for the 5 s between them.
"""

import logging
import os
import stat
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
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
    from helpers.core.channels import GAME_SETUP_CHANNEL
    from helpers.core.game_env import PROFILE
    from helpers.core.game_profile import UNWRITABLE, switches_off
    from helpers.services import game_setup
    from helpers.services.game_setup import GameSetup
except ImportError as exc:
    check("game_setup imports", False, f"{type(exc).__name__}: {exc}")
    finish()

CHANNELS = ("LIVE", "PTU", "EPTU", "TECH-PREVIEW", "HOTFIX")
FRESH = b'<Attributes Version="38">\r\n <Attr name="AudioMaster" value="1"/>\r\n</Attributes>\r\n'


def profile_with(**values):
    lines = "".join(f' <Attr name="GameTelemetry{name}" value="{value}"/>\r\n' for name, value in values.items())
    return FRESH.replace(b"</Attributes>", lines.encode() + b"</Attributes>")


class FakeConfig:
    """Dotted get and set over a nested dict, with the template's five channels."""

    def __init__(self, installs, auto=True):
        self.values = {"game": {"installs": {name: str(installs.get(name, "")) for name in CHANNELS},
                                "environment": "auto"},
                       "telemetry": {"auto_enable": auto}}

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
        node[last] = value


class FakeBus:
    def __init__(self):
        self.sent = []

    def publish(self, channel, content, **_metadata):
        self.sent.append((channel, content))


class World:
    """Invented installs under one StarCitizen folder, and a GameSetup that sees
    the processes the check says. `known`: the channels already in the config."""

    def __init__(self, *channels, known=None, auto=True, profile=FRESH, exe_dir=None, every=5.0):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name) / "StarCitizen"
        for name in channels:
            self.add(name, profile)
        known = channels if known is None else known
        self.config = FakeConfig({name: self.base / name for name in known}, auto)
        self.bus = FakeBus()
        self.running = []   # what every lookup sees: paths, or an exception to raise
        self.script = []    # what the next lookups see, one each, before `running`
        self.lookups = 0
        self.setup = GameSetup(self.bus, self.config, exe_dir=self.base / exe_dir if exe_dir else None,
                               processes=self._processes, every=every)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        for file in self.base.rglob("*"):
            if file.is_file():
                os.chmod(file, stat.S_IWRITE | stat.S_IREAD)
        self._tmp.cleanup()

    def _processes(self, name):
        assert name == "StarCitizen.exe", name
        self.lookups += 1
        seen = self.script.pop(0) if self.script else self.running
        if isinstance(seen, Exception):
            raise seen
        return list(seen)

    def add(self, name, profile):
        (self.base / name / "Bin64").mkdir(parents=True, exist_ok=True)
        (self.base / name / "Bin64" / "StarCitizen.exe").write_bytes(b"")
        if profile is not None:
            self.profile(name).parent.mkdir(parents=True, exist_ok=True)
            self.profile(name).write_bytes(profile)

    def exe(self, name):
        return self.base / name / "Bin64" / "StarCitizen.exe"

    def profile(self, name):
        return self.base / name / PROFILE

    def play(self, name="LIVE", lookups=1):
        """The game is opened, seen `lookups` times, and closed again."""
        self.running = [self.exe(name)]
        self.steps(lookups)
        self.running = []

    def steps(self, count):
        for _ in range(count):
            self.setup.step()

    def on(self, name):
        return switches_off(self.profile(name)) == ()

    @property
    def notices(self):
        assert all(channel == GAME_SETUP_CHANNEL for channel, _content in self.bus.sent), self.bus.sent
        return [content for _channel, content in self.bus.sent]

    def files(self):
        return {str(file.relative_to(self.base)): file.read_bytes() for file in self.base.rglob("*") if file.is_file()}


# 1. The exe's own folder -------------------------------------------------------------------

def find_checks():
    with World("LIVE", "PTU", known=(), exe_dir="LIVE") as world:
        world.setup.find()
        check("the exe in LIVE: LIVE and its sibling PTU are saved",
              world.config.get("game.installs.LIVE") == str(world.base / "LIVE")
              and world.config.get("game.installs.PTU") == str(world.base / "PTU"), world.config.get("game.installs"))
        check("... and one notice names them", world.notices == [{"kind": "installs", "names": ["LIVE", "PTU"]}],
              world.notices)
        world.setup.find()
        check("the next start says nothing new", len(world.notices) == 1, world.notices)
    with World("LIVE", known=()) as world:
        world.setup.find()
        check("from source (no exe folder) nothing is found or said",
              world.notices == [] and not any(world.config.get("game.installs").values()), world.notices)


section("the exe's folder", find_checks)


# 2. The game closed: switched on at the second lookup ---------------------------------------

def closed_checks():
    with World("LIVE", "PTU") as world:
        before = world.files()
        world.steps(1)
        check("the first lookup without the game writes nothing", world.files() == before and world.notices == [],
              world.notices)
        world.steps(1)
        check("the second one switches every known install on", world.on("LIVE") and world.on("PTU"))
        check("... and says it in one notice", world.notices == [{"kind": "on", "names": ["LIVE", "PTU"]}], world.notices)
        after = world.files()
        world.steps(10)
        check("ten more lookups write and say nothing", world.files() == after and len(world.notices) == 1, world.notices)
    everything = profile_with(Enabled=1, DebugInfo=1, TriggerActions=1)
    with World("LIVE", profile=everything) as world:
        world.steps(5)
        check("an install with telemetry on is left alone, without a word",
              world.notices == [] and world.profile("LIVE").read_bytes() == everything
              and [file.name for file in world.profile("LIVE").parent.iterdir()] == ["attributes.xml"], world.notices)


section("the game closed", closed_checks)


# 3. The game open: nothing is written until it closes ---------------------------------------

def open_checks():
    with World("LIVE", "PTU") as world:
        before = world.files()
        world.steps(1)
        world.running = [world.exe("PTU")]
        world.steps(20)
        check("with one channel running nothing is written in any install", world.files() == before)
        check("telemetry off with the game open is said once", world.notices == [{"kind": "open"}], world.notices)
        world.running = []
        world.steps(1)
        check("just closed: not yet, the game may still be saving its profile", world.files() == before)
        world.steps(1)
        check("the second lookup after it closes switches telemetry on", world.on("LIVE") and world.on("PTU"))
        for name in ("LIVE", "PTU"):
            world.profile(name).write_bytes(FRESH)  # switched off again in the game's Options
        world.play("LIVE")
        check("a second game with it off says nothing new", [n["kind"] for n in world.notices] == ["open", "on"],
              world.notices)
        world.steps(2)
        check("... and it is switched on again when that one closes",
              world.on("LIVE") and [n["kind"] for n in world.notices] == ["open", "on", "on"], world.notices)
    with World("LIVE", profile=profile_with(Enabled=1, DebugInfo=0)) as world:
        world.play("LIVE", lookups=3)
        check("the data on and only another switch off: the game being open is not worth a balloon", world.notices == [],
              world.notices)
        world.steps(2)
        check("... and the others are switched on after it closes", world.on("LIVE"), world.notices)
        world.profile("LIVE").write_bytes(FRESH)  # the player switches it all off
        world.play("LIVE")
        check("a later game with the data off is said", [n["kind"] for n in world.notices] == ["on", "open"],
              world.notices)


section("the game open", open_checks)


# 4. Any doubt about the game counts as open -------------------------------------------------

def doubt_checks():
    with World("LIVE") as world:
        before = world.files()
        world.script = [[], [], [world.exe("LIVE")]]  # it starts right before the write
        world.steps(2)
        check("the game starts between the last lookup and the write: nothing is written",
              world.files() == before and world.notices == [] and world.script == [], world.notices)
        world.steps(1)
        check("... nor at the first lookup after that game", world.files() == before and world.notices == [],
              world.notices)
        world.steps(1)
        check("... but at the second", world.on("LIVE"))
    with World("LIVE") as world:
        before = world.files()
        world.script = [[], [], OSError("no process list")]
        world.steps(2)
        check("the last look fails: nothing is written", world.files() == before and world.notices == [], world.notices)
        world.running = OSError("no process list")
        world.steps(20)
        check("without a process list nothing is ever written or said", world.files() == before and world.notices == [],
              world.notices)
        world.script = [[], OSError("no process list"), []]
        world.running = []
        world.steps(3)
        check("a failed lookup between two good ones starts the count again", world.files() == before)
        world.steps(1)
        check("... and it is written at the second in a row", world.on("LIVE"))
    with World("LIVE", known=()) as world:
        before = world.files()
        world.running = [None]
        world.steps(20)
        check("a running game whose path is not known: nothing written, learned or said",
              world.files() == before and world.notices == [] and not any(world.config.get("game.installs").values()),
              world.notices)
        world.running = [world.exe("LIVE")]
        world.steps(1)
        check("... and all of it as soon as the path is known", [n["kind"] for n in world.notices] == ["installs", "open"],
              world.notices)


section("doubts", doubt_checks)


# 5. A profile that cannot be written ----------------------------------------------------------

def refused_checks():
    with World("LIVE", "PTU") as world:
        os.chmod(world.profile("LIVE"), stat.S_IREAD)
        world.steps(2)
        check("a read-only profile is said, with its install and the reason; the other install is done",
              world.notices == [{"kind": "on", "names": ["PTU"]},
                                {"kind": "failed", "name": "LIVE", "reason": UNWRITABLE}], world.notices)
        after, lookups = world.files(), world.lookups
        world.steps(20)
        check("twenty more lookups say nothing, leave nothing and look at the process list once each",
              world.files() == after and len(world.notices) == 2 and world.lookups == lookups + 20,
              (world.notices, world.lookups - lookups))
        world.play("PTU")
        world.steps(2)
        check("refused again after another game it is not said twice", len(world.notices) == 2, world.notices)
        os.chmod(world.profile("LIVE"), stat.S_IWRITE | stat.S_IREAD)
        world.steps(5)
        check("writable again it waits for another game", not world.on("LIVE") and len(world.notices) == 2, world.notices)
        world.play("LIVE")
        world.steps(2)
        check("... and is switched on after it", world.on("LIVE") and world.notices[-1] == {"kind": "on", "names": ["LIVE"]},
              world.notices)
    with World("LIVE", profile=None) as world:
        world.steps(5)
        check("the game never ran (no profile): nothing to write, nothing said", world.notices == [], world.notices)
        world.add("LIVE", FRESH)
        world.play("LIVE")
        world.steps(2)
        check("... and it is switched on after its first game", world.on("LIVE"), world.notices)


section("profiles that cannot be written", refused_checks)


# 6. The switch in SETTINGS, and folders set by hand ---------------------------------------------

def settings_checks():
    with World("LIVE", known=(), auto=False) as world:
        before = world.files()
        world.play("LIVE")
        world.steps(5)
        check("switched off in SETTINGS: the install is learned, nothing is written or said",
              world.files() == before and world.notices == [{"kind": "installs", "names": ["LIVE"]}], world.notices)
        world.config.set("telemetry.auto_enable", True)
        world.steps(1)
        check("switched on again with the game closed: written at the next lookup", world.on("LIVE"), world.notices)
    with World("LIVE", "PTU", known=("LIVE",)) as world:
        world.steps(5)
        world.config.set("game.installs.PTU", str(world.base / "PTU"))
        world.steps(1)
        check("a folder set by hand with the game closed: written at the next lookup",
              world.on("PTU") and world.notices[-1] == {"kind": "on", "names": ["PTU"]}, world.notices)


section("SETTINGS", settings_checks)


# 7. The whole first session: nothing is known, the exe is on the Desktop -------------------------

def first_session_checks():
    with World("LIVE", known=()) as world:
        world.setup.find()
        world.steps(3)
        check("the first start: nothing known, nothing said", world.notices == [], world.notices)
        world.play("LIVE", lookups=3)
        check("the first game: the install is learned, and telemetry is off",
              world.notices == [{"kind": "installs", "names": ["LIVE"]}, {"kind": "open"}], world.notices)
        world.steps(2)
        check("it closes: telemetry is on", world.notices[2:] == [{"kind": "on", "names": ["LIVE"]}] and world.on("LIVE"),
              world.notices)


section("the whole first session", first_session_checks)


# 8. The thread ----------------------------------------------------------------------------------

def wait_until(predicate, timeout=5.0):
    end = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > end:
            return False
        time.sleep(0.005)
    return True


class Records(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


def thread_checks():
    with World("LIVE", known=(), exe_dir="LIVE", every=0.01) as world:
        world.setup.start()
        check("start() looks at the exe's folder before it returns", world.config.get("game.installs.LIVE") != "")
        check("... and then switches telemetry on from its own thread", wait_until(lambda: world.on("LIVE")))
        world.setup.stop()
        lookups = world.lookups
        time.sleep(0.05)
        check("no lookup runs after stop()", world.lookups == lookups, world.lookups - lookups)
        world.setup.stop()
        check("a second stop() does nothing", world.lookups == lookups)

    records = Records()
    logger = logging.getLogger(game_setup.__name__)
    logger.addHandler(records)
    logger.propagate = False
    try:
        with World("LIVE", every=0.01) as world:
            world.running = RuntimeError("a bug")
            world.setup.start()
            check("an unexpected error does not end the thread", wait_until(lambda: world.lookups >= 5), world.lookups)
            world.running = []
            check("... which goes on as usual when it is over", wait_until(lambda: world.on("LIVE")))
            world.setup.stop()
            errors = [r for r in records.records if r.levelno >= logging.ERROR]
            check("the same error is logged once, not every 5 s", len(errors) == 1, len(errors))
    finally:
        logger.removeHandler(records)
        logger.propagate = True

    with World("LIVE", every=0.01) as world:
        entered, finished = threading.Event(), []

        def slow(_name):
            entered.set()
            time.sleep(0.2)
            finished.append(True)
            return []

        world.setup = GameSetup(world.bus, world.config, processes=slow, every=0.01)
        world.setup.start()
        entered.wait(5)
        world.setup.stop()
        check("stop() waits for the lookup under way (a write is never cut)", bool(finished), finished)


section("the thread", thread_checks)
finish()
