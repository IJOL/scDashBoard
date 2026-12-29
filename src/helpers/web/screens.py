"""What the panel on a touch screen of this PC decides, with no Windows in it (after gutiforall's
ventana_edge.py): which screen, where the pointer may go, and what a message of Windows says of a
finger. A rectangle is (left, top, right, bottom), in real pixels.
"""

import ctypes

BAR = 2.9  # a touch bar is so many times as wide as high: a Xeneon Edge is 2560 x 720

WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_LBUTTONDBLCLK, WM_MOUSEWHEEL = 0x200, 0x201, 0x202, 0x203, 0x20A
WM_POINTERUPDATE, WM_POINTERDOWN, WM_POINTERUP, WM_POINTERCAPTURECHANGED = 0x245, 0x246, 0x247, 0x24C
IN_CONTACT = 0x4   # of a WM_POINTERUPDATE: the finger is on the glass
MOUSE = 0          # the mouse, among the fingers: Windows gives none of them this number


def name_of(rect) -> str:
    left, top, right, bottom = rect
    return f"{right - left}x{bottom - top} at {left},{top}"


def looks_like_a_bar(rect) -> bool:
    left, top, right, bottom = rect
    return bottom > top and (right - left) / (bottom - top) >= BAR


def find_touch(screens, touch):
    """The screen for the panel when nobody has chosen one, or None. `touch` are those that Windows
    knows to be touched. Never the main one, where the game is: a laptop's own screen may be a
    touch one, and Windows gives it the touches of a monitor that it has not been taught about.
    Then a bar is taken for one, by its shape."""
    others = [screen for screen in screens if screen[:2] != (0, 0)]
    touched = [screen for screen in others if screen in touch]
    bars = [screen for screen in others if looks_like_a_bar(screen)]
    return next(iter([s for s in touched if s in bars] + touched + bars), None)


def meet(a, b):
    both = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    return both if both[2] > both[0] and both[3] > both[1] else None


def _area(rect) -> int:
    return (rect[2] - rect[0]) * (rect[3] - rect[1]) if rect else 0


def free_zone(screens, panel):
    """Where the pointer may go so as not to enter the panel's screen, or None when there is no
    other. Windows can only shut it in one rectangle: of the four sides of the panel, the one that
    has the most of the main screen, and then of the rest."""
    others = [screen for screen in screens if screen != panel]
    if not others:
        return None
    left, top = min(s[0] for s in screens), min(s[1] for s in screens)
    right, bottom = max(s[2] for s in screens), max(s[3] for s in screens)
    sides = [side for side in ((left, top, right, panel[1]), (left, panel[3], right, bottom), (left, top, panel[0], bottom), (panel[2], top, right, bottom))
             if side[2] > side[0] and side[3] > side[1]]
    main = next((s for s in others if s[:2] == (0, 0)), max(others, key=_area))
    best = max(sides, key=lambda side: (_area(meet(side, main)), sum(_area(meet(side, s)) for s in others)), default=None)
    return best if best and meet(best, main) else None


def confine(now, zone):
    """The rectangle for the pointer, which has `now`: when a game holds it in a smaller place
    that is inside the zone, it stays there."""
    return meet(now, zone) or zone


def _xy(lparam):
    return ctypes.c_short(lparam & 0xFFFF).value, ctypes.c_short((lparam >> 16) & 0xFFFF).value


def touch_of(message, wparam, lparam, rect):
    """What a message of the window over the page says, for the page: where, from 0 to 1. A finger
    tells its place on the desktop and the mouse on the window. None when it is nothing for it."""
    width, height = rect[2] - rect[0], rect[3] - rect[1]

    def at(kind, ident, x, y):
        return {"t": kind, "id": ident, "x": round(min(1.0, max(0.0, x / width)), 5), "y": round(min(1.0, max(0.0, y / height)), 5)}
    if message in (WM_POINTERDOWN, WM_POINTERUP, WM_POINTERUPDATE):
        if message == WM_POINTERUPDATE and not (wparam >> 16) & IN_CONTACT:
            return None
        x, y = _xy(lparam)
        kind = {WM_POINTERDOWN: "down", WM_POINTERUP: "up", WM_POINTERUPDATE: "move"}[message]
        return at(kind, (wparam & 0xFFFF) or 1, x - rect[0], y - rect[1])
    if message == WM_POINTERCAPTURECHANGED:
        return {"t": "cancel", "id": (wparam & 0xFFFF) or 1}
    if message in (WM_LBUTTONDOWN, WM_LBUTTONDBLCLK, WM_LBUTTONUP, WM_MOUSEMOVE):
        kind = {WM_LBUTTONUP: "up", WM_MOUSEMOVE: "move"}.get(message, "down")
        return at(kind, MOUSE, *_xy(lparam))
    if message == WM_MOUSEWHEEL:
        x, y = _xy(lparam)  # of the desktop, as a finger's
        return {"t": "wheel", "by": -ctypes.c_short((wparam >> 16) & 0xFFFF).value, "x": round((x - rect[0]) / width, 5), "y": round((y - rect[1]) / height, 5)}
    return None


def browser_command(exe, address, rect, profile) -> list:
    """How the page is opened over the whole of that screen, in a browser of its own: another
    profile, so that the player's own windows are never mistaken for it nor closed with it."""
    left, top, right, bottom = rect
    command = [str(exe), "--kiosk", address, f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
               "--disable-background-networking", "--disable-sync", "--disable-translate", "--disable-pinch", "--overscroll-history-navigation=0",
               # What it downloads for itself, of no use to our page: Edge's components (24 MB), and with
               # OptimizationHints, below, Chrome's models (41 MB). Measured on 2026-12-29.
               "--disable-component-update",
               # our window is over it: it must go on drawing all the same
               "--disable-backgrounding-occluded-windows", "--disable-features=CalculateNativeWinOcclusion,Translate,OptimizationHints",
               f"--window-position={left},{top}", f"--window-size={right - left},{bottom - top}"]
    if str(exe).lower().endswith("msedge.exe"):
        command += ["--edge-kiosk-type=fullscreen", "--kiosk-idle-timeout-minutes=0"]
    return command
