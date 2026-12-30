"""Windows, for the panel on a touch screen of this PC (after gutiforall's ventana_edge.py): the
screens, the browser's window, the pointer, and the window that goes over the page. Nothing here
decides anything: screens.py and touch_screen.py do, and their tests put another Desktop in its place.

`cover` runs on one thread, which has the window and its messages until it ends.
"""

import ctypes
import logging
import os
import subprocess
from ctypes import wintypes
from pathlib import Path

from ..services.atlas_keeper import launch

log = logging.getLogger(__name__)

WS_POPUP = 0x80000000
WS_EX_NOACTIVATE, WS_EX_TOPMOST, WS_EX_TOOLWINDOW, WS_EX_LAYERED = 0x08000000, 0x8, 0x80, 0x80000
GWL_EXSTYLE, LWA_ALPHA, HWND_TOPMOST = -20, 2, -1
SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x10, 0x40
WM_DESTROY, WM_CLOSE, WM_SETCURSOR, WM_MOUSEACTIVATE, WM_TIMER, WM_POINTERACTIVATE = 0x2, 0x10, 0x20, 0x21, 0x113, 0x24B
MOUSE_MESSAGES, POINTER_MESSAGES = range(0x200, 0x20F), range(0x245, 0x24A)  # WM_MOUSEMOVE to WM_MOUSEHWHEEL; WM_POINTERUPDATE to WM_POINTERENTER
MA_NOACTIVATE = 3
IDC_ARROW = 32512
VK_B = 0x42
CLASS = "scDashBoardTouch"
TICK_MS = 50
DEVICE_TOUCH = 3  # POINTER_DEVICE_TYPE_TOUCH: neither a pen nor a touch pad
GAME_TITLE = "star citizen"
BROWSERS = (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe")

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
ENUM_MONITORS = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
ENUM_WINDOWS = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


class _WndClass(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HANDLE), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HANDLE),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]


class _PointerDevice(ctypes.Structure):
    _fields_ = [("displayOrientation", wintypes.DWORD), ("device", wintypes.HANDLE), ("pointerDeviceType", ctypes.c_int), ("monitor", wintypes.HMONITOR),
                ("startingCursorId", wintypes.ULONG), ("maxActiveContacts", wintypes.USHORT), ("productString", wintypes.WCHAR * 520)]


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


class _Guid(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]


def _user32():
    """A user32 of our own: argtypes set on the shared one would reach every module."""
    H, U, I, W, L = wintypes.HWND, wintypes.UINT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM
    B, R = wintypes.BOOL, ctypes.POINTER(wintypes.RECT)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    for name, result, args in (
            ("EnumDisplayMonitors", B, [wintypes.HDC, R, ENUM_MONITORS, L]), ("EnumWindows", B, [ENUM_WINDOWS, L]), ("IsWindowVisible", B, [H]), ("IsWindow", B, [H]),
            ("GetWindowThreadProcessId", wintypes.DWORD, [H, ctypes.POINTER(wintypes.DWORD)]), ("GetClassNameW", I, [H, wintypes.LPWSTR, I]),
            ("GetWindowTextW", I, [H, wintypes.LPWSTR, I]), ("GetWindowRect", B, [H, R]), ("ShowCursor", I, [B]), ("SetCursor", wintypes.HANDLE, [wintypes.HANDLE]),
            ("GetForegroundWindow", H, []), ("AttachThreadInput", B, [wintypes.DWORD, wintypes.DWORD, B]), ("SetForegroundWindow", B, [H]), ("GetWindowLongPtrW", ctypes.c_ssize_t, [H, I]),
            ("SetWindowLongPtrW", ctypes.c_ssize_t, [H, I, ctypes.c_ssize_t]), ("SetWindowPos", B, [H, H, I, I, I, I, U]), ("PostMessageW", B, [H, U, W, L]),
            ("WindowFromPoint", H, [wintypes.POINT]), ("ClipCursor", B, [R]), ("GetClipCursor", B, [R]), ("DefWindowProcW", LRESULT, [H, U, W, L]),
            ("CreateWindowExW", H, [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, I, I, I, I, H, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]),
            ("SetLayeredWindowAttributes", B, [H, wintypes.COLORREF, ctypes.c_ubyte, wintypes.DWORD]), ("SetTimer", ctypes.c_size_t, [H, ctypes.c_size_t, U, ctypes.c_void_p]),
            ("DestroyWindow", B, [H]), ("PostQuitMessage", None, [I]), ("GetMessageW", I, [ctypes.POINTER(wintypes.MSG), H, U, U]),
            ("DispatchMessageW", LRESULT, [ctypes.POINTER(wintypes.MSG)]), ("LoadCursorW", wintypes.HANDLE, [wintypes.HINSTANCE, ctypes.c_void_p]),
            ("RegisterClassW", wintypes.ATOM, [ctypes.POINTER(_WndClass)]), ("UnregisterClassW", B, [wintypes.LPCWSTR, wintypes.HINSTANCE]),
            ("SetCapture", H, [H]), ("ReleaseCapture", B, []), ("GetAsyncKeyState", ctypes.c_short, [I]),
            ("GetPointerDevices", B, [ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(_PointerDevice)]), ("GetMonitorInfoW", B, [wintypes.HMONITOR, ctypes.POINTER(_MonitorInfo)])):
        function = getattr(user32, name)
        function.restype, function.argtypes = result, args
    return user32


def _rect(rect):
    return rect.left, rect.top, rect.right, rect.bottom


class Desktop:
    def __init__(self):
        self._user32 = _user32()
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel32.GetModuleHandleW.restype, self._kernel32.GetModuleHandleW.argtypes = wintypes.HMODULE, [wintypes.LPCWSTR]
        self._over = None  # the window over the page, while there is one

    # -- the screens and the browser --------------------------------------------------

    def screens(self) -> list:
        found = []

        def each(_monitor, _dc, rect, _data):
            found.append(_rect(rect.contents))
            return True
        self._user32.EnumDisplayMonitors(None, None, ENUM_MONITORS(each), 0)
        return found

    def touch_screens(self) -> list:
        """The screens that Windows gives the touches of a touch device to."""
        count = ctypes.c_uint32()
        if not self._user32.GetPointerDevices(ctypes.byref(count), None) or not count.value:
            return []
        devices = (_PointerDevice * count.value)()
        if not self._user32.GetPointerDevices(ctypes.byref(count), devices):
            return []  # one was plugged in between the two: the next look has it
        found = []
        for device in devices[:count.value]:
            info = _MonitorInfo(cbSize=ctypes.sizeof(_MonitorInfo))
            if device.pointerDeviceType == DEVICE_TOUCH and device.monitor and self._user32.GetMonitorInfoW(device.monitor, ctypes.byref(info)):
                found.append(_rect(info.rcMonitor))
        return found

    @staticmethod
    def browser():
        """Chrome's exe, or Edge's, or None."""
        for tail in BROWSERS:
            for place in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData"):
                exe = Path(os.environ.get(place) or "C:\\nowhere", tail)
                if exe.is_file():
                    return exe
        return None

    @staticmethod
    def start(command):
        """(the process, its job): Windows ends the browser when the app is gone, however it goes."""
        return launch(command, subprocess.Popen, flags=0)

    @staticmethod
    def end(process, job):
        if process is not None and process.poll() is None:
            process.terminate()
        if job:
            ctypes.WinDLL("kernel32").CloseHandle(wintypes.HANDLE(job))

    def window_of(self, pid):
        """The browser's own window, or None until there is one."""
        found = []

        def each(window, _data):
            owner, name = wintypes.DWORD(), ctypes.create_unicode_buffer(64)
            self._user32.GetWindowThreadProcessId(window, ctypes.byref(owner))
            if owner.value == pid and self._user32.IsWindowVisible(window):
                self._user32.GetClassNameW(window, name, 64)
                if name.value.startswith("Chrome_WidgetWin"):
                    found.append(window)
            return True
        self._user32.EnumWindows(ENUM_WINDOWS(each), 0)
        return found[0] if found else None

    # -- the focus and the pointer ------------------------------------------------------

    def in_front(self):
        return self._user32.GetForegroundWindow()

    def give_front(self, *windows):
        """The focus to the first of them that is still there. Windows refuses it to a program that is
        not in front, and what is in front now is the browser: joined for an instant to its input it
        is given, as the overlay's chat does it."""
        now, window = self._user32.GetForegroundWindow(), next((one for one in windows if one and self._user32.IsWindow(one)), None)
        if window is None or window == now or self._user32.SetForegroundWindow(window):
            return
        ours, theirs = self._kernel32.GetCurrentThreadId(), self._user32.GetWindowThreadProcessId(now, None) if now else 0
        joined = theirs and theirs != ours and self._user32.AttachThreadInput(ours, theirs, True)
        try:
            self._user32.SetForegroundWindow(window)
        finally:
            if joined:
                self._user32.AttachThreadInput(ours, theirs, False)

    def _is_game(self, window) -> bool:
        """By its title: a browser's window has more in it, and is another thing."""
        title = ctypes.create_unicode_buffer(64)
        return bool(self._user32.GetWindowTextW(window, title, 64)) and title.value.strip().lower() == GAME_TITLE

    def game_window(self):
        """The game's window, in front or not, or None."""
        found = []

        def each(window, _data):
            if self._user32.IsWindowVisible(window) and self._is_game(window):
                found.append(window)
            return True
        self._user32.EnumWindows(ENUM_WINDOWS(each), 0)
        return found[0] if found else None

    def game_place(self):
        """The rectangle of the game's window while it is in front, or None. Nothing of the game itself is opened."""
        window, rect = self._user32.GetForegroundWindow(), wintypes.RECT()
        if not window or not self._is_game(window):
            return None
        return _rect(rect) if self._user32.GetWindowRect(window, ctypes.byref(rect)) else None

    def pointer_place(self):
        rect = wintypes.RECT()
        self._user32.GetClipCursor(ctypes.byref(rect))
        return _rect(rect)

    def shut_pointer(self, rect):
        """Keep the pointer in that rectangle; None lets it go."""
        self._user32.ClipCursor(ctypes.byref(wintypes.RECT(*rect)) if rect else None)

    def lock_keys(self) -> bool:
        """Alt+Shift+B down now. It is looked at, for the game lets no other program's hotkey through."""
        return all(self._user32.GetAsyncKeyState(key) & 0x8000 for key in (0xA4, 0x10, VK_B))

    # -- the page's window and ours over it ---------------------------------------------

    def settle(self, window, rect):
        """The browser over the whole screen, always on top, that is never activated."""
        style = self._user32.GetWindowLongPtrW(window, GWL_EXSTYLE)
        self._user32.SetWindowLongPtrW(window, GWL_EXSTYLE, style | WS_EX_NOACTIVATE)
        self._raise(window, rect)
        self._tell_full_screen(window)

    def _raise(self, window, rect):
        left, top, right, bottom = rect
        self._user32.SetWindowPos(window, wintypes.HWND(HWND_TOPMOST), left, top, right - left, bottom - top, SWP_NOACTIVATE | SWP_SHOWWINDOW)

    @staticmethod
    def _tell_full_screen(window):
        """Say to Windows that it takes the whole screen, so that its taskbar goes under."""
        try:
            ole = ctypes.OleDLL("ole32")
            ole.CoInitialize(None)
            kind, wanted, made = _Guid(), _Guid(), ctypes.c_void_p()
            ole.CLSIDFromString(ctypes.c_wchar_p("{56FDF344-FD6D-11D0-958A-006097C9A090}"), ctypes.byref(kind))
            ole.CLSIDFromString(ctypes.c_wchar_p("{602D4995-B13A-429B-A66E-1935E44F4317}"), ctypes.byref(wanted))
            ole.CoCreateInstance(ctypes.byref(kind), None, 1, ctypes.byref(wanted), ctypes.byref(made))
            table = ctypes.cast(ctypes.cast(made, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
            ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p)(table[3])(made)
            ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, wintypes.HWND, wintypes.BOOL)(table[8])(made, window, True)
            ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])(made)
        except OSError as exc:
            log.info("Windows did not take the panel for a full screen one: %s", type(exc).__name__)

    def cover(self, page, rect, on_message, on_tick):
        """Put our window over the page and stay until it is closed: `uncover`, or `on_tick` that
        gives False, which is asked every TICK_MS. `on_message(message, wparam, lparam)` gives True
        for what it takes.

        The arrow: after a touch the pointer is that of the last window touched, which is ours. The game
        reads the mouse by itself and Windows is not told that it is over the game again: it went on
        drawing our arrow there until one left the game and came back (seen in the game on a Xeneon
        Edge, 2026-12-28). So with a finger our window has no arrow, and only a real mouse brings it."""
        user32, instance = self._user32, self._kernel32.GetModuleHandleW(None)
        middle = (rect[0] + rect[2]) // 2
        points = [wintypes.POINT(middle, y) for y in (rect[1] + 4, (rect[1] + rect[3]) // 2, rect[3] - 6)]

        arrow, shown, before = user32.LoadCursorW(None, ctypes.c_void_p(IDC_ARROW)), [True], [None]

        def show_arrow(on):
            if on != shown[0]:
                shown[0] = on
                user32.ShowCursor(on)  # a count of this thread's own, and not the game's
            user32.SetCursor(arrow if on else None)

        def procedure(window, message, wparam, lparam):
            try:
                if message == WM_SETCURSOR:
                    show_arrow(shown[0])
                    return 1
                if message in MOUSE_MESSAGES or message in POINTER_MESSAGES:
                    show_arrow(message in MOUSE_MESSAGES)
                if message == WM_TIMER:
                    front = user32.GetForegroundWindow()
                    if front == page and before[0]:
                        user32.SetForegroundWindow(before[0])  # the browser is never left in front
                    elif front and front not in (page, window):
                        before[0] = front
                    if not user32.IsWindow(page) or on_tick() is False:
                        user32.DestroyWindow(window)
                    elif any(user32.WindowFromPoint(point) != window for point in points):  # the taskbar, or another program
                        self._raise(page, rect)
                        self._raise(window, rect)
                    return 0
                if message in (WM_MOUSEACTIVATE, WM_POINTERACTIVATE):
                    return MA_NOACTIVATE  # the touch, and not the focus
                if message == WM_DESTROY:
                    user32.PostQuitMessage(0)
                    return 0
                if on_message(message, wparam, lparam):
                    return 0
            except Exception:
                log.exception("the window over the web panel failed on message %#x", message)
            return user32.DefWindowProcW(window, message, wparam, lparam)
        keep = WNDPROC(procedure)  # Windows holds only its address
        kind = _WndClass(lpfnWndProc=keep, hInstance=instance, lpszClassName=CLASS)
        if not user32.RegisterClassW(ctypes.byref(kind)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            left, top, right, bottom = rect
            window = user32.CreateWindowExW(WS_EX_NOACTIVATE | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_LAYERED, CLASS, "scDashBoard touch", WS_POPUP,
                                            left, top, right - left, bottom - top, None, None, instance, None)
            if not window:
                raise ctypes.WinError(ctypes.get_last_error())
            user32.SetLayeredWindowAttributes(window, 0, 1, LWA_ALPHA)  # 1 of 255: nobody sees it, and it has the touches
            self._raise(window, rect)
            show_arrow(False)
            user32.SetTimer(window, 1, TICK_MS, None)
            self._over = window
            message = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                user32.DispatchMessageW(ctypes.byref(message))
        finally:
            self._over = None
            show_arrow(True)
            user32.UnregisterClassW(CLASS, instance)

    def uncover(self):
        window = self._over
        if window:
            self._user32.PostMessageW(window, WM_CLOSE, 0, 0)

    def capture(self, on):
        """The mouse goes on telling us of a press that leaves the window."""
        if on and self._over:
            self._user32.SetCapture(self._over)
        else:
            self._user32.ReleaseCapture()
