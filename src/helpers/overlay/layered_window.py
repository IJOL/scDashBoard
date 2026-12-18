"""Native Win32 layered window for the in-game overlay.

Per-pixel alpha via UpdateLayeredWindow (ULW_ALPHA), always on top,
click-through (WS_EX_TRANSPARENT), never takes focus (WS_EX_NOACTIVATE)
and no taskbar entry (WS_EX_TOOLWINDOW). The window's pixels live in a
32-bit top-down DIB section whose memory is exposed as a flat buffer
(`bits`, row-major BGRA, `stride` bytes per row), so a canvas can draw
straight into the window's memory with no intermediate copy.

Windows-only. Every method must run on the thread that created the
window (in this app, the wx main thread).
"""

import ctypes
from ctypes import wintypes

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

    def __init__(self, x: int, y: int, width: int, height: int, title: str = "scDashBoard overlay"):
        instance = kernel32.GetModuleHandleW(None)
        if not LayeredWindow._registered:
            LayeredWindow._proc = WNDPROC(
                lambda hw, m, wp, lp: user32.DefWindowProcW(hw, m, wp, lp)
            )
            wc = _WNDCLASSEXW(
                cbSize=ctypes.sizeof(_WNDCLASSEXW),
                lpfnWndProc=LayeredWindow._proc,
                hInstance=instance,
                lpszClassName=CLASS_NAME,
            )
            user32.RegisterClassExW(ctypes.byref(wc))
            LayeredWindow._registered = True

        self.x, self.y = x, y
        self.width, self.height = width, height
        self.stride = width * 4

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
        bmi = _BITMAPINFOHEADER(
            biSize=ctypes.sizeof(_BITMAPINFOHEADER),
            biWidth=width, biHeight=-height,  # negative: top-down
            biPlanes=1, biBitCount=32,
        )
        ptr = ctypes.c_void_p()
        self._bmp = gdi32.CreateDIBSection(self._dc, ctypes.byref(bmi), 0, ctypes.byref(ptr), None, 0)
        if not self._bmp or not ptr.value:
            raise OSError("could not create the overlay DIB section")
        # Keep the original bitmap so destroy() can deselect it before
        # deleting ours (DeleteObject fails while the bitmap is selected).
        self._orig_bmp = gdi32.SelectObject(self._dc, self._bmp)

        # Flat view of the DIB memory; CreateDIBSection zeroes it for us,
        # but be explicit: the canvas clears every frame anyway.
        self.bits = (ctypes.c_ubyte * (width * height * 4)).from_address(ptr.value)
        self.data = ctypes.cast(self.bits, ctypes.c_void_p)

        self._screen_point = wintypes.POINT(x, y)
        self._size = wintypes.SIZE(width, height)
        self._source_point = wintypes.POINT(0, 0)
        self._blend = _BLENDFUNCTION(0, 0, 255, AC_SRC_ALPHA)

    def show(self):
        self.present()
        user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)

    def hide(self):
        user32.ShowWindow(self.hwnd, SW_HIDE)

    def present(self, height: int | None = None):
        """Show the current pixels; `height` limits the window to the part of the bitmap in use."""
        self._size.cy = min(self.height, height) if height else self.height
        gdi32.GdiFlush()
        return user32.UpdateLayeredWindow(
            self.hwnd, self._screen_dc,
            ctypes.byref(self._screen_point), ctypes.byref(self._size),
            self._dc, ctypes.byref(self._source_point),
            0, ctypes.byref(self._blend), ULW_ALPHA,
        )

    def destroy(self):
        if self._dc:
            if self._orig_bmp:
                gdi32.SelectObject(self._dc, self._orig_bmp)
            gdi32.DeleteObject(self._bmp)
            gdi32.DeleteDC(self._dc)
            self._dc = None
        if self._screen_dc:
            user32.ReleaseDC(None, self._screen_dc)
            self._screen_dc = None
        if self.hwnd:
            user32.DestroyWindow(self.hwnd)
            self.hwnd = None