r"""Regression tests for the single-instance guard (one scDashBoard per session).

Run from the project root:  .venv\Scripts\python.exe tests\test_single_instance.py
"""

import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


# 1. the named mutex: the first holder runs, the next one is refused ---------------
# 2026-12-19 (user): SCLogAnalyzer allows one instance only, and so must this
# app: two copies would run two telemetry clients and two overlays on top of
# each other. A unique name keeps the test away from a running app.
from helpers.core import single_instance  # noqa: E402

name = f"Global\\scDashBoard_test_{uuid.uuid4().hex}"
check("the first instance takes the mutex", single_instance.acquire(name) is True)
check("a second instance is refused while the first runs", single_instance.acquire(name) is False)
single_instance.release_all()
check("once the first one is gone, a new instance may run", single_instance.acquire(name) is True)
single_instance.release_all()
check("the app's mutex is one per machine session, named like SCLogAnalyzer's",
      single_instance.MUTEX_NAME == "Global\\scDashBoard_SingleInstance_Mutex")

# 1b. the real case: another PROCESS holds it. A child process takes the mutex
# and keeps it until its stdin closes; while it lives this process is refused,
# and once it exits (Windows closes its handle) this one may run.
import subprocess  # noqa: E402

holder_name = f"Global\\scDashBoard_test_{uuid.uuid4().hex}"
holder_code = (
    "import sys; sys.path.insert(0, sys.argv[1]); "
    "from helpers.core import single_instance; "
    "print('held' if single_instance.acquire(sys.argv[2]) else 'refused', flush=True); "
    "sys.stdin.read()"
)
holder = subprocess.Popen([sys.executable, "-B", "-c", holder_code, str(ROOT / "src"), holder_name],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
try:
    first_line = holder.stdout.readline().strip()
    check("another process takes the mutex first", first_line == "held", first_line)
    check("this process is refused while the other one runs",
          single_instance.acquire(holder_name) is False)
finally:
    holder.stdin.close()
    holder.wait(timeout=30)
check("once the other process has exited, this one may run",
      single_instance.acquire(holder_name) is True)
single_instance.release_all()

# 2. the startup guard tells the player and does not start a second copy ----------
import gui  # noqa: E402

notes = []
allowed = gui.guard_single_instance(acquire=lambda: False, notify=lambda text, title: notes.append((text, title)))
told = allowed is False and len(notes) == 1 and "already running" in notes[0][0]
check("a second instance is told and does not start", told, "" if told else notes)
# The window starts hidden (2026-12-22): the running copy may show nothing at
# all, so the box says where it is instead of asking to close it.
text = notes[0][0] if notes else ""
check("the box says the running copy is in the tray and how to open it",
      "tray" in text.lower() and "click" in text.lower() and "Close it" not in text, text)
notes.clear()
check("the only instance starts without a message",
      gui.guard_single_instance(acquire=lambda: True, notify=lambda text, title: notes.append(text)) is True
      and not notes, notes)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
