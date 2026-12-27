r"""Tests for finding the game: the exe's own folder and the running game.

Run from the project root:  .venv\Scripts\python.exe tests\test_game_finder.py

Zero setup (2026-12-25): the template names no folder any more, so the app
finds the installs itself. Every install here is invented: a temporary folder
named after its channel with an empty Bin64\StarCitizen.exe. The process list
is read for real, but only this test's own process is looked at.
"""

import os
import sys
import tempfile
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
    from helpers.core.game_finder import (
        GAME_EXE, holds_game, installs_beside, installs_running, remember_installs,
    )
    from helpers.core import game_process
    from helpers.core.game_process import in_front, process_paths
except ImportError as exc:
    check("game_finder and game_process import", False, f"{type(exc).__name__}: {exc}")
    finish()

CHANNELS = ("LIVE", "PTU", "EPTU", "TECH-PREVIEW", "HOTFIX")


class FakeConfig:
    """get and set over a nested dict with dotted keys; every set is kept in `saved`."""

    def __init__(self, installs=None):
        self.values = {"game": {"installs": dict(installs or {})}}
        self.saved = []

    def get(self, key, default=None):
        node = self.values
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, key, value, save=True):
        self.saved.append((key, value))
        node = self.values
        *parents, last = key.split(".")
        for part in parents:
            node = node.setdefault(part, {})
        node[last] = value


def make_game(folder):
    """An invented install: the folder with an empty Bin64\\StarCitizen.exe."""
    (folder / "Bin64").mkdir(parents=True)
    (folder / "Bin64" / "StarCitizen.exe").write_bytes(b"")
    return folder


def holds_checks():
    with tempfile.TemporaryDirectory() as tmp:
        game = make_game(Path(tmp) / "LIVE")
        logs = Path(tmp) / "PTU"
        logs.mkdir()
        (logs / "Game.log").write_text("x", encoding="utf-8")
        check("the exe is StarCitizen.exe", GAME_EXE == "StarCitizen.exe", GAME_EXE)
        check("a folder holds the game when its Bin64 has the exe",
              (holds_game(game), holds_game(logs), holds_game(Path(tmp) / "none")) == (True, False, False))


section("holds_game", holds_checks)


# 1. The exe's own folder ----------------------------------------------------------------

def beside_checks():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "StarCitizen"
        live, ptu = make_game(base / "LIVE"), make_game(base / "PTU")
        (base / "EPTU").mkdir()
        (base / "Tools").mkdir()
        found = installs_beside(live, CHANNELS)
        check("an exe in LIVE gives LIVE and the siblings that hold the game, not an empty one",
              found == {"LIVE": live, "PTU": ptu}, found)
        check("an exe in a folder that is no channel gives nothing", installs_beside(base / "Tools", CHANNELS) == {})
        check("without an exe folder (from source) nothing", installs_beside(None, CHANNELS) == {})
        check("only the channels asked for count", installs_beside(live, ("LIVE",)) == {"LIVE": live},
              installs_beside(live, ("LIVE",)))

        other = Path(tmp) / "Logs"
        bare = other / "LIVE"
        bare.mkdir(parents=True)
        check("a LIVE folder with neither the game nor a Game.log gives nothing",
              installs_beside(bare, CHANNELS) == {}, installs_beside(bare, CHANNELS))
        (bare / "Game.log").write_text("x", encoding="utf-8")
        check("a LIVE folder with only a Game.log counts for itself (SCLogAnalyzer's rule)",
              installs_beside(bare, CHANNELS) == {"LIVE": bare}, installs_beside(bare, CHANNELS))

        lower = make_game(Path(tmp) / "Lower" / "live")
        check("the channel is the folder's name in any letter case",
              installs_beside(lower, CHANNELS) == {"LIVE": lower}, installs_beside(lower, CHANNELS))


section("the exe's folder", beside_checks)


# 2. The running game --------------------------------------------------------------------

def running_checks():
    with tempfile.TemporaryDirectory() as tmp:
        live = make_game(Path(tmp) / "LIVE")
        exe = live / "Bin64" / "StarCitizen.exe"
        check("the running game's install is the folder above its Bin64",
              installs_running([exe, None], CHANNELS) == {"LIVE": live}, installs_running([exe, None], CHANNELS))
        check("no running game, no install", installs_running([], CHANNELS) == {})
        check("a game whose path Windows does not give teaches nothing", installs_running([None], CHANNELS) == {})
        loose = Path(tmp) / "LIVE" / "StarCitizen.exe"
        check("an exe outside a Bin64 folder teaches nothing", installs_running([loose], CHANNELS) == {},
              installs_running([loose], CHANNELS))
        unknown = Path(tmp) / "Backup" / "Bin64" / "StarCitizen.exe"
        check("a folder that is no known channel teaches nothing", installs_running([unknown], CHANNELS) == {},
              installs_running([unknown], CHANNELS))
        odd = Path(tmp) / "tech-preview" / "bin64" / "starcitizen.exe"
        check("letter case does not matter",
              installs_running([odd], CHANNELS) == {"TECH-PREVIEW": odd.parent.parent}, installs_running([odd], CHANNELS))


section("the running game", running_checks)


# 3. Into game.installs ------------------------------------------------------------------

def remember_checks():
    with tempfile.TemporaryDirectory() as tmp:
        old, new = Path(tmp) / "old", Path(tmp) / "new"
        live, ptu = make_game(new / "LIVE"), make_game(new / "PTU")
        config = FakeConfig({"LIVE": "", "HOTFIX": ""})
        changed = remember_installs(config, {"LIVE": live, "PTU": ptu})
        check("an empty and a missing entry are filled, and their names returned",
              changed == ["LIVE", "PTU"]
              and config.get("game.installs") == {"LIVE": str(live), "PTU": str(ptu), "HOTFIX": ""},
              (changed, config.get("game.installs")))
        saves = len(config.saved)
        check("a second time nothing changes and nothing is saved",
              remember_installs(config, {"LIVE": live, "PTU": ptu}) == [] and len(config.saved) == saves,
              config.saved[saves:])

        mine = make_game(old / "LIVE")
        config = FakeConfig({"LIVE": str(mine)})
        check("a saved folder that holds the game stays",
              remember_installs(config, {"LIVE": live}) == [] and config.get("game.installs.LIVE") == str(mine),
              config.get("game.installs.LIVE"))

        # The game moved to another disk: the old folder keeps its logs, or is gone.
        leftover = old / "PTU"
        leftover.mkdir()
        (leftover / "Game.log").write_text("x", encoding="utf-8")
        for name, folder in (("only its logs are left", leftover), ("it is gone", old / "gone")):
            config = FakeConfig({"PTU": str(folder)})
            check(f"a saved folder is replaced when {name}",
                  remember_installs(config, {"PTU": ptu}) == ["PTU"] and config.get("game.installs.PTU") == str(ptu),
                  config.get("game.installs.PTU"))
        config = FakeConfig()
        both = [remember_installs(config, {"PTU": leftover}) for _ in range(2)]
        check("a folder known only by its Game.log is saved once, not at every start",
              both == [["PTU"], []] and len(config.saved) == 1, (both, config.saved))
        config = FakeConfig({"LIVE": str(old / "gone"), "PTU": ""})
        remember_installs(config, {"PTU": ptu})
        check("a channel that was not found is never touched", config.get("game.installs.LIVE") == str(old / "gone"),
              config.get("game.installs.LIVE"))


section("game.installs", remember_checks)


# 4. The process list, read for real (only this test's own process) ------------------------

def process_checks():
    own = Path(sys._base_executable)
    for name in (own.name, own.name.upper()):
        paths = process_paths(name)
        same = [path for path in paths if path is not None and str(path).lower() == str(own).lower()]
        check(f"process_paths({name!r}) finds this process's own exe", bool(same), f"{len(paths)} processes of that name")
    check("a process that does not run gives an empty list", process_paths("no-such-game-7f3a.exe") == [])

    # the program that the player is at
    check("the window in front, of whoever it is, is looked at with no error", in_front("no-such-game-7f3a.exe") is False)
    real, me = game_process._user32, os.getpid()

    def desk(window, pid):
        class User32:
            GetForegroundWindow = staticmethod(lambda: window)

            @staticmethod
            def GetWindowThreadProcessId(_window, where):
                where._obj.value = pid
                return 7 if pid else 0
        return User32
    try:
        name = game_process._image_path(me).name
        answers = []
        for window, pid, asked in ((1, me, name), (1, me, name.upper()), (1, me, "StarCitizen.exe"), (None, me, name), (1, 0, name), (1, 0xFFFFFFF0, name)):
            game_process._user32 = desk(window, pid)
            answers.append(in_front(asked))
    finally:
        game_process._user32 = real
    check("the program in front is known by its exe, in any letter case; no window, or one of nobody, is none", answers == [True, True, False, False, False, False], answers)


section("the process list", process_checks)
finish()
