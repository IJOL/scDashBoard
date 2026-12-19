"""JSON configuration with template fallback.

src/config.json holds local values and is gitignored; anything missing from
it falls back to src/config.json.template, so new settings need no migration.
Keys are dotted paths: ``config.get("telemetry.target")``. config.json only
ever holds the local overrides (never the template's values, which would
freeze the defaults) and is written by :meth:`ConfigManager.set` and by
:meth:`ConfigManager.apply_shared`.

On top of both sits the shared (group) layer from Supabase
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
            if save:
                self._write_locked()

    def save(self):
        with self._lock:
            self._write_locked()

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