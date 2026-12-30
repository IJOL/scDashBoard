"""Native Win32 layered window for the in-game overlay.

Per-pixel alpha via UpdateLayeredWindow (ULW_ALPHA), always on top,
click-through (WS_EX_TRANSPARENT), never takes focus (WS_EX_NOACTIVATE)
and no taskbar entry (WS_EX_TOOLWINDOW). The window's pixels live in a
32-bit top-down DIB section whose memory is exposed as a flat buffer
(`bits`, row-major BGRA, `stride` bytes per row), so a canvas can draw
straight into the window's memory with no intermediate copy.

Windows-only. Every method must run on the thread that created the
window (in this app, the wx main thread).

2026-12-19 (user): the overlay can be grabbed with Alt+Shift and dragged.
While grabbed the window drops WS_EX_TRANSPARENT so it receives the mouse
(set_click_through), still WS_EX_NOACTIVATE so it never takes focus; the
window procedure hands mouse messages to `on_mouse(kind, x, y)`.
"""

import ctypes
import logging
from ctypes import wintypes

log = logging.getLogger(__name__)

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32

WS_POPUP = 0x80000000
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008
ULW_ALPHA = 2
AC_SRC_ALPHA = 1
SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
GWL_EXSTYLE = -20
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
WM_SETCURSOR = 0x0020
WM_MOUSEACTIVATE = 0x0021
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_MOUSEWHEEL = 0x020A
WM_CAPTURECHANGED = 0x0215
MA_NOACTIVATE = 3
HTCLIENT = 1
IDC_SIZEALL = 32646

_MOUSE_KINDS = {WM_LBUTTONDOWN: "down", WM_MOUSEMOVE: "move", WM_LBUTTONUP: "up", WM_CAPTURECHANGED: "lost"}


def decode_wheel(msg: int, wparam: int, lparam: int):
    """("nearer" or "farther", x, y) for the wheel, which tells where it is on the screen and
    not in the window; None for other messages. It comes only when the game lets it through."""
    if msg != WM_MOUSEWHEEL:
        return None
    turned = ctypes.c_short((wparam >> 16) & 0xFFFF).value
    x, y = ctypes.c_short(lparam & 0xFFFF).value, ctypes.c_short((lparam >> 16) & 0xFFFF).value
    return ("nearer" if turned > 0 else "farther"), x, y


def decode_mouse(msg: int, lparam: int):
    """(kind, x, y) for a mouse message, client coordinates signed (a captured
    mouse can be left of or above the window); None for other messages."""
    kind = _MOUSE_KINDS.get(msg)
    if kind is None:
        return None
    if kind == "lost":
        return kind, 0, 0
    x = ctypes.c_short(lparam & 0xFFFF).value
    y = ctypes.c_short((lparam >> 16) & 0xFFFF).value
    return kind, x, y

WNDPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
)

user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
]
user32.GetDC.restype = wintypes.HDC
user32.GetDC.argtypes = [wintypes.HWND]
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
# Without argtypes ctypes converts Python ints to a 32-bit C int, and a
# handle with bit 31 set raises OverflowError on the call.
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.DeleteDC.restype = wintypes.BOOL
gdi32.GdiFlush.argtypes = []
gdi32.GdiFlush.restype = wintypes.BOOL
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.CreateDIBSection.argtypes = [
    wintypes.HDC, wintypes.LPVOID, wintypes.UINT,
    ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD,
]
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.SetWindowPos.restype = wintypes.BOOL
user32.SetCapture.argtypes = [wintypes.HWND]
user32.SetCapture.restype = wintypes.HWND
user32.ReleaseCapture.argtypes = []
user32.ReleaseCapture.restype = wintypes.BOOL
user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
user32.LoadCursorW.restype = wintypes.HANDLE
user32.SetCursor.argtypes = [wintypes.HANDLE]
user32.SetCursor.restype = wintypes.HANDLE


class _BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte),
    ]


user32.UpdateLayeredWindow.argtypes = [
    wintypes.HWND, wintypes.HDC,
    ctypes.POINTER(wintypes.POINT), ctypes.POINTER(wintypes.SIZE),
    wintypes.HDC, ctypes.POINTER(wintypes.POINT),
    wintypes.COLORREF, ctypes.POINTER(_BLENDFUNCTION),
    wintypes.DWORD,
]


class _WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT), ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HANDLE),
        ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HANDLE),
        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HANDLE),
    ]


user32.RegisterClassExW.argtypes = [ctypes.POINTER(_WNDCLASSEXW)]
user32.RegisterClassExW.restype = wintypes.ATOM


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD),
    ]


CLASS_NAME = "SCDashOverlayLayered"


class LayeredWindow:
    """A popup whose pixels, alpha included, come from `self.bits`.

    `bits` is a flat writable buffer of width*height*4 bytes in BGRA
    order (row-major, top-down); `stride` is bytes per row (width*4).
    """

    _registered = False
    _proc = None
    _windows: dict = {}  # hwnd -> LayeredWindow, for the shared window procedure

    def __init__(self, x: int, y: int, width: int, height: int, title: str = "scDashBoard overlay"):
        instance = kernel32.GetModuleHandleW(None)
        if not LayeredWindow._registered:
            LayeredWindow._proc = WNDPROC(_window_proc)
            wc = _WNDCLASSEXW(
                cbSize=ctypes.sizeof(_WNDCLASSEXW),
                lpfnWndProc=LayeredWindow._proc,
                hInstance=instance,
                lpszClassName=CLASS_NAME,
            )
            user32.RegisterClassExW(ctypes.byref(wc))
            LayeredWindow._registered = True

        self.x, self.y = x, y

        ex_style = (
            WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE
            | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
        )
        self.hwnd = user32.CreateWindowExW(
            ex_style, CLASS_NAME, title, WS_POPUP,
            x, y, width, height, None, None, instance, None,
        )
        if not self.hwnd:
            raise OSError("could not create the overlay window")

        self._screen_dc = user32.GetDC(None)
        self._dc = gdi32.CreateCompatibleDC(self._screen_dc)
        # Keep the original bitmap so destroy() can deselect it before
        # deleting ours (DeleteObject fails while the bitmap is selected).
        self._bmp = self._orig_bmp = None
        try:
            self.resize(width, height)
        except OSError:
            # 2026-12-26 (review item 329.3): a constructor whose bitmap Windows
            # refuses destroys the window and the DCs it has made before raising,
            # so a start that could not begin leaves nothing half made behind.
            self.destroy()
            raise

        self._screen_point = wintypes.POINT(x, y)
        self._size = wintypes.SIZE(width, height)
        self._source_point = wintypes.POINT(0, 0)
        self._blend = _BLENDFUNCTION(0, 0, 255, AC_SRC_ALPHA)

        self.on_mouse = None      # callable(kind, x, y): "down", "move", "up", "lost"
        self.grab_cursor = False  # show the move arrows over the window
        LayeredWindow._windows[self.hwnd] = self

    def resize(self, width: int, height: int):
        """Another bitmap for the same window, empty: `bits` and `stride` are new,
        and whoever draws in them must take them again. When Windows refuses it
        raises OSError and the old one stays."""
        bmi = _BITMAPINFOHEADER(
            biSize=ctypes.sizeof(_BITMAPINFOHEADER),
            biWidth=width, biHeight=-height,  # negative: top-down
            biPlanes=1, biBitCount=32,
        )
        ptr = ctypes.c_void_p()
        made = gdi32.CreateDIBSection(self._dc, ctypes.byref(bmi), 0, ctypes.byref(ptr), None, 0)
        if not made or not ptr.value:
            raise OSError(f"could not create the overlay's bitmap of {width} x {height}")
        before = gdi32.SelectObject(self._dc, made)
        if self._bmp is None:
            self._orig_bmp = before
        else:
            gdi32.DeleteObject(self._bmp)
        self._bmp = made
        self.width, self.height, self.stride = width, height, width * 4
        # Flat view of the DIB memory; CreateDIBSection zeroes it for us,
        # but be explicit: the canvas clears every frame anyway.
        self.bits = (ctypes.c_ubyte * (width * height * 4)).from_address(ptr.value)
        self.data = ctypes.cast(self.bits, ctypes.c_void_p)

    def show(self):
        self.present()
        user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)

    def hide(self):
        user32.ShowWindow(self.hwnd, SW_HIDE)

    def present(self, height: int | None = None, width: int | None = None, at=None):
        """Show the current pixels; `height` and `width` limit the window to the
        part of the bitmap in use (its top-left corner). `at` (x, y) moves it in the
        same step, so a panel held by its bottom never shows where it is not."""
        if at is not None:
            self.x, self.y = at
            self._screen_point.x, self._screen_point.y = at
        self._size.cy = min(self.height, height) if height else self.height
        self._size.cx = min(self.width, width) if width else self.width
        return self._update()

    def move(self, x: int, y: int):
        """Move the window's top-left to (x, y) in screen pixels."""
        self.x, self.y = x, y
        self._screen_point.x, self._screen_point.y = x, y
        return self._update()

    def rect(self):
        """(x, y, w, h) of the window as presented."""
        return self._screen_point.x, self._screen_point.y, self._size.cx, self._size.cy

    def set_click_through(self, enabled: bool):
        """Let the mouse pass through (normal) or receive it (grabbed). The
        window never takes focus either way (WS_EX_NOACTIVATE stays)."""
        style = user32.GetWindowLongPtrW(self.hwnd, GWL_EXSTYLE)
        style = style | WS_EX_TRANSPARENT if enabled else style & ~WS_EX_TRANSPARENT
        user32.SetWindowLongPtrW(self.hwnd, GWL_EXSTYLE, style)
        user32.SetWindowPos(self.hwnd, None, 0, 0, 0, 0,
                            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)

    def capture(self, on: bool):
        """Keep the mouse during a drag even when it leaves the window."""
        if on:
            user32.SetCapture(self.hwnd)
        else:
            user32.ReleaseCapture()

    def _update(self):
        gdi32.GdiFlush()
        return user32.UpdateLayeredWindow(
            self.hwnd, self._screen_dc,
            ctypes.byref(self._screen_point), ctypes.byref(self._size),
            self._dc, ctypes.byref(self._source_point),
            0, ctypes.byref(self._blend), ULW_ALPHA,
        )

    def _handle(self, msg, wparam, lparam):
        """This window's share of the window procedure; None means DefWindowProcW."""
        if msg == WM_MOUSEACTIVATE:
            return MA_NOACTIVATE
        if msg == WM_SETCURSOR and self.grab_cursor and (lparam & 0xFFFF) == HTCLIENT:
            user32.SetCursor(user32.LoadCursorW(None, IDC_SIZEALL))
            return 1
        event = decode_mouse(msg, lparam)
        wheel = decode_wheel(msg, wparam, lparam)
        if wheel is not None:
            event = wheel[0], wheel[1] - self._screen_point.x, wheel[2] - self._screen_point.y
        if event is not None and self.on_mouse is not None:
            self.on_mouse(*event)
            return 0
        return None

    def destroy(self):
        LayeredWindow._windows.pop(self.hwnd, None)
        if self._dc:
            if self._orig_bmp:
                gdi32.SelectObject(self._dc, self._orig_bmp)
            if self._bmp:
                gdi32.DeleteObject(self._bmp)
            gdi32.DeleteDC(self._dc)
            self._dc = None
        if self._screen_dc:
            user32.ReleaseDC(None, self._screen_dc)
            self._screen_dc = None
        if self.hwnd:
            user32.DestroyWindow(self.hwnd)
            self.hwnd = None

def _window_proc(hwnd, msg, wparam, lparam):
    """The class's window procedure: each message goes to its window's _handle.
    A failing handler is logged and Windows answers instead, so an exception
    can never break the message loop."""
    window = LayeredWindow._windows.get(hwnd)
    if window is not None:
        try:
            result = window._handle(msg, wparam, lparam)
        except Exception:
            log.exception("overlay window message 0x%04x failed", msg)
            result = None
        if result is not None:
            return result
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
