r"""Tests for the shared (group) configuration layer.

Run from the project root:  .venv\Scripts\python.exe tests\test_shared_config.py

The group settings live in a Supabase table that every client reads; in
the app they form a layer that wins over local values for the five shared
keys only, is validated by type against the template defaults, and is
cached in config.json so an offline start keeps the group's values.
"""

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.core import config_utils  # noqa: E402
from helpers.core.config_utils import ConfigManager  # noqa: E402
from helpers.core.shared_config import SHARED_KEYS, shared_defaults, validate_shared  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


TEMPLATE = {
    "telemetry": {"target": "127.0.0.1:2942"},
    "realtime": {
        "channel": "scdashboard",
        "event": "scdashboard-event",
        "broadcast_interval_s": 1.0,
        "heartbeat_interval_s": 30,
        "stale_after_s": 120,
    },
}

check("five shared keys in order", SHARED_KEYS == (
    "realtime.channel", "realtime.event", "realtime.broadcast_interval_s",
    "realtime.heartbeat_interval_s", "realtime.stale_after_s"))
check("defaults come from the template", shared_defaults(TEMPLATE) == {
    "realtime.channel": "scdashboard", "realtime.event": "scdashboard-event",
    "realtime.broadcast_interval_s": 1.0, "realtime.heartbeat_interval_s": 30,
    "realtime.stale_after_s": 120})
check("bool never accepted as a number",
      validate_shared({"realtime.stale_after_s": True}, {"realtime.stale_after_s": 120}) == {})

with tempfile.TemporaryDirectory() as tmp:
    CONFIG = Path(tmp) / "config.json"
    TEMPLATE_FILE = Path(tmp) / "config.json.template"
    TEMPLATE_FILE.write_text(json.dumps(TEMPLATE), encoding="utf-8")
    CONFIG.write_text(json.dumps({"realtime": {"channel": "mine"}}), encoding="utf-8")
    config_utils.CONFIG_PATH = CONFIG
    config_utils.TEMPLATE_PATH = TEMPLATE_FILE

    cm = ConfigManager()
    check("local beats template before any shared value", cm.get("realtime.channel") == "mine")
    check("no shared layer yet", cm.shared_values() == {})

    cm.apply_shared({"realtime.channel": "group", "telemetry.target": "1.2.3.4:1"})
    check("shared beats local", cm.get("realtime.channel") == "group")
    check("non-shared keys are ignored", cm.get("telemetry.target") == "127.0.0.1:2942")
    layer = cm.shared_values()
    layer["realtime.channel"] = "tampered"
    check("shared_values returns a copy of the layer", cm.get("realtime.channel") == "group")

    cm.apply_shared({"realtime.broadcast_interval_s": "fast"})  # Review Focus 2
    check("wrongly typed value dropped, default kept", cm.get("realtime.broadcast_interval_s") == 1.0)
    check("a new layer replaces the old one", cm.get("realtime.channel") == "mine")

    cm.apply_shared({"realtime.broadcast_interval_s": 2})
    value = cm.get("realtime.broadcast_interval_s")
    check("int accepted for a float default", value == 2.0 and isinstance(value, float), repr(value))

    cm.apply_shared({"realtime.channel": "group"})
    saved = json.loads(CONFIG.read_text(encoding="utf-8"))
    check("cache persisted", saved.get("shared_cache") == {"realtime.channel": "group"}, repr(saved.get("shared_cache")))
    check("local value untouched by the cache", saved["realtime"]["channel"] == "mine")
    check("a fresh instance starts from the cache", ConfigManager().get("realtime.channel") == "group")

    cm.apply_shared({"realtime.event": "other"}, cache=False)
    saved = json.loads(CONFIG.read_text(encoding="utf-8"))
    check("cache=False leaves the stored cache alone", saved.get("shared_cache") == {"realtime.channel": "group"})

    CONFIG.write_text(json.dumps({"shared_cache": {"realtime.heartbeat_interval_s": "x",
                                                   "realtime.event": "cached"}}), encoding="utf-8")
    check("a bad cached value is dropped on load", ConfigManager().shared_values() == {"realtime.event": "cached"})

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
