"""Group settings shared by every participant.

The values live in the group's server (relay/wrangler.jsonc, SHARED), which only
its owner changes. Clients read them with the group's key: app users never log
in. In the app they form a layer that wins over local values for SHARED_KEYS
only (the group must agree on the channel) and is cached in config.json under
``shared_cache``.

This module must not import config_utils (config_utils imports it).
"""

import json
import logging
import math
import urllib.error
import urllib.request

log = logging.getLogger(__name__)

TABLE_PATH = "/rest/v1/config?select=key,value"


class SharedConfigError(Exception):
    """The shared values could not be fetched. Never carries the key. `status`: the
    HTTP one of the server's refusal, None when it was not a refusal."""

    def __init__(self, text, status=None):
        super().__init__(text)
        self.status = status


SHARED_KEYS = (
    "realtime.channel",
    "realtime.event",
    "realtime.broadcast_interval_s",
    "realtime.heartbeat_interval_s",
    "realtime.stale_after_s",
)


def _lookup(tree: dict, path: str):
    node = tree
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def shared_defaults(template: dict) -> dict:
    """Each shared key and its value in the (nested) template."""
    return {key: _lookup(template, key) for key in SHARED_KEYS if _lookup(template, key) is not None}


def _coerce(value, default):
    """The value in the default's type, or None when it does not fit."""
    if isinstance(value, bool) or isinstance(default, bool):
        return value if type(value) is type(default) else None
    if isinstance(default, float):
        return float(value) if isinstance(value, (int, float)) else None
    if isinstance(default, int):
        return value if isinstance(value, int) else None
    if isinstance(default, str):
        return value if isinstance(value, str) else None
    return None


def validate_shared(values: dict, defaults: dict) -> dict:
    """Keep the shared keys whose value fits the default's type.

    An int is accepted (as float) where the default is a float; a bool is
    never a number. Every numeric shared setting is a rate in seconds, so a
    number must also be finite and above zero: 0 would make every client
    broadcast or reconnect in a tight loop. Dropped keys are logged by
    name, never with their value.
    """
    clean = {}
    for key, value in (values or {}).items():
        if key not in SHARED_KEYS or key not in defaults:
            continue
        fitted = _coerce(value, defaults[key])
        if fitted is None:
            log.warning("shared setting %s has the wrong type; ignored", key)
            continue
        if isinstance(fitted, (int, float)) and not (math.isfinite(fitted) and fitted > 0):
            log.warning("shared setting %s must be a finite number above 0; ignored", key)
            continue
        clean[key] = fitted
    return clean


def fetch_shared(url: str, key: str, opener=urllib.request.urlopen, timeout: float = 10.0) -> dict:
    """Read them from the server as {key: value}.

    The key goes in the ``apikey`` header only. Errors are raised as
    SharedConfigError with a message that never contains the key.
    """
    from ..realtime.connection import WHO  # lazy: no import cycle

    request = urllib.request.Request(
        url.rstrip("/") + TABLE_PATH,
        headers={"apikey": key, "Accept": "application/json", "User-Agent": WHO},
        method="GET",
    )
    try:
        with opener(request, timeout=timeout) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        raise SharedConfigError(f"HTTP {exc.code} reading the config table", exc.code) from None
    except (urllib.error.URLError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise SharedConfigError(f"network error reading the config table: {type(reason).__name__}") from None
    try:
        rows = json.loads(body)
    except (ValueError, TypeError):
        raise SharedConfigError("the config table answered with something that is not JSON") from None
    if not isinstance(rows, list):
        raise SharedConfigError("the config table answered with something that is not a list of rows")
    return {row["key"]: row.get("value") for row in rows if isinstance(row, dict) and "key" in row}


def refresh_shared(config, opener=urllib.request.urlopen) -> str:
    """Fetch the group values into `config`: "ok", "cached", "defaults", "no-key" or
    "wrong-key".

    "no-key" means no request was made (no key, or no server); "wrong-key", that
    the server does not take the key. On a failed fetch the current layer stays:
    "cached" when it holds values (the last fetched ones), "defaults" when it is
    empty.
    """
    from ..realtime.connection import server  # lazy: no import cycle

    url, key = server(config)
    if not url:
        return "no-key"
    try:
        values = fetch_shared(url, key, opener)
    except SharedConfigError as exc:
        log.warning("shared settings not refreshed: %s", exc)
        if exc.status == 401:
            return "wrong-key"
        return "cached" if config.shared_values() else "defaults"
    config.apply_shared(values)
    return "ok"
