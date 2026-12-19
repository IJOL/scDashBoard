"""One scDashBoard per Windows session: a named mutex, as in SCLogAnalyzer.

Two copies would run two telemetry clients and two overlays on top of each
other. gui.main takes the mutex after the updater copy and --self-test,
which must never take it: the updater runs while the old app is still
closing. The handle stays open until the process exits and Windows closes
it then, so the restart after an update finds the mutex free.
"""

import ctypes
import logging
from ctypes import wintypes

log = logging.getLogger(__name__)

MUTEX_NAME = "Global\\scDashBoard_SingleInstance_Mutex"
ERROR_ACCESS_DENIED = 5
ERROR_ALREADY_EXISTS = 183

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.CreateMutexW.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.CloseHandle.restype = wintypes.BOOL

_held = []  # the handles this process holds, open until it exits


def acquire(name: str = MUTEX_NAME) -> bool:
    """True when this process may run: it now holds the named mutex.

    False when another instance holds it. When the mutex cannot be created
    for any other reason the app runs unguarded rather than not at all.
    """
    ctypes.set_last_error(0)
    handle = _kernel32.CreateMutexW(None, False, name)
    error = ctypes.get_last_error()
    if not handle:
        if error == ERROR_ACCESS_DENIED:
            # The mutex exists but belongs to an instance this process may
            # not open, e.g. one started as administrator.
            return False
        log.warning("could not create the single-instance mutex (error %d); running unguarded", error)
        return True
    if error == ERROR_ALREADY_EXISTS:
        _kernel32.CloseHandle(handle)  # do not keep the other instance's mutex alive
        return False
    _held.append(handle)
    return True


def release_all() -> None:
    """Close the handles this process holds (tests; the app simply exits)."""
    while _held:
        _kernel32.CloseHandle(_held.pop())
