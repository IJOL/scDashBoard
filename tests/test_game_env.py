r"""Tests for the game install resolution: machine paths live only in the configuration.

Run from the project root:  .venv\Scripts\python.exe tests\test_game_env.py

Covers the "auto" choice by the most recent Game.log (SCLogAnalyzer's
detect_active_environment approach), an explicit environment, empty and
missing installs, the derived Game.log and profile paths, and a guard that
no code file hardcodes an install path.
"""

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.core.game_env import GameEnvironment  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


class FakeConfig:
    def __init__(self, values):
        self._values = values

    def get(self, key, default=None):
        return self._values.get(key, default)


def touch(path, mtime):
    path.write_text("x", encoding="utf-8")
    os.utime(path, (mtime, mtime))


with tempfile.TemporaryDirectory() as tmp:
    live = Path(tmp) / "LIVE"
    ptu = Path(tmp) / "PTU"
    live.mkdir()
    ptu.mkdir()
    installs = {"LIVE": str(live), "PTU": str(ptu)}
    env = GameEnvironment(FakeConfig({"game.installs": installs}))

    check("no log anywhere: the first configured install", env.active() == ("LIVE", live))
    touch(ptu / "Game.log", 1000)
    check("only one install has a log: that one", env.active() == ("PTU", ptu))
    touch(live / "Game.log", 2000)
    check("the most recent Game.log wins", env.active() == ("LIVE", live))
    os.utime(ptu / "Game.log", (3000, 3000))
    check("follows the game that writes its log", env.active() == ("PTU", ptu))
    os.utime(live / "Game.log", (3000, 3000))
    check("a tie keeps the configured order", env.active() == ("LIVE", live))

    check("Game.log path derives from the install", env.game_log_path() == live / "Game.log")
    check("profile path derives from the install",
          env.profile_path() == live / "user" / "client" / "0" / "Profiles" / "default"
          / "attributes.xml")

    forced = GameEnvironment(FakeConfig({"game.installs": installs, "game.environment": "ptu"}))
    check("an explicit environment wins, any case", forced.active() == ("PTU", ptu))
    unknown = GameEnvironment(FakeConfig({"game.installs": installs, "game.environment": "EPTU"}))
    check("an unknown environment falls back to auto", unknown.active() == ("LIVE", live))

    blank = GameEnvironment(FakeConfig({"game.installs": {"LIVE": str(live), "PTU": ""}}))
    check("an empty install path is ignored", list(blank.installs()) == ["LIVE"])
    odd = GameEnvironment(FakeConfig({"game.installs": {"LIVE": 5, "PTU": str(ptu), "EPTU": ["x"], "HOTFIX": None}}))
    check("... and so is a folder that is not a text: it would stop the overlay on every tick",
          list(odd.installs()) == ["PTU"] and odd.active() == ("PTU", ptu), odd.installs())
    for value in ([str(live)], str(live), 5):
        broken = GameEnvironment(FakeConfig({"game.installs": value}))
        check(f"installs saved as a {type(value).__name__} are no installs", broken.installs() == {} and broken.active() is None)

    nothing = GameEnvironment(FakeConfig({}))
    check("no installs: nothing resolved",
          nothing.active() is None and nothing.game_log_path() is None
          and nothing.profile_path() is None)

# The configuration is the only place that names an install.
with open(ROOT / "src" / "config.json.template", encoding="utf-8") as handle:
    template = json.load(handle)
game = template.get("game", {})
check("template lists the LIVE and PTU installs", {"LIVE", "PTU"} <= set(game.get("installs", {})))
# Zero setup (2026-12-25): the template ships in every exe, so it names nobody's folders;
# helpers.core.game_finder finds the installs and saves them in config.json.
check("template names no install folder", not any(game.get("installs", {}).values()), game.get("installs"))
check("template picks the install automatically", game.get("environment") == "auto")
check("template has no other game path",
      "profile_path" not in template.get("telemetry", {})
      and "path" not in template.get("gamelog", {}))

code_files = list((ROOT / "src").rglob("*.py")) + list((ROOT / "tools").rglob("*.py"))
offenders = [str(p.relative_to(ROOT)) for p in code_files
             if "Roberts Space Industries" in p.read_text(encoding="utf-8", errors="replace")]
check("no code file hardcodes an install path", offenders == [], ", ".join(offenders))

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
