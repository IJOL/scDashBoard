r"""Tests for GameSetup (helpers.services.game_setup): it learns where the game is and
keeps the lines that switch its telemetry on in its USER.cfg.

Run from the project root:  .venv\Scripts\python.exe tests\test_game_setup.py

Zero setup (2026-12-25). Every install is invented (a temporary folder with an
empty Bin64\StarCitizen.exe), the process list is whatever each check says, and the
bus and the config are fakes: neither the real game's files nor src\config.json are
ever touched. step() is one lookup, so the checks count lookups instead of waiting
for the 5 s between them. The passphrases are invented, and no check prints one.
"""

import logging
import os
import re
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
    from helpers.core.game_cfg import UNWRITABLE, cfg_passphrase, turn_on_telemetry
    from helpers.core.game_env import PROFILE
    from helpers.services import game_setup
    from helpers.services.game_setup import GameSetup
except ImportError as exc:
    check("game_setup imports", False, f"{type(exc).__name__}: {exc}")
    finish()

CHANNELS = ("LIVE", "PTU", "EPTU", "TECH-PREVIEW", "HOTFIX")
PLAYERS = b"g_language = english\r\n"
SWITCHES = (b"server.game.telemetry.enabled = 1\r\n", b"server.game.telemetry.debug.displayinfo = 1\r\n",
            b"server.game.telemetry.trigger.actions.enabled = 1\r\n")
PASSPHRASE_SET = {"kind": "passphrase"}


class Records(logging.Handler):
    """Everything the module logs, tracebacks included, as text."""

    def __init__(self):
        super().__init__()
        self.records, self.texts = [], []

    def emit(self, record):
        self.records.append(record)
        self.texts.append(self.format(record))


LOGGED = Records()
logging.getLogger(game_setup.__name__).addHandler(LOGGED)
logging.getLogger(game_setup.__name__).setLevel(logging.DEBUG)
logging.getLogger(game_setup.__name__).propagate = False
PUBLISHED = []    # every notice of every check, as text
SECRETS = set()   # every passphrase any check had


class FakeConfig:
    """Dotted get and set over a nested dict, with the template's five channels."""

    def __init__(self, installs, auto=True, passphrase=""):
        self.values = {"game": {"installs": {name: str(installs.get(name, "")) for name in CHANNELS},
                                "environment": "auto"},
                       "telemetry": {"auto_enable": auto, "passphrase": passphrase}}
        self.on_set = lambda key: None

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
        self.on_set(key)


class FakeBus:
    def __init__(self):
        self.sent = []

    def publish(self, channel, content, **_metadata):
        self.sent.append((channel, content))
        PUBLISHED.append(repr(content))


class World:
    """Invented installs under one StarCitizen folder, and a GameSetup that sees
    the processes the check says. `known`: the channels already in the config;
    `cfg`: what each USER.cfg holds, None for no file."""

    def __init__(self, *channels, known=None, auto=True, passphrase="", cfg=PLAYERS, exe_dir=None, every=5.0):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name) / "StarCitizen"
        self.base.mkdir()
        for name in channels:
            self.add(name, cfg)
        known = channels if known is None else known
        self.config = FakeConfig({name: self.base / name for name in known}, auto, passphrase)
        self.running = []   # what every lookup sees: paths, or an exception to raise
        self.lookups = 0
        self.restart(exe_dir, every)

    def restart(self, exe_dir=None, every=5.0):
        """A new run of the app, over the same config and the same files."""
        self.bus = FakeBus()
        self.setup = GameSetup(self.bus, self.config, exe_dir=self.base / exe_dir if exe_dir else None,
                               processes=self._processes, every=every)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        SECRETS.add(self.passphrase)
        SECRETS.update(cfg_passphrase(folder) or "" for folder in self.base.iterdir())
        for file in self.base.rglob("*"):
            if file.is_file():
                os.chmod(file, stat.S_IWRITE | stat.S_IREAD)
        self._tmp.cleanup()

    def _processes(self, name):
        assert name == "StarCitizen.exe", name
        self.lookups += 1
        if isinstance(self.running, Exception):
            raise self.running
        return list(self.running)

    def add(self, name, cfg=PLAYERS, passphrase=None):
        """The game in the folder `name`, with its USER.cfg and its profile's passphrase."""
        (self.base / name / "Bin64").mkdir(parents=True, exist_ok=True)
        (self.base / name / "Bin64" / "StarCitizen.exe").write_bytes(b"")
        if cfg is not None:
            self.cfg(name).write_bytes(cfg)
        if passphrase is not None:
            profile = self.base / name / PROFILE
            profile.parent.mkdir(parents=True, exist_ok=True)
            profile.write_text(f'<Attributes><Attr name="GameTelemetryPassphrase" value="{passphrase}"/></Attributes>',
                               encoding="utf-8")

    def exe(self, name):
        return self.base / name / "Bin64" / "StarCitizen.exe"

    def cfg(self, name):
        return self.base / name / "USER.cfg"

    def played(self, name, when):
        """The install's Game.log, written at `when`: the newest one is the game in use."""
        (self.base / name / "Game.log").write_text("log\n", encoding="utf-8")
        os.utime(self.base / name / "Game.log", (when, when))

    def steps(self, count=1):
        for _ in range(count):
            self.setup.step()

    @property
    def passphrase(self):
        return self.config.get("telemetry.passphrase")

    def type_passphrase(self, text):
        SECRETS.add(self.passphrase)
        self.config.set("telemetry.passphrase", text)

    def on(self, name):
        """Whether the install's USER.cfg switches telemetry on with the setting's passphrase."""
        data = self.cfg(name).read_bytes() if self.cfg(name).is_file() else b""
        return all(data.count(line) == 1 for line in SWITCHES) and cfg_passphrase(self.base / name) == self.passphrase

    @property
    def notices(self):
        assert all(channel == GAME_SETUP_CHANNEL for channel, _content in self.bus.sent), self.bus.sent
        return [content for _channel, content in self.bus.sent]

    @property
    def kinds(self):
        return [notice["kind"] for notice in self.notices]

    def files(self):
        return {str(file.relative_to(self.base)): (file.read_bytes(), file.stat().st_mtime_ns)
                for file in self.base.rglob("*") if file.is_file()}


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


# 2. Telemetry is switched on at the first lookup, whatever the game is doing -----------------

def writing_checks():
    for label, running in (("closed", False), ("open", True)):
        with World("LIVE", "PTU") as world:
            world.running = [world.exe("LIVE")] if running else []
            world.steps()
            check(f"the game {label}: the first lookup switches every known install on",
                  world.on("LIVE") and world.on("PTU") and world.cfg("LIVE").read_bytes().startswith(PLAYERS))
            check("... and one notice names them", world.notices == [PASSPHRASE_SET, {"kind": "on", "names": ["LIVE", "PTU"]}],
                  world.notices)
            after = world.files()
            world.steps(10)
            check("ten more lookups write and say nothing", world.files() == after and len(world.notices) == 2,
                  world.notices)
            world.restart()
            world.steps(3)
            check("nor does the next run of the app", world.files() == after and world.notices == [], world.notices)
    with World("LIVE") as world:
        world.steps()
        world.cfg("LIVE").write_bytes(PLAYERS)
        world.steps(5)
        check("a USER.cfg the player edits while the app runs is not fought over", world.cfg("LIVE").read_bytes() == PLAYERS)
        world.restart()
        world.steps()
        check("... the lines are back at the next run", world.on("LIVE") and world.kinds == ["on"], world.notices)
    with World("LIVE", known=()) as world:
        world.steps(3)
        check("a first start knowing nothing says nothing", world.notices == [] and world.passphrase == "", world.notices)
        world.running = [world.exe("LIVE")]
        world.steps()
        check("... the game opens: its folder is learned and its telemetry switched on at once",
              world.on("LIVE") and world.kinds == ["installs", "passphrase", "on"], world.notices)
    with World("LIVE", known=(), cfg=None, exe_dir="LIVE") as world:
        world.setup.find()
        world.steps()
        check("the exe in a LIVE that never ran, without USER.cfg or profile: ready before the first game",
              world.on("LIVE") and world.kinds == ["installs", "passphrase", "on"], world.notices)


section("switching it on", writing_checks)


# 3. Folders without the game, and lookups that fail ------------------------------------------------

def folder_checks():
    with World("PTU", known=("LIVE", "PTU")) as world:
        (world.base / "LIVE").mkdir()
        world.played("LIVE", 2000)  # logs left behind by a game that moved away, or was removed
        world.steps(3)
        check("a folder that holds only logs gets no USER.cfg", not world.cfg("LIVE").exists() and world.on("PTU"),
              world.notices)
        world.add("LIVE", cfg=None)
        world.steps()
        check("... until the game is in it", world.on("LIVE") and world.notices[-1] == {"kind": "on", "names": ["LIVE"]},
              world.notices)
    with World("LIVE", "PTU", known=("LIVE",)) as world:
        world.steps()
        world.config.set("game.installs.PTU", str(world.base / "PTU"))
        world.steps()
        check("a folder set by hand in SETTINGS is seen at the next lookup, with the same passphrase",
              world.on("PTU") and world.on("LIVE") and world.notices[-1] == {"kind": "on", "names": ["PTU"]}, world.notices)
    with World("LIVE", "PTU", known=("LIVE",)) as world:
        world.running = OSError("no process list")
        world.steps(3)
        check("without a process list the known installs are seen to all the same, and nothing is learned",
              world.on("LIVE") and not world.config.get("game.installs.PTU") and world.kinds == ["passphrase", "on"],
              world.notices)
        world.running = [None]
        world.steps(3)
        check("a running game whose path is not known teaches nothing", len(world.notices) == 2, world.notices)


section("folders", folder_checks)


# 4. Which passphrase ---------------------------------------------------------------------------------

def passphrase_checks():
    # At the first lookup of a run, best first: the file of the game in use, SETTINGS, that game's
    # profile, the other installs', a new one.
    for label, setting, live, live_profile, ptu, ptu_profile, expected in (
        ("the one in USER.cfg wins over SETTINGS and the profile", "from-settings", "from-live", "from-profile", None, None,
         "from-live"),
        ("... also one SETTINGS would refuse", "from-settings", "My secret_1!", None, None, None, "My secret_1!"),
        ("without one there, SETTINGS'", "from-settings", None, "from-profile", "from-ptu", None, "from-settings"),
        ("then the one in the game's profile", "", None, "from-profile", "from-ptu", None, "from-profile"),
        ("then another channel's", "", None, None, "from-ptu", None, "from-ptu"),
        ("... or its profile's", "", None, None, None, "from-ptu-profile", "from-ptu-profile"),
        ("a profile's that could not be written as a line does not count", "", None, "two words", None, "from-ptu-profile",
         "from-ptu-profile"),
    ):
        with World("LIVE", "PTU", passphrase=setting) as world:
            world.played("LIVE", 2000)
            world.played("PTU", 1000)
            for name, in_file, in_profile in (("LIVE", live, live_profile), ("PTU", ptu, ptu_profile)):
                world.add(name, passphrase=in_profile)
                if in_file:
                    turn_on_telemetry(world.base / name, in_file)
            world.steps()
            check(f"{label}, and both installs get it",
                  world.passphrase == expected and world.on("LIVE") and world.on("PTU"))
    with World("LIVE", "PTU") as world:
        world.played("LIVE", 1000)
        world.played("PTU", 2000)
        turn_on_telemetry(world.base / "LIVE", "from-live")
        turn_on_telemetry(world.base / "PTU", "from-ptu")
        world.steps()
        check("the game in use is the one played last", world.passphrase == "from-ptu" and world.on("LIVE"))
    with World("LIVE", "PTU") as world:
        order = []
        world.config.on_set = lambda key: order.append((key, cfg_passphrase(world.base / "LIVE")))
        world.steps()
        check("no passphrase anywhere: a new random one, the same for both",
              re.fullmatch("scdash-[0-9a-f]{32}", world.passphrase) and world.on("LIVE") and world.on("PTU"))
        check("... saved in SETTINGS before the file is written", order == [("telemetry.passphrase", None)], len(order))


section("which passphrase", passphrase_checks)


def learned_later_checks():
    # PTU is found while its game runs: that game has read the passphrase its file already had.
    for label, prepare in (
        ("another copy of the app", lambda folder: turn_on_telemetry(folder, "from-the-other-copy")),
        ("the player, for another program",
         lambda folder: (folder / "USER.cfg").write_bytes(b"server.game.telemetry.passphrase = from-the-other-copy\r\n")),
    ):
        with World("LIVE", "PTU", known=("LIVE",)) as world:
            world.steps()
            first = world.passphrase
            prepare(world.base / "PTU")
            world.running = [world.exe("PTU")]
            world.steps()
            check(f"a channel found later keeps the passphrase {label} gave it",
                  cfg_passphrase(world.base / "PTU") == "from-the-other-copy" == world.passphrase != first and world.on("PTU"),
                  world.kinds)
            world.steps()
            check("... and the others follow: there is one for all", world.on("LIVE") and world.on("PTU"), world.kinds)
    with World("LIVE", "PTU", known=("LIVE",)) as world:
        world.steps()
        first = world.passphrase
        world.running = [world.exe("PTU")]
        world.steps()
        check("a channel found later without one gets the one in use", world.on("PTU") and world.passphrase == first)


section("a channel found later", learned_later_checks)


def changed_checks():
    with World("LIVE", "PTU") as world:
        world.steps()
        world.type_passphrase("typed-by-hand")
        world.steps()
        check("one typed in SETTINGS is in every USER.cfg at the next lookup",
              world.on("LIVE") and world.on("PTU") and world.passphrase == "typed-by-hand")
        check("... without a balloon: telemetry was on already", world.kinds == ["passphrase", "on", "passphrase"], world.notices)
        after = world.files()
        world.steps(5)
        check("... and it is written once", world.files() == after and len(world.notices) == 3, world.notices)
        world.type_passphrase("")
        world.steps()
        check("emptied in SETTINGS, the one of USER.cfg comes back",
              world.passphrase == "typed-by-hand" and world.on("LIVE") and world.files() == after)
    with World("LIVE") as world:
        world.steps()
        turn_on_telemetry(world.base / "LIVE", "from-the-other-copy")
        after = world.files()
        world.restart()
        world.steps()
        check("another copy of the app wrote another one: this one takes it and leaves the file alone",
              world.passphrase == "from-the-other-copy" and world.files() == after and world.notices == [PASSPHRASE_SET],
              world.notices)


section("changing it", changed_checks)


# 5. The switch in SETTINGS -------------------------------------------------------------------------------

def switch_checks():
    with World("LIVE", "PTU") as world:
        world.steps()
        told, passphrase = len(world.notices), world.passphrase
        world.config.set("telemetry.auto_enable", False)
        world.steps()
        check("switched off in SETTINGS: the app's lines are taken out, and nothing is said",
              world.cfg("LIVE").read_bytes() == PLAYERS and world.cfg("PTU").read_bytes() == PLAYERS
              and len(world.notices) == told, world.notices[told:])
        after = world.files()
        world.steps(5)
        check("... once", world.files() == after)
        world.config.set("telemetry.auto_enable", True)
        world.steps()
        check("switched on again: written at the next lookup, with the same passphrase",
              world.on("LIVE") and world.on("PTU") and world.passphrase == passphrase)
    with World("LIVE", known=(), auto=False) as world:
        before = world.files()
        world.running = [world.exe("LIVE")]
        world.steps(5)
        check("off from the start: the install is learned, and its files are not touched",
              world.files() == before and world.notices == [{"kind": "installs", "names": ["LIVE"]}]
              and world.passphrase == "", world.notices)


section("the switch", switch_checks)


# 6. A USER.cfg that cannot be written ------------------------------------------------------------------------

def warnings_since(count):
    return [record for record in LOGGED.records[count:] if record.levelno == logging.WARNING]


def refused_checks():
    logged = len(LOGGED.records)
    with World("LIVE", "PTU") as world:
        os.chmod(world.cfg("LIVE"), stat.S_IREAD)
        world.steps()
        check("a USER.cfg that cannot be written may only be in use: nothing is said yet, and the other install is done",
              world.on("PTU") and world.notices == [PASSPHRASE_SET, {"kind": "on", "names": ["PTU"]}], world.notices)
        world.steps()
        check("still so at the next lookup: it is said, with its install and the reason",
              world.notices[2:] == [{"kind": "failed", "name": "LIVE", "reason": UNWRITABLE}], world.notices)
        after = world.files()
        world.steps(20)
        check("twenty more lookups leave it alone, say nothing and fill no log",
              world.files() == after and len(world.notices) == 3 and len(warnings_since(logged)) == 1,
              (world.notices, len(warnings_since(logged))))
        os.chmod(world.cfg("LIVE"), stat.S_IWRITE | stat.S_IREAD)
        world.steps()
        check("... and once it can be written, it is, in the same run", world.on("LIVE")
              and world.notices[-1] == {"kind": "on", "names": ["LIVE"]}, world.notices)
    with World("LIVE") as world:
        with open(world.cfg("LIVE"), "rb"):  # an antivirus, a backup: Windows does not let it be replaced
            world.steps()
        world.steps()
        check("a file in use for a moment is written at the next lookup, without a false alarm",
              world.on("LIVE") and world.kinds == ["passphrase", "on"], world.notices)
        os.chmod(world.cfg("LIVE"), stat.S_IREAD)
        world.type_passphrase("typed-by-hand")
        world.steps(5)
        check("when only the passphrase could not be written, nobody is told that telemetry is off: it is on",
              "failed" not in world.kinds and not world.on("LIVE"), world.notices)
        os.chmod(world.cfg("LIVE"), stat.S_IWRITE | stat.S_IREAD)
        world.steps()
        check("... and it gets there later", world.on("LIVE") and world.passphrase == "typed-by-hand")
        os.chmod(world.cfg("LIVE"), stat.S_IREAD)
        world.config.set("telemetry.auto_enable", False)
        world.steps(3)
        os.chmod(world.cfg("LIVE"), stat.S_IWRITE | stat.S_IREAD)
        world.steps()
        check("lines that could not be taken out are taken out later",
              world.cfg("LIVE").read_bytes() == PLAYERS and "failed" not in world.kinds, world.notices)
        world.config.set("telemetry.auto_enable", True)
        with open(world.cfg("LIVE"), "rb"):
            world.steps()
        world.steps()
        check("in use for a moment again, much later: no false alarm either", world.on("LIVE") and "failed" not in world.kinds,
              world.notices)
    with World("LIVE", cfg=PLAYERS + SWITCHES[0]) as world:
        os.chmod(world.cfg("LIVE"), stat.S_IREAD)
        world.steps(3)
        check("a read-only file of the player's that already gives the data: nobody is told that telemetry is off",
              world.kinds == ["passphrase"], world.notices)
    with World("LIVE", cfg="g_language = english\r\n".encode("utf-16")) as world:
        world.steps(3)
        check("a file that is not plain text is said too", world.kinds == ["passphrase", "failed"], world.notices)


section("a USER.cfg that cannot be written", refused_checks)


# 7. The thread ----------------------------------------------------------------------------------------------------

def wait_until(predicate, timeout=5.0):
    end = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > end:
            return False
        time.sleep(0.005)
    return True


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

    with World("LIVE", every=60) as world:
        world.setup.start()
        wait_until(lambda: "on" in world.kinds)
        world.type_passphrase("typed-just-before-quitting")
        world.setup.stop()
        check("a change made since the last lookup is written when the app quits",
              world.on("LIVE") and world.passphrase == "typed-just-before-quitting" and world.lookups == 1, world.lookups)

    logged = len(LOGGED.records)
    with World("LIVE", every=0.01) as world:
        world.running = RuntimeError("a bug")
        world.setup.start()
        check("an unexpected error does not end the thread", wait_until(lambda: world.lookups >= 5), world.lookups)
        world.running = []
        check("... which goes on as usual when it is over", wait_until(lambda: world.on("LIVE")))
        world.setup.stop()
        errors = [r for r in LOGGED.records[logged:] if r.levelno >= logging.ERROR]
        check("the same error is logged once, not every 5 s", len(errors) == 1, len(errors))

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


# 8. The secret -----------------------------------------------------------------------------------------------------------

def secret_checks():
    known = {secret for secret in SECRETS if secret}
    check("the checks above had passphrases to give away, notices and log lines",
          len(known) > 10 and len(PUBLISHED) > 20 and len(LOGGED.texts) > 20, (len(known), len(PUBLISHED), len(LOGGED.texts)))
    said = PUBLISHED + LOGGED.texts
    check("no notice and no log line carries a passphrase", not [1 for text in said for secret in known if secret in text])


section("the secret", secret_checks)
finish()
