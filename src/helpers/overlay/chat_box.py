"""The line to write to the group from the game (2026-12-25, user: "group chat reachable
from the overlay"): the overlay draws its frame, and the words go in a small window of its
own over it, the only one of the app that takes the keyboard from the game.

It takes it only when the player asks, with Alt+Shift and a key or the CHAT button, and
gives it back to the window that had it when Enter or Esc closes the line. **While it is
open the game does not get the player's keys.** Nothing here presses a key anywhere.

Tried with the game open on 2026-12-25:

- it lets no other program's hotkey through (RegisterHotKey), so the overlay looks at the
  key itself at each poll, as it does with Alt+Shift;
- Windows refuses the keyboard to a program that is not in front. Joined for an instant to
  the input of the window that is, it gives it, in 0.15 s, and the way back takes as long.

The keyboard goes back when the key that closed the line is let go, not before: held down
it repeats itself, and in the game Esc opens a menu and Alt+F4 closes it. If it goes
elsewhere by itself (Alt+Tab, a click) the line closes and keeps its words for the next
time, in the same group; it never takes the keyboard again on its own.
"""

import ctypes
import dataclasses
import logging
import time
from ctypes import wintypes

import wx

from wxhud.theme import DARK, DEFAULT_THEME
from wxhud.window import SurfaceWindow

from ..ui.chat_field import ChatField
from .grab import CHAT_KEYS as KEYS  # noqa: F401 - the keys that open it, by their name in SETTINGS

log = logging.getLogger(__name__)

VK_RETURN, VK_ESCAPE, VK_ALT, VK_F4 = 0x0D, 0x1B, 0x12, 0x73
TAKES_S = 0.3  # Windows has said yes: the keyboard is here by then, or it is not coming
HELD_S = 3.0   # a key that seems to be down for longer than this does not keep the line open

# In the overlay's drawing: its ground and its letters, at the size of the messages.
THEME = dataclasses.replace(DEFAULT_THEME, background=DARK, size_small=12, font_mono="Bahnschrift")


class Desktop:
    """What the box asks of Windows."""

    def __init__(self):
        user32 = ctypes.WinDLL("user32")  # an instance of its own: these types are nobody else's
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.SetForegroundWindow.argtypes = user32.BringWindowToTop.argtypes = [wintypes.HWND]
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
        user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        user32.GetAsyncKeyState.restype = ctypes.c_short
        self._user32 = user32

    def foreground(self):
        """The window that has the keyboard."""
        return self._user32.GetForegroundWindow()

    def give(self, hwnd) -> bool:
        """Give the keyboard to that window; False when Windows does not."""
        user32 = self._user32
        if not hwnd:
            return False
        if user32.SetForegroundWindow(hwnd):
            return True
        theirs, ours = user32.GetWindowThreadProcessId(self.foreground(), None), ctypes.windll.kernel32.GetCurrentThreadId()
        if not theirs or theirs == ours or not user32.AttachThreadInput(ours, theirs, True):
            return False
        try:
            user32.BringWindowToTop(hwnd)
            return bool(user32.SetForegroundWindow(hwnd))
        finally:
            user32.AttachThreadInput(ours, theirs, False)

    def held(self, vk) -> bool:
        return bool(self._user32.GetAsyncKeyState(vk) & 0x8000)


class BoxField(ChatField):
    """The field inside the frame that the overlay draws: no ground nor border of its own."""

    def on_key(self, event):
        if event.key != "char" and {"alt", "shift"} <= event.mods:
            return True  # the key that opened it, pressed again or still down: its Home is not the field's
        return super().on_key(event)

    def paint(self, painter):
        x, y, w, h = self.rect
        painter.rect(x, y, w, h, fill=painter.theme.background)
        with painter.clip(x, y, w, h):
            self._paint_body(painter, painter.theme)


class _Window:
    """A borderless window with the field, over everything and out of the taskbar.
    `rect` is in real pixels, `scale` the overlay's."""

    def __init__(self, field, rect, scale, show):
        self.frame = wx.Frame(None, title="scDashBoard: write to your group", pos=rect[:2], size=rect[2:],
                              style=wx.BORDER_NONE | wx.STAY_ON_TOP | wx.FRAME_NO_TASKBAR)
        self.inner = SurfaceWindow(self.frame, field, theme=THEME)
        self.asked_to_close = False  # Alt+F4, or from the list of windows: the box closes it
        self.frame.Bind(wx.EVT_CLOSE, self._on_close)
        self.place(rect, scale)
        if show:
            self.frame.ShowWithoutActivating()  # Desktop.give is who brings it to the front

    @property
    def hwnd(self):
        return self.frame.GetHandle()

    def _on_close(self, event):
        self.asked_to_close = True
        event.Veto()

    def take_focus(self):
        self.inner.SetFocus()

    def place(self, rect, scale):
        self.frame.SetSize(*rect, wx.SIZE_ALLOW_MINUS_ONE)  # -1 is a place like any other
        self.inner.SetSize(self.frame.GetClientSize())
        self.inner.scale = scale

    def close(self):
        self.frame.Hide()  # wx destroys it when it has nothing else to do, and that may take a while
        self.frame.Destroy()


def make_window(field, rect, scale, show=True):
    return _Window(field, rect, scale, show)


class ChatBox:
    """The line being written. `say(text, group)` answers "" when the group takes it, else
    why not. The overlay calls tick() at each poll, and place() when it has moved."""

    def __init__(self, say, desktop=None, make_window=make_window):
        self._say = say
        self._desktop = desktop or Desktop()
        self._make_window = make_window
        self._window = self._field = None
        self._where = None        # (rect, scale) of the window
        self._group = ""          # the id of the group that the words are for
        self._kept = "", ""       # (group, words) of a line that was left half written
        self._before = None       # who had the keyboard
        self._opened_at = 0.0
        self._had_it = False      # the keyboard has been here
        self._leaving = None      # (keys, since when): what closed it, until they are let go
        self._over = False        # said, or forgotten with Esc: there are no words to keep
        self.note = ""            # why the last one was not taken

    @property
    def writing(self) -> bool:
        return self._window is not None

    def open(self, rect, scale, group, name="your group") -> bool:
        """Open the line for that group and take the keyboard; False when Windows does
        not give it. Open already, it stays as it is. It says for whom it is: the app
        goes to Everyone by itself when a group is deleted, maybe while one flies."""
        if self.writing:
            return True
        kept = self._kept
        field = BoxField(kept[1] if kept[0] == group else "", on_enter=self._entered, on_escape=self._escaped, placeholder=f"Write to {name}")
        window, before = self._make_window(field, rect, scale), self._desktop.foreground()
        if not self._desktop.give(window.hwnd):
            window.close()
            log.warning("chat: Windows did not give the keyboard to the line on the overlay")
            return False
        window.take_focus()
        field.take_focus()
        self._window, self._field, self._where, self._group, self._before = window, field, (rect, scale), group, before
        self._kept, self._leaving, self._over, self.note = ("", ""), None, False, ""
        self._opened_at, self._had_it = time.perf_counter(), False
        return True

    def place(self, rect, scale):
        """The overlay has moved, or has another size."""
        if self.writing and (rect, scale) != self._where:
            self._where = rect, scale
            self._window.place(rect, scale)

    def tick(self):
        """Whether the keyboard is still here, and the keys that closed the line still down.
        At times Windows says that nobody has it (the session is locked): it waits to see
        who does."""
        if not self.writing:
            return
        now, front = time.perf_counter(), self._desktop.foreground()
        if front == self._window.hwnd:
            self._had_it = True
        elif self._had_it and front:
            self.close()  # it is somebody else's now
            return
        elif not self._had_it and now - self._opened_at > TAKES_S:
            log.warning("chat: the keyboard did not come to the line on the overlay")
            self.close()
            return
        if self._window.asked_to_close and self._leaving is None:
            self._leaving = (VK_ALT, VK_F4), now  # its words are there the next time
        if self._leaving is not None:
            keys, since = self._leaving
            if now - since > HELD_S or not any(map(self._desktop.held, keys)):
                self.close()

    def close(self):
        """Put the line away, and keep the words that nobody has said. The keyboard goes
        back to who had it, unless another window has taken it."""
        if not self.writing:
            return
        front = self._desktop.foreground()
        if not front or front == self._window.hwnd:
            self._desktop.give(self._before)
        self._kept = self._group, "" if self._over else self._field.text
        window, self._window, self._field, self._leaving, self.note = self._window, None, None, None, ""
        window.close()

    def _entered(self, text):
        if self._leaving is not None or not self.writing:
            return  # said already, for the key repeats itself; or closed, and its window is still there
        if text.strip():
            reason = self._say(text, self._group)
            if reason:
                self.note = f"Not sent: {reason}"
                return
        self._leave(VK_RETURN)

    def _escaped(self, _text):
        if self._leaving is None and self.writing:
            self._leave(VK_ESCAPE)

    def _leave(self, vk):
        """There is nothing more to say: it closes when the key is let go."""
        self._field.set_text("")
        self._over, self._leaving, self.note = True, ((vk,), time.perf_counter()), ""
