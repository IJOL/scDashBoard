r"""Tests for ConfigManager.renew: config.json brought up to date with a new version.

Run from the project root:  .venv\Scripts\python.exe tests\test_config_renewal.py

Design of 2026-12-19 ("Config renewal"): when the version that last wrote config.json
is another one, the keys the template no longer has are dropped, every value of the
others is kept, the version is stamped and the file saved. Nothing goes back to its
default in silence, and every key dropped is logged by its name, never with its value.
Everything here happens in a temporary folder.
"""

import json
import logging
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.core import config_utils  # noqa: E402
from helpers.core.config_utils import ConfigManager  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


class Lines(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(self.format(record))


LOG = Lines()
logging.getLogger(config_utils.__name__).addHandler(LOG)
logging.getLogger(config_utils.__name__).setLevel(logging.DEBUG)
logging.getLogger(config_utils.__name__).propagate = False

TEMPLATE = {
    "game": {"environment": "auto", "installs": {"LIVE": "", "PTU": ""}},
    "overlay": {"enabled": True, "position": "auto"},
    "realtime": {"channel": "scdashboard", "event": "e", "broadcast_interval_s": 1.0, "heartbeat_interval_s": 30,
                 "stale_after_s": 120, "group": None, "owned": None},
    "actions": {"favourites": [], "hold_ms": None},
    "ui": {"window": None},
}
VERSION, OLDER = "v0.1.4-abcdef1-quartz", "v0.1.3-a87d189-quartz"


class Files:
    """A temporary template and config.json, and a ConfigManager over them."""

    def __init__(self, saved=None, text=None):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        template = Path(self._tmp.name) / "config.json.template"
        template.write_text(json.dumps(TEMPLATE), encoding="utf-8")
        if saved is not None or text is not None:
            self.path.write_text(text if text is not None else json.dumps(saved), encoding="utf-8")
            os.utime(self.path, (1000, 1000))
        config_utils.CONFIG_PATH, config_utils.TEMPLATE_PATH = self.path, template
        self.config = ConfigManager()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self._tmp.cleanup()

    @property
    def saved(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    @property
    def touched(self):
        return self.path.stat().st_mtime != 1000


def dropping_checks():
    old = {
        "config_version": OLDER,
        "overlay": {"enabled": True, "position": "10,20", "shadow": "SECRET-1"},
        "game": {"environment": "LIVE", "installs": {"LIVE": "C:/x", "STAGING": "C:/SECRET-2"}},
        "legacy": {"deep": {"key": "SECRET-3"}, "other": 1},
        "loose": "SECRET-4",
    }
    with Files(old) as files:
        dropped = files.config.renew(VERSION)
        check("the keys the template no longer has are dropped, wherever they are",
              sorted(dropped) == ["game.installs.STAGING", "legacy.deep.key", "legacy.other", "loose", "overlay.shadow"], dropped)
        check("every other value stays, also one that is the default; no empty group is left, and the version is stamped",
              files.saved == {"config_version": VERSION, "overlay": {"enabled": True, "position": "10,20"},
                              "game": {"environment": "LIVE", "installs": {"LIVE": "C:/x"}}}, files.saved)
        check("the running app sees it at once", files.config.get("overlay.shadow", "gone") == "gone"
              and files.config.get("legacy", "gone") == "gone" and files.config.get("overlay.position") == "10,20"
              and files.config.get("game.installs") == {"LIVE": "C:/x", "PTU": ""}, files.config.get("game.installs"))
        said = "\n".join(LOG.lines)
        check("each key dropped is logged by its name, never with its value",
              all(key in said for key in dropped) and "SECRET" not in said, said)


section("dropping", dropping_checks)


def keeping_checks():
    whole = {
        "config_version": OLDER,
        "shared_cache": {"realtime.channel": "group"},
        "realtime": {"group": {"id": "g", "name": "Mining", "private": False}, "owned": {"g": "token"}, "channel": "mine"},
        "actions": {"favourites": ["v_a", "v_b"], "hold_ms": {"v_a": 500}},
        "ui": {"window": [1, 2, 3, 4]},
    }
    with Files(whole) as files:
        dropped = files.config.renew(VERSION)
        check("what the app keeps for itself stays whole: the group's cache, its group and tokens, the window, the lists",
              dropped == [] and files.saved == {**whole, "config_version": VERSION}, (dropped, files.saved))
    inside = {"config_version": OLDER, "overlay": {"position": "1,2", "config_version": "x", "shared_cache": {"y": 1}}}
    with Files(inside) as files:
        dropped = files.config.renew(VERSION)
        check("those names are the app's at the top only: inside a group they are keys like the others",
              sorted(dropped) == ["overlay.config_version", "overlay.shared_cache.y"]
              and files.saved == {"config_version": VERSION, "overlay": {"position": "1,2"}}, (dropped, files.saved))
    odd = {"config_version": OLDER, "overlay": 5, "game": {"environment": {"x": 1}, "installs": ["C:/x"]},
           "realtime": {"channel": "mine"}}
    with Files(odd) as files:
        dropped = files.config.renew(VERSION)
        check("a value where a group belongs, or a group where a value does, is dropped too: nothing could read it",
              sorted(dropped) == ["game.environment", "game.installs", "overlay"]
              and files.saved == {"config_version": VERSION, "realtime": {"channel": "mine"}}
              and files.config.get("overlay.enabled") is True and files.config.get("game.environment") == "auto",
              (dropped, files.saved))


section("keeping", keeping_checks)


def when_checks():
    with Files({"config_version": VERSION, "legacy": 1}) as files:
        check("the same version changes nothing and writes nothing", files.config.renew(VERSION) == [] and not files.touched)
    with Files({"legacy": 1, "overlay": {"position": "1,2"}}) as files:
        check("a config from before there was a stamp is brought up to date", files.config.renew(VERSION) == ["legacy"]
              and files.saved == {"config_version": VERSION, "overlay": {"position": "1,2"}}, files.saved)
    with Files() as files:
        check("a first start just stamps the version", files.config.renew(VERSION) == [] and files.saved == {"config_version": VERSION})
        files.config.set("overlay.position", "3,4")
        check("... and what is saved later keeps the stamp",
              files.saved == {"config_version": VERSION, "overlay": {"position": "3,4"}}, files.saved)
        check("the stamp is no setting", "config_version" not in TEMPLATE and files.config.get("overlay.position") == "3,4")
    for broken in ('{"overlay": {"position": "1,2"', "[1, 2]", ""):
        with Files(text=broken) as files:
            check(f"a config.json that cannot be read ({broken[:12]!r}) is left as it is: somebody may still save it",
                  files.config.renew(VERSION) == [] and files.path.read_text(encoding="utf-8") == broken and not files.touched)


section("when", when_checks)

gui = (ROOT / "src" / "gui.py").read_text(encoding="utf-8")
check("gui.py renews the config right after reading it, before any part uses it",
      0 < gui.find("ConfigManager.get_instance()") < gui.find("config.renew(VERSION)") < gui.find("TelemetryService(bus, config)"))

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
sys.exit(0)
