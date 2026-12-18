r"""Regression tests for the main window's pure helpers.

Run from the project root:  .venv\Scripts\python.exe tests\test_main_window.py

No wx App is created; only the pure rendering helpers are imported.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.ui.main_frame import mission_lines, mission_progress, select_mission  # noqa: E402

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
check("progress uses the game total for telemetry missions",
      mission_progress({"objectives": [("done", True)] * 3 + [("Go", False)], "total": 5}) == "3/5")
check("progress uses the list length for detailed log missions",
      mission_progress({"objectives": [("a", True), ("b", False)]}, detailed=True) == "1/2")
check("no mission, no progress", mission_progress(None) == "")

log_mission = {"title": "Cease and Desist", "objectives": [("A", True), ("B", False)]}
telemetry_same = {"title": "Cease and Desist", "objectives": [("done", True), ("B", False)], "total": 2}
telemetry_other = {"title": "Other Contract", "objectives": [("done", True)], "total": 1}
check("the log mission shows when telemetry has nothing (review item 28)",
      select_mission(log_mission, None) == (log_mission, True))
check("same title: the log list wins", select_mission(log_mission, telemetry_same) == (log_mission, True))
check("disagreeing titles: the tracked contract wins (review item 29)",
      select_mission(log_mission, telemetry_other) == (telemetry_other, False))
check("no log: telemetry", select_mission(None, telemetry_same) == (telemetry_same, False))
check("nothing: no mission", select_mission(None, None) == (None, False))

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")