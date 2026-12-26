r"""Tests for the shared (group) configuration layer.

Run from the project root:  .venv\Scripts\python.exe tests\test_shared_config.py

The group settings live in the group's server, where every client reads them; in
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
# Final review: a rate of 0, negative or not finite would flood or loop every client.
RATES = {"realtime.broadcast_interval_s": 1.0, "realtime.stale_after_s": 120}
check("a rate must be finite and above zero",
      validate_shared({"realtime.broadcast_interval_s": 0, "realtime.stale_after_s": -5}, RATES) == {}
      and validate_shared({"realtime.broadcast_interval_s": float("nan")}, RATES) == {}
      and validate_shared({"realtime.broadcast_interval_s": float("inf")}, RATES) == {}
      and validate_shared({"realtime.broadcast_interval_s": 0.5}, RATES) == {"realtime.broadcast_interval_s": 0.5})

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
    # Final review: writing must keep only the local overrides, or every
    # template default gets frozen into config.json.
    check("config.json keeps only the local overrides plus the cache",
          set(saved) == {"realtime", "shared_cache"} and saved["realtime"] == {"channel": "mine"}, repr(saved))
    check("a fresh instance starts from the cache", ConfigManager().get("realtime.channel") == "group")
    TEMPLATE_FILE.write_text(json.dumps({**TEMPLATE, "telemetry": {"target": "10.0.0.1:2942"}}), encoding="utf-8")
    check("a later template default still reaches an existing user",
          ConfigManager().get("telemetry.target") == "10.0.0.1:2942")
    TEMPLATE_FILE.write_text(json.dumps(TEMPLATE), encoding="utf-8")
    writes = []
    original_write = cm._write_locked
    cm._write_locked = lambda: (writes.append(1), original_write())
    cm.apply_shared({"realtime.channel": "group"})
    check("an unchanged shared layer is not written again", writes == [])
    cm._write_locked = original_write

    cm.apply_shared({"realtime.event": "other"}, cache=False)
    saved = json.loads(CONFIG.read_text(encoding="utf-8"))
    check("cache=False leaves the stored cache alone", saved.get("shared_cache") == {"realtime.channel": "group"})

    CONFIG.write_text(json.dumps({"shared_cache": {"realtime.heartbeat_interval_s": "x",
                                                   "realtime.event": "cached"}}), encoding="utf-8")
    check("a bad cached value is dropped on load", ConfigManager().shared_values() == {"realtime.event": "cached"})

# fetching the group values from the server ----------------------------------

from urllib.error import HTTPError, URLError  # noqa: E402

from helpers.core.shared_config import SharedConfigError, fetch_shared, refresh_shared  # noqa: E402
from helpers.realtime.connection import WHO  # noqa: E402

KEY = "scd_k"
URL = "https://server.example.dev"


class FakeResponse:
    def __init__(self, body):
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    """Stands in for urllib.request.urlopen: records the request."""

    def __init__(self, response=None, error=None):
        self._response = response
        self._error = error
        self.request = None

    def __call__(self, request, timeout=None):
        self.request = request
        if self._error is not None:
            raise self._error
        return FakeResponse(self._response)


def make_cm(tmp, name, local):
    path = Path(tmp) / name
    path.write_text(json.dumps(local), encoding="utf-8")
    config_utils.CONFIG_PATH = path
    return ConfigManager()


rows = [{"key": "realtime.channel", "value": "group"}, {"key": "x.y", "value": 1}]
opener = FakeOpener(json.dumps(rows).encode())
check("rows fetched as a dict",
      fetch_shared(URL, KEY, opener) == {"realtime.channel": "group", "x.y": 1})
check("it says who calls", opener.request.get_header("User-agent") == WHO, opener.request.header_items())
check("GET on the config table",
      opener.request.full_url == "https://server.example.dev/rest/v1/config?select=key,value"
      and opener.request.get_method() == "GET")
check("apikey header only",
      opener.request.get_header("Apikey") == KEY and opener.request.get_header("Authorization") is None)

caught_error = None
try:
    fetch_shared(URL, KEY, FakeOpener(b"{not json"))
except SharedConfigError as exc:
    caught_error = exc
check("a non-JSON body raises SharedConfigError", caught_error is not None)
try:
    fetch_shared(URL, KEY, FakeOpener(error=HTTPError(f"{URL}?apikey={KEY}", 401, "Unauthorized", {}, None)))
except SharedConfigError as exc:
    caught_error = exc
check("error text never contains the key", caught_error is not None and KEY not in str(caught_error),
      str(caught_error))
try:
    fetch_shared(URL, KEY, FakeOpener(json.dumps({"rows": []}).encode()))
    not_a_list = None
except SharedConfigError as exc:
    not_a_list = exc
check("a non-list body raises SharedConfigError", not_a_list is not None)

with tempfile.TemporaryDirectory() as tmp:
    TEMPLATE_FILE = Path(tmp) / "config.json.template"
    TEMPLATE_FILE.write_text(json.dumps(TEMPLATE), encoding="utf-8")
    config_utils.TEMPLATE_PATH = TEMPLATE_FILE
    realtime = {"realtime": {"server_key": KEY, "server_url": URL}}

    turned_away = make_cm(tmp, "401.json", {**realtime, "shared_cache": {"realtime.channel": "cached-group"}})
    check("a key that the server does not take: it says so, and what was known stays",
          refresh_shared(turned_away, FakeOpener(error=HTTPError(URL, 401, "Unauthorized", {}, None))) == "wrong-key"
          and turned_away.get("realtime.channel") == "cached-group")

    for name, err in (("404", HTTPError(URL, 404, "Not Found", {}, None)),  # Review Focus 3
                      ("429", HTTPError(URL, 429, "Too Many Requests", {}, None)),
                      ("offline", URLError("down"))):
        cm_without_cache = make_cm(tmp, f"{name}.json", realtime)
        check(f"{name} keeps defaults",
              refresh_shared(cm_without_cache, FakeOpener(error=err)) == "defaults"
              and cm_without_cache.get("realtime.channel") == "scdashboard")

    cm_with_cache = make_cm(tmp, "cached.json", {**realtime, "shared_cache": {"realtime.channel": "cached-group"}})
    check("failure with a cache keeps the cache",
          refresh_shared(cm_with_cache, FakeOpener(error=URLError("down"))) == "cached"
          and cm_with_cache.get("realtime.channel") == "cached-group")

    cm_no_key = make_cm(tmp, "nokey.json", {})
    check("no key, no request", refresh_shared(cm_no_key, FakeOpener(error=AssertionError("called"))) == "no-key")
    cm_no_url = make_cm(tmp, "nourl.json", {"realtime": {"server_key": KEY}})
    check("publishable key without URL, no request",
          refresh_shared(cm_no_url, FakeOpener(error=AssertionError("called"))) == "no-key")

    cm = make_cm(tmp, "ok.json", realtime)
    check("ok applies the values",
          refresh_shared(cm, FakeOpener(json.dumps(rows).encode())) == "ok"
          and cm.get("realtime.channel") == "group" and cm.get("x.y") is None)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
