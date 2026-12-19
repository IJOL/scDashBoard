r"""Regression tests for grabbing the overlay (Ctrl+Alt + drag) and its compact switch.

Run from the project root:  .venv\Scripts\python.exe tests\test_overlay_grab.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


# 1. the pure grab decisions --------------------------------------------------------
# 2026-12-19 (user): move the overlay with the mouse while a key combination
# is held over it (Ctrl+Alt), and switch the compact layout from a button.
from helpers.overlay.grab import clamp_position, drag_position, hit, wants_grab  # noqa: E402

RECT = (1000, 600, 420, 200)  # the presented window: x, y, w, h
check("Ctrl+Alt with the cursor over the overlay grabs it", wants_grab(True, True, (1100, 650), RECT, False))
check("Ctrl alone does not", not wants_grab(True, False, (1100, 650), RECT, False))
check("Alt alone does not", not wants_grab(False, True, (1100, 650), RECT, False))
check("Ctrl+Alt with the cursor elsewhere does not", not wants_grab(True, True, (900, 650), RECT, False))
check("the right and bottom edges are outside",
      not wants_grab(True, True, (1420, 650), RECT, False) and not wants_grab(True, True, (1100, 800), RECT, False))
check("a drag keeps the grab, keys released and cursor outside", wants_grab(False, False, (50, 50), RECT, True))

SCREEN = (0, 0, 2560, 1440)  # the virtual screen
check("a drag keeps the grab offset", drag_position((1300, 700), (100, 40), (420, 200), SCREEN) == (1200, 660))
check("dragging past the left and top edges stops at the screen",
      drag_position((10, 5), (100, 40), (420, 200), SCREEN) == (0, 0))
check("dragging past the right and bottom edges keeps the panel on screen",
      drag_position((2550, 1430), (100, 40), (420, 200), SCREEN) == (2140, 1240))
check("a monitor on the left (negative coordinates) is reachable",
      drag_position((-1500, 300), (100, 40), (420, 200), (-1920, 0, 4480, 1440)) == (-1600, 260))
check("a saved position from another monitor layout comes back on screen",
      clamp_position(5000, -300, (840, 307), SCREEN) == (1720, 0))
check("a position on screen stays", clamp_position(100, 100, (840, 307), SCREEN) == (100, 100))
check("the button is hit inside its rectangle only",
      hit((374, 6, 34, 20), 380, 10) and not hit((374, 6, 34, 20), 373, 10) and not hit((374, 6, 34, 20), 380, 26))

# 2. the window's mouse messages ----------------------------------------------------
from helpers.overlay.layered_window import (  # noqa: E402
    WM_CAPTURECHANGED,
    WM_LBUTTONDOWN,
    WM_LBUTTONUP,
    WM_MOUSEMOVE,
    decode_mouse,
)

check("a click decodes to down at its client position", decode_mouse(WM_LBUTTONDOWN, (40 << 16) | 120) == ("down", 120, 40))
check("coordinates left of or above the window decode as negative (mouse captured)",
      decode_mouse(WM_MOUSEMOVE, ((0x10000 - 3) << 16) | (0x10000 - 5)) == ("move", -5, -3))
check("the button release decodes", decode_mouse(WM_LBUTTONUP, 0)[0] == "up")
check("losing the mouse capture decodes", decode_mouse(WM_CAPTURECHANGED, 0) == ("lost", 0, 0))
check("other messages are left to Windows", decode_mouse(0x0100, 0) is None)

# 3. a real (never shown) window: styles, moving, presenting and the procedure ----
from helpers.overlay import layered_window as lw  # noqa: E402

window = lw.LayeredWindow(-5000, -5000, 120, 60)
try:
    window.set_click_through(False)
    grabbed_style = lw.user32.GetWindowLongPtrW(window.hwnd, lw.GWL_EXSTYLE)
    window.set_click_through(True)
    normal_style = lw.user32.GetWindowLongPtrW(window.hwnd, lw.GWL_EXSTYLE)
    check("grabbed, the window receives the mouse and still never takes focus",
          not grabbed_style & lw.WS_EX_TRANSPARENT and grabbed_style & lw.WS_EX_NOACTIVATE)
    check("released, the window lets the mouse through again", bool(normal_style & lw.WS_EX_TRANSPARENT))
    window.move(-4000, -4100)
    window.present(height=30, width=80)
    check("moving and presenting update the window's rectangle", window.rect() == (-4000, -4100, 80, 30), window.rect())
    events = []
    window.on_mouse = lambda kind, x, y: events.append((kind, x, y))
    answer = lw._window_proc(window.hwnd, lw.WM_LBUTTONDOWN, 0, (7 << 16) | 9)
    check("the window procedure hands a click to its window", events == [("down", 9, 7)] and answer == 0, events)
    check("a click never activates the window",
          lw._window_proc(window.hwnd, lw.WM_MOUSEACTIVATE, 0, 0) == lw.MA_NOACTIVATE)

    def broken(kind, x, y):
        raise RuntimeError("handler bug")

    window.on_mouse = broken
    try:
        lw._window_proc(window.hwnd, lw.WM_MOUSEMOVE, 0, 0)
        check("a failing handler is logged, never raised into the message loop", True)
    except Exception as exc:
        check("a failing handler is logged, never raised into the message loop", False, repr(exc))
finally:
    hwnd = window.hwnd
    window.destroy()
check("a destroyed window leaves the procedure's table", hwnd not in lw.LayeredWindow._windows)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
