"""Grabbing the overlay: Alt+Shift held with the cursor over it, then drag.

2026-12-19 (user): move the overlay with the mouse while a key combination
is held over it. The overlay polls the key state and the cursor on its
redraw tick; nothing is hooked globally. The functions here are the pure
decisions; Win32Input does the live reads.
"""

import ctypes
from ctypes import wintypes

VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
VK_SHIFT = 0x10
VK_LMENU = 0xA4  # the left Alt: the right one brings a Ctrl with it on many keyboards
SM_SWAPBUTTON = 23
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79
MONITOR_DEFAULTTONEAREST = 2

# The hand moves a little in a click: from here on it is a drag, as Windows has it (SM_CXDRAG).
DRAG_PX = 4

# With Alt+Shift, what opens the line to write to the group (`overlay.chat_key`; anything else
# is off), what stops the orders of a group (`overlay.orders_key`) and what opens the map
# (`overlay.map_key`). With the keys of before the game did nothing
# with them (2026-12-25); what it does with Alt+Shift is to be seen.
CHAT_KEYS = {"home": 0x24, "end": 0x23, "insert": 0x2D, "delete": 0x2E, "pageup": 0x21, "pagedown": 0x22}
KEY_WORDS = {"home": "Home", "end": "End", "insert": "Insert", "delete": "Delete", "pageup": "Page Up", "pagedown": "Page Down"}


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def orders_key(config) -> str:
    """The one of CHAT_KEYS that stops the orders, "" when it is off. Nor is there one when it
    is the chat's too: SETTINGS does not let it, but the chat may have had END from before."""
    key, chat = (str(config.get(name, default)).lower() for name, default in (("overlay.orders_key", "delete"), ("overlay.chat_key", "insert")))
    return key if key in CHAT_KEYS and key != chat else ""


def map_key(config) -> str:
    """The one of CHAT_KEYS that opens the map, "" when it is off, or another thing's too."""
    key, chat = (str(config.get(name, default)).lower() for name, default in (("overlay.map_key", "pagedown"), ("overlay.chat_key", "insert")))
    return key if key in CHAT_KEYS and key not in (chat, orders_key(config)) else ""


def combination(key) -> str:
    """One of CHAT_KEYS in words, with what goes with it: "Alt+Shift+Delete"; "" when it is off."""
    word = KEY_WORDS.get(str(key).lower())
    return f"Alt+Shift+{word}" if word else ""


def hit(rect, x, y) -> bool:
    """Whether (x, y) is inside rect = (x, y, w, h), right and bottom edges excluded."""
    rx, ry, rw, rh = rect
    return rx <= x < rx + rw and ry <= y < ry + rh


def wants_grab(alt: bool, shift: bool, cursor, rect, dragging: bool) -> bool:
    """Grab mode: Alt and Shift held with the cursor over the window; a drag in
    progress keeps it until the mouse button is released."""
    if dragging:
        return True
    return bool(alt and shift) and hit(rect, *cursor)


def is_drag(pressed_at, cursor) -> bool:
    """Whether the mouse has gone from where it was pressed further than in a click."""
    return max(abs(cursor[0] - pressed_at[0]), abs(cursor[1] - pressed_at[1])) >= DRAG_PX


def clamp_position(x: int, y: int, size, bounds):
    """(x, y) moved so a window of `size` stays inside `bounds` (the virtual screen)."""
    width, height = size
    bx, by, bw, bh = bounds
    x = max(bx, min(x, bx + bw - width))
    y = max(by, min(y, by + bh - height))
    return x, y


def drag_position(cursor, offset, size, bounds):
    """The window's top-left while dragging: the cursor minus the grab offset,
    kept on the virtual screen."""
    return clamp_position(cursor[0] - offset[0], cursor[1] - offset[1], size, bounds)


class Win32Input:
    """The live reads: the modifier keys, the cursor, the monitors and the virtual screen."""

    def __init__(self):
        user32 = ctypes.windll.user32
        user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        user32.GetAsyncKeyState.restype = ctypes.c_short
        user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        user32.GetCursorPos.restype = wintypes.BOOL
        user32.GetSystemMetrics.argtypes = [ctypes.c_int]
        user32.GetSystemMetrics.restype = ctypes.c_int
        user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
        user32.MonitorFromPoint.restype = wintypes.HANDLE
        user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MONITORINFO)]
        user32.GetMonitorInfoW.restype = wintypes.BOOL
        self._user32 = user32

    def keys(self):
        """(the left Alt, Shift) held right now."""
        state = self._user32.GetAsyncKeyState
        return bool(state(VK_LMENU) & 0x8000), bool(state(VK_SHIFT) & 0x8000)

    def button(self) -> bool:
        """Whether the primary mouse button is held. GetAsyncKeyState reads the
        physical buttons, so with the buttons swapped the primary one is the
        physical right button."""
        swapped = self._user32.GetSystemMetrics(SM_SWAPBUTTON)
        return bool(self._user32.GetAsyncKeyState(VK_RBUTTON if swapped else VK_LBUTTON) & 0x8000)

    def key(self, vk) -> bool:
        """Whether that key is down, or has been since it was last looked at: a quick
        press between two looks counts."""
        return bool(self._user32.GetAsyncKeyState(vk) & 0x8001)

    def cursor(self):
        point = wintypes.POINT()
        self._user32.GetCursorPos(ctypes.byref(point))
        return point.x, point.y

    def monitor(self, point):
        """(x, y, w, h) of the monitor that has `point`, or of the nearest one."""
        found = self._user32.MonitorFromPoint(wintypes.POINT(*map(int, point)), MONITOR_DEFAULTTONEAREST)
        info = _MONITORINFO(cbSize=ctypes.sizeof(_MONITORINFO))
        if not self._user32.GetMonitorInfoW(found, ctypes.byref(info)):
            return self.bounds()
        area = info.rcMonitor
        return area.left, area.top, area.right - area.left, area.bottom - area.top

    def bounds(self):
        metric = self._user32.GetSystemMetrics
        return (metric(SM_XVIRTUALSCREEN), metric(SM_YVIRTUALSCREEN),
                metric(SM_CXVIRTUALSCREEN), metric(SM_CYVIRTUALSCREEN))
