"""Answers the two things nobody knows about the chat on the overlay, WITH THE USER and the game open:
which combination of keys the game leaves alone, and whether the keyboard goes back to the game afterwards.
THROWAWAY, not the app's code. It writes nothing but its own log; nothing typed is kept.

usage: keyboard_probe.py <minutes>

While it runs, Ctrl+Alt with Home, End, Insert, Page Up or Page Down opens a small line at the bottom of the
screen. Type something, Enter or Esc closes it. The log says, each time: which window had the keyboard, whether
the line got it, whether it went back, and how long each step took.
"""
import ctypes
import sys
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

import wx

user32 = ctypes.windll.user32
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
KEYS = {1: ("Home", wx.WXK_HOME), 2: ("End", wx.WXK_END), 3: ("Insert", wx.WXK_INSERT),
        4: ("Page Up", wx.WXK_PAGEUP), 5: ("Page Down", wx.WXK_PAGEDOWN)}
LOG = Path(__file__).resolve().parent / f"keyboard-probe-{datetime.now():%Y%m%d-%H%M%S}.txt"


def say(text):
    line = f"{datetime.now():%H:%M:%S.%f}"[:-3] + "  " + text
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as out:
        out.write(line + "\n")


def window_name(hwnd):
    title, kind = ctypes.create_unicode_buffer(200), ctypes.create_unicode_buffer(100)
    user32.GetWindowTextW(hwnd, title, 200)
    user32.GetClassNameW(hwnd, kind, 100)
    return f"{title.value!r} ({kind.value})"


class Line(wx.Frame):
    def __init__(self, minutes):
        super().__init__(None, title="keyboard probe", style=wx.STAY_ON_TOP | wx.FRAME_NO_TASKBAR | wx.BORDER_NONE)
        self.text = wx.TextCtrl(self, style=wx.TE_PROCESS_ENTER, size=(640, 34))
        self.text.SetFont(wx.Font(wx.FontInfo(13)))
        self.Fit()
        area = wx.GetClientDisplayRect()
        self.SetPosition((area.x + (area.width - self.GetSize().width) // 2, area.y + area.height - 220))
        self.text.Bind(wx.EVT_TEXT_ENTER, lambda _e: self.close("Enter"))
        self.text.Bind(wx.EVT_CHAR_HOOK, self.on_key)
        self.before = None
        for number, (name, key) in KEYS.items():
            ok = self.RegisterHotKey(number, wx.MOD_CONTROL | wx.MOD_ALT, key)
            say(f"Ctrl+Alt+{name}: {'ours' if ok else 'taken by another program'}")
        self.Bind(wx.EVT_HOTKEY, self.on_hotkey)
        wx.CallLater(int(minutes * 60000), self.finish)

    def on_key(self, event):
        if event.GetKeyCode() == wx.WXK_ESCAPE:
            self.close("Esc")
        else:
            event.Skip()

    def on_hotkey(self, event):
        name = KEYS[event.GetId()][0]
        if self.IsShown():
            say(f"Ctrl+Alt+{name} again, with the line open")
            return
        self.before, began = user32.GetForegroundWindow(), time.perf_counter()
        say(f"Ctrl+Alt+{name}; the keyboard was in {window_name(self.before)}")
        self.text.SetValue("")
        self.Show()
        self.Raise()
        user32.SetForegroundWindow(self.GetHandle())
        self.text.SetFocus()
        wx.CallLater(150, lambda: say(
            f"   the line has it: {user32.GetForegroundWindow() == self.GetHandle()} ({(time.perf_counter() - began) * 1000:.0f} ms)"))

    def close(self, how):
        if not self.IsShown():
            return
        typed, began = len(self.text.GetValue()), time.perf_counter()
        self.Hide()
        allowed = user32.SetForegroundWindow(self.before)
        before = self.before

        def later():
            now = user32.GetForegroundWindow()
            say(f"   {how}, {typed} letters; back in the same window: {now == before} (asked: {bool(allowed)}, "
                f"{(time.perf_counter() - began) * 1000:.0f} ms, now {window_name(now)})")
        wx.CallLater(150, later)

    def finish(self):
        for number in KEYS:
            self.UnregisterHotKey(number)
        say("the probe ends")
        self.Destroy()


if __name__ == "__main__":
    app = wx.App(False)
    wx.Log.SetActiveTarget(wx.LogStderr())
    app.probe = Line(float(sys.argv[1]))
    app.MainLoop()
