r"""What the panel on a touch screen of the PC decides (helpers.web.screens).

Run from the project root:  .venv\Scripts\python.exe -B tests\test_web_screens.py

Plan 2026-12-28-web-panel-4, Task 1. Figures only: no window, no browser, no pointer.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.web import screens as s  # noqa: E402

failures = []


def same(name, got, wanted):
    ok = got == wanted
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f"  [{got!r}, not {wanted!r}]"))
    if not ok:
        failures.append(name)


MAIN, RIGHT, EDGE = (0, 0, 2560, 1440), (2560, 200, 4480, 1280), (0, 1440, 2560, 2160)
same("a screen's name", s.name_of(EDGE), "2560x720 at 0,1440")
same("one at the left", s.name_of((-1920, 0, 0, 1080)), "1920x1080 at -1920,0")
LAPTOP = (0, 0, 1920, 1200)
for name, there, touch, wanted in (
        ("the one that Windows knows", (MAIN, RIGHT, EDGE), (RIGHT,), RIGHT), ("two of them: the bar", (MAIN, RIGHT, EDGE), (RIGHT, EDGE), EDGE),
        ("Windows gives the touches to the main one: the bar", (MAIN, RIGHT, EDGE), (MAIN,), EDGE), ("Windows knows of none: the bar", (MAIN, EDGE), (), EDGE),
        ("no touch and no bar", (MAIN, RIGHT), (), None), ("a laptop's own screen is never taken", (LAPTOP,), (LAPTOP,), None),
        ("nor a wide main one", (EDGE_MAIN := (0, 0, 5120, 1440),), (), None), ("one that has gone", (MAIN,), (EDGE,), None)):
    same(f"found: {name}", s.find_touch(list(there), list(touch)), wanted)
same("which is a touch bar", [s.looks_like_a_bar(r) for r in (EDGE, MAIN, RIGHT, (0, 0, 0, 0))], [True, False, False, False])

same("the bar under the main one: the pointer stays above", s.free_zone([MAIN, EDGE], EDGE), (0, 0, 2560, 1440))
same("... and a third at the right keeps what is above", s.free_zone([MAIN, RIGHT, EDGE], EDGE), (0, 0, 4480, 1440))
same("the panel at the right", s.free_zone([MAIN, RIGHT], RIGHT), (0, 0, 2560, 1440))
same("the panel at the left", s.free_zone([MAIN, (-1920, 0, 0, 1080)], (-1920, 0, 0, 1080)), (0, 0, 2560, 1440))
same("the panel on the main one", s.free_zone([MAIN, RIGHT], MAIN), (2560, 0, 4480, 1440))
same("one screen alone: it cannot be kept out", s.free_zone([MAIN], MAIN), None)

same("free: shut in the zone", s.confine((0, 0, 2560, 2160), (0, 0, 2560, 1440)), (0, 0, 2560, 1440))
same("the game has it in a smaller place: it stays there", s.confine((100, 100, 900, 700), (0, 0, 2560, 1440)), (100, 100, 900, 700))
same("a place that is over both: the part of it that is free", s.confine((0, 1000, 2560, 2000), (0, 0, 2560, 1440)), (0, 1000, 2560, 1440))
same("a place that is all on the panel: the zone", s.confine((0, 1500, 100, 1600), (0, 0, 2560, 1440)), (0, 0, 2560, 1440))


def at(x, y):
    return (y & 0xFFFF) << 16 | (x & 0xFFFF)


def finger(ident, flags=0):
    return flags << 16 | ident


same("a finger down in the middle", s.touch_of(s.WM_POINTERDOWN, finger(7, 6), at(1280, 1800), EDGE), {"t": "down", "id": 7, "x": 0.5, "y": 0.5})
same("it moves", s.touch_of(s.WM_POINTERUPDATE, finger(7, s.IN_CONTACT), at(2560, 1440), EDGE), {"t": "move", "id": 7, "x": 1.0, "y": 0.0})
same("one that only hovers says nothing", s.touch_of(s.WM_POINTERUPDATE, finger(7), at(1280, 1800), EDGE), None)
same("it goes up", s.touch_of(s.WM_POINTERUP, finger(7), at(0, 2160), EDGE), {"t": "up", "id": 7, "x": 0.0, "y": 1.0})
same("Windows takes it away", s.touch_of(s.WM_POINTERCAPTURECHANGED, finger(7), 0, EDGE), {"t": "cancel", "id": 7})
same("on a screen at the left", s.touch_of(s.WM_POINTERDOWN, finger(2), at(-960, 540), (-1920, 0, 0, 1080)), {"t": "down", "id": 2, "x": 0.5, "y": 0.5})
same("the mouse tells its place on the window", s.touch_of(s.WM_LBUTTONDOWN, 1, at(640, 360), EDGE), {"t": "down", "id": 0, "x": 0.25, "y": 0.5})
same("... a second click is another press", s.touch_of(s.WM_LBUTTONDBLCLK, 1, at(640, 360), EDGE)["t"], "down")
same("... dragged out of it, at the edge", s.touch_of(s.WM_MOUSEMOVE, 1, at(-50, 900), EDGE), {"t": "move", "id": 0, "x": 0.0, "y": 1.0})
same("a finger is never taken for the mouse", s.touch_of(s.WM_POINTERDOWN, finger(0), at(0, 1440), EDGE)["id"], 1)
spot = 1800 << 16 | 1280  # of the desktop: the middle of the bar
same("the wheel, and where the mouse is", s.touch_of(s.WM_MOUSEWHEEL, (120 & 0xFFFF) << 16, spot, EDGE), {"t": "wheel", "by": -120, "x": 0.5, "y": 0.5})
same("the wheel, the other way", s.touch_of(s.WM_MOUSEWHEEL, (-120 & 0xFFFF) << 16, spot, EDGE), {"t": "wheel", "by": 120, "x": 0.5, "y": 0.5})
same("anything else", s.touch_of(0x0F, 0, 0, EDGE), None)

chrome = s.browser_command(r"C:\x\chrome.exe", "http://127.0.0.1:8765/screen/abc", EDGE, r"C:\tmp\profile")
same("the browser: which, how and what", chrome[:4], [r"C:\x\chrome.exe", "--kiosk", "http://127.0.0.1:8765/screen/abc", r"--user-data-dir=C:\tmp\profile"])
same("... and it brings none of what it downloads for itself, up to 41 MB each time",
     [one for one in chrome if one.startswith("--disable-features=") or one == "--disable-component-update"],
     ["--disable-component-update", "--disable-features=CalculateNativeWinOcclusion,Translate,OptimizationHints"])
same("... on that screen, whole", chrome[-2:], ["--window-position=0,1440", "--window-size=2560,720"])
same("Edge has words of its own", s.browser_command(r"C:\x\msedge.exe", "a", EDGE, "p")[-2:], ["--edge-kiosk-type=fullscreen", "--kiosk-idle-timeout-minutes=0"])

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
