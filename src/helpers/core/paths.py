"""Where the app's files live, from source and inside the PyInstaller exe.

From source, resources and local files both sit in src/. In the one-file
exe there is no src/: bundled resources (the configuration template, the
icon) are unpacked to sys._MEIPASS, and files the app writes (config.json)
belong next to the exe, where they survive updates.
"""

import sys
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parents[2]


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_dir() -> Path:
    """Read-only files shipped with the app."""
    return Path(sys._MEIPASS) if is_frozen() else _SRC_DIR


def app_dir() -> Path:
    """The folder for files the app writes (next to the exe when frozen)."""
    return Path(sys.executable).resolve().parent if is_frozen() else _SRC_DIR
