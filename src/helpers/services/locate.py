"""Asks the game exactly where one is: `/showlocation`, written in its chat (helpers.services.locate).

The user, 2026-12-29: "tener un boton que haga showlocation en el juego". None of the actions that the game
lets other programs press opens its chat, so this writes there as a keyboard does: Enter, the words, Enter.
It does it once for each press of the player's button and at no other time, only in the game's own window,
and never while a key that would change the letters is held. Nor in the press that brings the game to the front: it lost
the Enter one day, the chat did not open, and the letters moved the ship (the user's panel, 2026-12-31). As text that is
no key the chat does not take them (the same day). What the game answers goes to the clipboard,
where helpers.services.point_watcher reads it, as when one types it.
"""

import ctypes
import logging
import threading
import time
from ctypes import wintypes

log = logging.getLogger(__name__)

WORDS = "/showlocation"
EVERY_S = 3.0        # between two
FRONT_S = 1.5        # what the game's window is given to come to the front
RELEASED_S = 1.5     # what the player is given to let go of Shift, Ctrl and Alt
ENTER_S = 0.06       # Enter is held as a finger does it: the game looks at its keys once a frame
OPENS_S = 0.5        # the chat opens
KEY_S = 0.012        # each letter, and after it

NO_GAME = "the game is not open"
NOT_IN_FRONT = "the game's window did not come to the front"
BROUGHT = "the game was not in front: touch it again"
HELD = "let go of the keys, and touch it again"
WAIT = "wait a moment"

INPUT_KEYBOARD, EXTENDED, KEYUP, UNICODE, SCANCODE = 1, 0x1, 0x2, 0x4, 0x8
BAR = 0x35  # of the number pad (an extended key): alike in every layout, and it needs no Shift
VK_RETURN, MODIFIERS = 0x0D, (0x10, 0x11, 0x12, 0x5B, 0x5C)  # Shift, Ctrl, Alt and the two Windows keys
MOVE = (0x24, 0x23)     # Home and End, that the app's own keys have: down, they would move the place where it writes
SHIFTS = ((1, 0x10), (2, 0x11), (4, 0x12))  # of VkKeyScanEx: which bit is which key


class _Key(ctypes.Structure):
    _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]


class _Any(ctypes.Union):
    _fields_ = [("key", _Key), ("size", ctypes.c_byte * 32)]  # a mouse's is the largest


class _Input(ctypes.Structure):
    _fields_ = [("kind", wintypes.DWORD), ("any", _Any)]


class Keyboard:
    """Keys, as Windows takes them from a real one: by their place on it, in the layout of the window that gets them."""

    def __init__(self):
        self._user32 = user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.SendInput.argtypes, user32.SendInput.restype = [wintypes.UINT, ctypes.POINTER(_Input), ctypes.c_int], wintypes.UINT
        user32.GetAsyncKeyState.argtypes, user32.GetAsyncKeyState.restype = [ctypes.c_int], ctypes.c_short
        user32.GetKeyboardLayout.argtypes, user32.GetKeyboardLayout.restype = [wintypes.DWORD], wintypes.HKL
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
        user32.VkKeyScanExW.argtypes, user32.VkKeyScanExW.restype = [wintypes.WCHAR, wintypes.HKL], ctypes.c_short
        user32.MapVirtualKeyExW.argtypes = [wintypes.UINT, wintypes.UINT, wintypes.HKL]

    def layout(self, window):
        return self._user32.GetKeyboardLayout(self._user32.GetWindowThreadProcessId(window, None))

    def held(self) -> bool:
        return any(self._user32.GetAsyncKeyState(vk) < 0 for vk in (*MODIFIERS, *MOVE))

    def strokes(self, letter, layout) -> tuple:
        """The keys of a letter, those that are held first: their scan codes; () when the layout has it not."""
        found = self._user32.VkKeyScanExW(letter, layout)
        if found == -1:
            return ()
        keys = [vk for bit, vk in SHIFTS if found >> 8 & bit] + [found & 0xFF]
        return tuple(self._user32.MapVirtualKeyExW(vk, 0, layout) for vk in keys)

    def _send(self, scan, flags):
        one = _Input(INPUT_KEYBOARD, _Any(key=_Key(0, scan, flags, 0, 0)))
        if self._user32.SendInput(1, ctypes.byref(one), ctypes.sizeof(one)) != 1:
            raise ctypes.WinError(ctypes.get_last_error())

    def press(self, scans, hold_s=KEY_S, flags=SCANCODE):
        down = []
        try:
            for scan in scans:
                self._send(scan, flags)
                down.append(scan)
            time.sleep(hold_s)
        finally:  # whatever happens no key stays down
            for scan in reversed(down):
                self._send(scan, flags | KEYUP)
        time.sleep(KEY_S)

    def write(self, text, layout):
        for letter in text:
            if letter == "/":  # with Shift and 7, as on a Spanish keyboard, the game lost the 7 and kept the Shift for the next letter
                self.press((BAR,), flags=SCANCODE | EXTENDED)
                continue
            scans = self.strokes(letter, layout)
            if scans:
                self.press(scans)
            else:
                self._send(ord(letter), UNICODE)
                self._send(ord(letter), UNICODE | KEYUP)
                time.sleep(KEY_S)

    def enter(self, layout):
        self.press((self._user32.MapVirtualKeyExW(VK_RETURN, 0, layout),), ENTER_S)


class Locator:
    """`desktop` finds the game's window and gives it the focus (helpers.web.desktop.Desktop)."""

    def __init__(self, desktop=None, keyboard=None, clock=time.monotonic, sleep=time.sleep):
        self._desktop, self._keyboard, self._clock, self._sleep = desktop, keyboard, clock, sleep
        self._lock, self._last = threading.Lock(), None

    def _until(self, test, most_s) -> bool:
        end = self._clock() + most_s
        while not test():
            if self._clock() >= end:
                return False
            self._sleep(0.02)
        return True

    def ask(self, released_s=RELEASED_S, fetch=True) -> str:
        """The player's press: "" once it is written, or why it was not. It takes a second: never from the window's thread.
        `released_s`: how long to wait for Shift, Ctrl and Alt to be let go; `fetch`: whether to bring the game to the front."""
        if not self._lock.acquire(blocking=False):
            return WAIT
        try:
            now = self._clock()
            if self._last is not None and now - self._last < EVERY_S:
                return WAIT
            if self._desktop is None:
                from ..web.desktop import Desktop  # local import: only who presses it needs it
                self._desktop, self._keyboard = Desktop(), self._keyboard or Keyboard()
            window = self._desktop.game_window()
            if not window:
                return NO_GAME
            if self._desktop.in_front() != window:  # the press was on a browser: the keyboard goes back to the game, for the next press
                if not fetch:
                    return NOT_IN_FRONT
                self._desktop.give_front(window)
                if not self._until(lambda: self._desktop.in_front() == window, FRONT_S):
                    return NOT_IN_FRONT
                return BROUGHT
            if not self._until(lambda: not self._keyboard.held(), released_s):
                return HELD
            if self._desktop.in_front() != window:  # Alt was held to go to another program: not even the Enter for it
                return NOT_IN_FRONT
            self._last = self._clock()
            layout = self._keyboard.layout(window)
            self._keyboard.enter(layout)
            self._sleep(OPENS_S)
            if self._desktop.in_front() != window:  # never a letter to another program
                return NOT_IN_FRONT
            self._keyboard.write(WORDS, layout)
            self._keyboard.enter(layout)
            return ""
        except OSError as exc:
            log.warning("the game could not be asked where one is: %s", exc.strerror or type(exc).__name__)
            return "Windows did not let it"
        finally:
            self._lock.release()
