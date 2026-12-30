"""JSON configuration with template fallback.

src/config.json holds local values and is gitignored; anything missing from
it falls back to src/config.json.template, so new settings need no migration.
Keys are dotted paths: ``config.get("telemetry.target")``. config.json only
ever holds the local overrides (never the template's values, which would
freeze the defaults) and is written by :meth:`ConfigManager.set`, by
:meth:`ConfigManager.renew` and by :meth:`ConfigManager.apply_shared`.

On top of both sits the shared (group) layer from the group's server
(helpers.core.shared_config): for SHARED_KEYS it wins over local values.
It is cached in config.json under ``shared_cache`` by the app itself.
"""

import copy
import json
import logging
import threading
from pathlib import Path

from .paths import app_dir, resource_dir
from .shared_config import SHARED_KEYS, shared_defaults, validate_shared

log = logging.getLogger(__name__)

SHARED_CACHE_KEY = "shared_cache"
CONFIG_VERSION_KEY = "config_version"

# From source both live in src/; in the exe the template comes from the
# bundle and config.json sits next to the exe (helpers.core.paths).
CONFIG_PATH = app_dir() / "config.json"
TEMPLATE_PATH = resource_dir() / "config.json.template"


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


# The keys config.json holds at its top that the template never lists: the version
# stamp renewal writes and the shared (group) cache. Renewal keeps them.
KEYS_MOVED_KEY = "keys_without_ctrl"
_RENEW_KEEP = (CONFIG_VERSION_KEY, SHARED_CACHE_KEY, KEYS_MOVED_KEY)
# What the app's keys were until 2026-12-30: they had Ctrl, that takes the ship down in the game.
_OLD_KEYS = {"keys": {"window": "ctrl+alt+pageup", "overlay": "ctrl+alt+insert", "panel": "ctrl+shift+pageup", "save_spot": "ctrl+shift+insert", "locate": "ctrl+shift+home"}}
_OLD_CHOICES = ("overlay", ("chat_key", "orders_key", "map_key"))


def _without_ctrl(local: dict, template: dict):
    """Once in each config.json: the keys that are the ones of before go, for the template's to count. What
    somebody chose by themself for the windows, or took away, stays, and a new one that is the same gives way.
    The chat's, the orders' and the map's begin anew, unless they were off."""
    if local.get(KEYS_MOVED_KEY):
        return
    before = copy.deepcopy(local)
    for group, old in _OLD_KEYS.items():
        kept = local.get(group)
        for name, value in old.items() if isinstance(kept, dict) else ():
            if kept.get(name) == value:
                del kept[name]
    group, names = _OLD_CHOICES
    kept = local.get(group)
    for name in names if isinstance(kept, dict) else ():
        if str(kept.get(name, "off")).lower() != "off":  # they are other keys now, and one of before may be another thing's
            del kept[name]
    from .hotkeys import combination_of  # local import: it needs Windows, and the tools read this file without it
    chosen = {str(value).lower() for value in (local.get("keys") or {}).values() if value} if isinstance(local.get("keys"), dict) else set()
    for group, off in (("keys", ""), ("overlay", "off")):
        for name, value in (template.get(group) or {}).items():
            path = f"{group}.{name}"
            if (group == "keys" or name in names) and name not in (local.get(group) or {}) and combination_of(path, value) in chosen:
                local.setdefault(group, {})[name] = off
                log.info("%s has no key: the player had chosen that one for something else", path)
    if local != before:
        local[KEYS_MOVED_KEY] = True


def _renew_prune(node: dict, template, prefix: str) -> tuple[dict, list[str]]:
    """Prune one level of the local values against the template.

    Returns what stays (a new dict) and the dropped dotted keys. A key the
    template no longer has goes — with every leaf below it, since nothing
    reads those keys — and a value where the template has a group, or a
    group where it has a value (not None), goes too: nothing could read
    them. What stays: the keys in ``_RENEW_KEEP``, the local value of a
    template key whose value is None (the group, its owner tokens, the
    window, the hold lengths), and every other value.
    """
    kept: dict = {}
    dropped: list[str] = []
    for key, value in node.items():
        path = f"{prefix}.{key}" if prefix else key
        if not prefix and key in _RENEW_KEEP:
            kept[key] = value
            continue
        if not isinstance(template, dict) or key not in template:
            if isinstance(value, dict) and value:
                sub, sub_dropped = _renew_prune(value, {}, path)
                if sub:
                    kept[key] = sub
                dropped.extend(sub_dropped)
            else:
                dropped.append(path)
            continue
        expected = template[key]
        if expected is None:
            kept[key] = value
        elif isinstance(expected, dict) != isinstance(value, dict):
            dropped.append(path)
        elif isinstance(value, dict):
            sub, sub_dropped = _renew_prune(value, expected, path)
            if sub:
                kept[key] = sub
            dropped.extend(sub_dropped)
        else:
            kept[key] = value
    return kept, dropped


class ConfigManager:
    """Process-wide configuration singleton."""

    _instance: "ConfigManager | None" = None
    _instance_lock = threading.Lock()

    @classmethod
    def get_instance(cls) -> "ConfigManager":
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def __init__(self):
        self._lock = threading.Lock()
        self._template = self._load_json(TEMPLATE_PATH)
        self._local = self._load_json(CONFIG_PATH)  # what config.json holds; written back alone
        _without_ctrl(self._local, self._template)
        self._config = _deep_merge(self._template, self._local)
        cached = self._local.get(SHARED_CACHE_KEY)
        self._shared = validate_shared(cached, shared_defaults(self._template)) if isinstance(cached, dict) else {}

    @staticmethod
    def _load_json(path: Path) -> dict:
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, dict) else {}
        except FileNotFoundError:
            return {}
        except (OSError, json.JSONDecodeError):
            log.exception("could not read %s", path)
            return {}

    def get(self, path: str, default=None):
        with self._lock:
            if path in self._shared:
                return self._shared[path]
            node = self._config
            for part in path.split("."):
                if not isinstance(node, dict) or part not in node:
                    return default
                node = node[part]
            return node

    @staticmethod
    def _set_path(tree: dict, parts, value):
        node = tree
        for part in parts[:-1]:
            child = node.get(part)
            if not isinstance(child, dict):
                child = {}
                node[part] = child
            node = child
        node[parts[-1]] = value

    def set(self, path: str, value, save: bool = True):
        with self._lock:
            parts = path.split(".")
            self._set_path(self._config, parts, value)
            self._set_path(self._local, parts, copy.deepcopy(value))
            if parts[0] == "keys" or path.endswith("_key") and parts[0] == "overlay":
                self._local[KEYS_MOVED_KEY] = True  # chosen among the ones of now, whichever it is
            if save:
                self._write_locked()

    def save(self):
        with self._lock:
            self._write_locked()

    def renew(self, version: str) -> list[str]:
        """Bring config.json up to date with `version` (the 2026-12-19 design).

        When the stamped version is another one or missing: drop the keys the
        template no longer has, keep every other value, stamp the version and
        save once. The dropped dotted keys come back, each logged by name —
        never its value, some keys hold secrets. The same version changes
        nothing and writes nothing. A config.json that exists but cannot be
        read is never written: somebody may still save it. Everything runs
        under the manager's lock, and the running values follow at once.
        """
        with self._lock:
            try:
                if CONFIG_PATH.exists():
                    on_disk = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                    if not isinstance(on_disk, dict):
                        return []
            except (OSError, ValueError):
                return []
            if self._local.get(CONFIG_VERSION_KEY) == version:
                return []
            kept, dropped = _renew_prune(self._local, self._template, "")
            self._local = kept
            self._local[CONFIG_VERSION_KEY] = version
            self._config = _deep_merge(self._template, self._local)
            self._write_locked()
            for key in dropped:
                log.info("config renewal dropped obsolete key %s", key)
            return dropped

    def apply_shared(self, values: dict, cache: bool = True):
        """Replace the shared (group) layer; optionally cache it in config.json."""
        with self._lock:
            self._shared = validate_shared(values, shared_defaults(self._template))
            if cache and self._local.get(SHARED_CACHE_KEY) != self._shared:
                self._local[SHARED_CACHE_KEY] = dict(self._shared)
                self._config[SHARED_CACHE_KEY] = dict(self._shared)
                self._write_locked()

    def shared_values(self) -> dict:
        """A copy of the shared layer (empty when nothing was fetched or cached)."""
        with self._lock:
            return dict(self._shared)

    def _write_locked(self):
        try:
            CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(CONFIG_PATH, "w", encoding="utf-8") as handle:
                json.dump(self._local, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
        except OSError:
            log.exception("could not write %s", CONFIG_PATH)

    def all(self) -> dict:
        with self._lock:
            return copy.deepcopy(self._config)
