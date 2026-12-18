r"""Regression tests for the main window's pure helpers.

Run from the project root:  .venv\Scripts\python.exe tests\test_main_window.py

No wx App is created; only the pure rendering helpers are imported.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.ui.main_frame import mission_lines  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


telemetry_mission = {
    "title": "A Chance to Impress",
    "objectives": [("done", True)] * 3 + [("Go to Glaciem Ring", False)],
    "total": 4,
}
check("completed placeholders collapse to one count line",
      mission_lines(telemetry_mission) == ["3 done", "[ ] Go to Glaciem Ring"])
check("detailed list keeps every real text",
      mission_lines({"title": "T", "objectives": [("A", True), ("B", False)]}, detailed=True)
      == ["[x] A", "[ ] B"])
check("no mission, no lines", mission_lines(None) == [] and mission_lines({}) == [])
check("open only", mission_lines({"objectives": [("Go", False)]}) == ["[ ] Go"])

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")