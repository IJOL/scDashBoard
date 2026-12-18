"""JSON configuration with template fallback.

src/config.json holds local values and is gitignored; anything missing from
it falls back to src/config.json.template, so new settings need no migration.
Keys are dotted paths: ``config.get("telemetry.target")``. config.json is
created on the first :meth:`ConfigManager.set`.
"""

import copy
import json
import logging
import threading
from pathlib import Path

log = logging.getLogger(__name__)

SRC_DIR = Path(__file__).resolve().parents[2]
CONFIG_PATH = SRC_DIR / "config.json"
TEMPLATE_PATH = SRC_DIR / "config.json.template"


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
        self._config = _deep_merge(self._template, self._load_json(CONFIG_PATH))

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
            node = self._config
            for part in path.split("."):
                if not isinstance(node, dict) or part not in node:
                    return default
                node = node[part]
            return node

    def set(self, path: str, value, save: bool = True):
        with self._lock:
            parts = path.split(".")
            node = self._config
            for part in parts[:-1]:
                child = node.get(part)
                if not isinstance(child, dict):
                    child = {}
                    node[part] = child
                node = child
            node[parts[-1]] = value
            if save:
                self._write_locked()

    def save(self):
        with self._lock:
            self._write_locked()

    def _write_locked(self):
        try:
            CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(CONFIG_PATH, "w", encoding="utf-8") as handle:
                json.dump(self._config, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
        except OSError:
            log.exception("could not write %s", CONFIG_PATH)

    def all(self) -> dict:
        with self._lock:
            return copy.deepcopy(self._config)