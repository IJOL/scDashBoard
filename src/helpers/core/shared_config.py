"""Group settings shared by every participant through Supabase.

The values live in the read-only ``public.config`` table of the project
(key text, value jsonb), prepared and updated only by
``tools/supabase_setup.py``. Clients read them with the publishable key, as
the anonymous ``anon`` role: app users never authenticate. In the app they
form a layer that wins over local values for SHARED_KEYS only (the group
must agree on the channel) and is cached in config.json under
``shared_cache``.

This module must not import config_utils (config_utils imports it).
"""

import logging

log = logging.getLogger(__name__)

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
    never a number. Dropped keys are logged by name, never with their value.
    """
    clean = {}
    for key, value in (values or {}).items():
        if key not in SHARED_KEYS or key not in defaults:
            continue
        fitted = _coerce(value, defaults[key])
        if fitted is None:
            log.warning("shared setting %s has the wrong type; ignored", key)
            continue
        clean[key] = fitted
    return clean
