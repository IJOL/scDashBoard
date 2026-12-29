r"""Tests for helpers.core.paths: where things live in the frozen exe.

Run from the project root:  .venv\Scripts\python.exe tests\test_paths.py

Inside the exe there is no src/: the template is read from the bundle
(sys._MEIPASS) and config.json lives next to the exe. From source nothing
changes.
"""

import contextlib
import importlib
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.core import config_utils  # noqa: E402
from helpers.core.paths import app_dir, is_frozen, resource_dir  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


_MISSING = object()


@contextlib.contextmanager
def frozen_as(meipass, executable):
    saved = {name: getattr(sys, name, _MISSING) for name in ("frozen", "_MEIPASS", "executable")}
    sys.frozen = True
    sys._MEIPASS = str(meipass)
    sys.executable = str(executable)
    try:
        yield
    finally:
        for name, value in saved.items():
            if value is _MISSING:
                if hasattr(sys, name):
                    delattr(sys, name)
            else:
                setattr(sys, name, value)


check("source: not frozen", not is_frozen())
check("source: resources and app dir are src",
      resource_dir() == ROOT / "src" and app_dir() == ROOT / "src")

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp).resolve()  # Windows may give it by its short name: C:\\Users\\RUNNER~1
    with frozen_as(meipass=tmp / "bundle", executable=tmp / "app" / "scDashBoard.exe"):
        check("frozen: detected", is_frozen())
        check("frozen: resources from the bundle", resource_dir() == tmp / "bundle")
        check("frozen: app dir is the exe's folder", app_dir() == tmp / "app")
        reloaded = importlib.reload(config_utils)
        check("frozen: template from the bundle, config next to the exe",
              reloaded.TEMPLATE_PATH == tmp / "bundle" / "config.json.template"
              and reloaded.CONFIG_PATH == tmp / "app" / "config.json",
              f"{reloaded.TEMPLATE_PATH} | {reloaded.CONFIG_PATH}")

reloaded = importlib.reload(config_utils)
check("back to source paths",
      reloaded.CONFIG_PATH == ROOT / "src" / "config.json"
      and reloaded.TEMPLATE_PATH == ROOT / "src" / "config.json.template")

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
