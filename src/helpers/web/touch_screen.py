"""The web panel on a touch screen of the PC where one plays (after gutiforall's ventana_edge.py).

The page opens over the whole of that screen in a browser of its own, and over it goes a window of
ours that nobody sees: it takes the touches without ever being activated, so the game keeps the
keyboard, and hands them to the page through the web panel's stream. With `mouse_out` the pointer
cannot enter that screen, and while the game is in front it cannot leave the game at all: a click
on another screen would take the player out of it.

It opens with the web panel, the game running or not (gutiforall, 2026-12-28: whoever starts the app in
the middle of a game had to ask for it each time). A browser that starts has the focus for a second
or two, and then it goes to where the player is: the last window that they had in front, which may be
another than the one they had when it began. What has been closed stays closed. One thread does it
all, from the browser's start to its end.

A browser that is not the player's own needs a folder, which it fills with tens of MB. It is there only
while the panel is open: it is deleted when the browser ends, and at the app's start for the times that
the PC went off with it open. The page keeps nothing there that is worth it (helpers.web.layouts does).
"""

import logging
import shutil
import tempfile
import threading
import time
from pathlib import Path

from .screens import (WM_LBUTTONDBLCLK, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_MOUSEMOVE, browser_command, confine, find_touch, free_zone, meet, name_of,
                      touch_of)

log = logging.getLogger(__name__)

SCREEN_KEY = "web.screen"
MOUSE_KEY = "web.mouse_out"
NONE = "none"  # of SCREEN_KEY: never by itself. "" is the touch screen that is found, and a name is that one
WINDOW_WAIT_S, LOOK_S = 20.0, 0.1  # for the browser's window
SETTLE_S = 1.0                     # what it is given to draw before it is put in its place
TELL_MOUSE_TICKS = 20              # a page that has come back learns whether the mouse is out
CLOSE_WAIT_S = 5.0
HELD_S = 3.0                       # the most that a browser that has ended is given to let its files go


def browser_folder() -> Path:
    return Path(tempfile.gettempdir()) / "scDashBoard-screen"


def remove_browser_folder(folder=None, wait_s=0.0):
    """Delete the browser's folder, trying again for `wait_s` while a file of it is held. What cannot
    be deleted stays for the next time."""
    folder, end = folder or browser_folder(), time.monotonic() + wait_s
    while True:
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists() or time.monotonic() >= end:
            return
        time.sleep(0.05)


class TouchScreen:
    """`server()` gives the WebServer that runs, or None. `state` is "", "opening" or "open", and
    `error` why it is not open when it should be."""

    def __init__(self, config, server, desktop=None, sleep=time.sleep, folder=None):
        self._config, self._server, self._sleep = config, server, sleep
        self._folder = folder or browser_folder()
        self._fronts = []  # the windows that were in front while it opens
        self._desktop = desktop
        self._thread = None
        self._closing = threading.Event()
        self._pressed = False   # the mouse's button, on our window
        self._keys = True       # Alt+Shift+B at the last look
        self._shut = None       # where the pointer is kept by us now
        self.state, self.error = "", ""

    # -- what SETTINGS sees ------------------------------------------------------------

    @property
    def desktop(self):
        if self._desktop is None:
            from .desktop import Desktop
            self._desktop = Desktop()
        return self._desktop

    def screens(self) -> list:
        """The names of the screens that there are now."""
        return [name_of(rect) for rect in self.desktop.screens()]

    def touch_names(self) -> list:
        """Those of them that Windows knows to be touched."""
        return [name_of(rect) for rect in self.desktop.touch_screens()]

    def _target(self):
        """The rectangle of the screen to open on, or None: the one that was chosen, or the one
        that is found."""
        screens = self.desktop.screens()
        if self.chosen in ("", NONE):
            return find_touch(screens, self.desktop.touch_screens())
        return next((one for one in screens if name_of(one) == self.chosen), None)

    @property
    def target(self) -> str:
        """The name of the screen where it would open now, or ""."""
        rect = self._target()
        return name_of(rect) if rect else ""

    @property
    def has_a_place(self) -> bool:
        """Whether there is a screen for it to open on, and it was not told never to."""
        return self.chosen != NONE and self._target() is not None

    @property
    def chosen(self) -> str:
        return str(self._config.get(SCREEN_KEY, "") or "")

    @property
    def mouse_out(self) -> bool:
        return bool(self._config.get(MOUSE_KEY, False))

    def toggle_mouse(self):
        self._config.set(MOUSE_KEY, not self.mouse_out)

    # -- opening and closing --------------------------------------------------------------

    def open_at_start(self):
        """With the web panel: on the screen that was chosen or found."""
        if self.has_a_place:
            self.open()

    def open(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._closing.clear()
        self.state, self.error = "opening", ""
        self._thread = threading.Thread(target=self._run, name="web-touch-screen", daemon=True)
        self._thread.start()

    def close(self):
        self._closing.set()
        thread = self._thread
        if thread is None:
            return
        if self._desktop is not None:
            self._desktop.uncover()
        if thread is not threading.current_thread():
            thread.join(CLOSE_WAIT_S)

    # -- its thread --------------------------------------------------------------------------

    def _run(self):
        try:
            self.error = self._stay() or ""
        except Exception as exc:
            log.exception("the web panel's touch screen failed")
            self.error = f"it failed: {type(exc).__name__}"
        finally:
            self.state = ""

    def _stay(self) -> str:
        """Open it and stay until it ends; why it could not be, or ended by itself."""
        desktop, server = self.desktop, self._server()
        if server is None:
            return "the web panel is off"
        screens = desktop.screens()
        rect = self._target()
        if rect is None:
            return "no touch screen was found" if self.chosen in ("", NONE) else "that screen is not there now"
        exe = desktop.browser()
        if exe is None:
            return "neither Chrome nor Edge is on this PC"
        self._fronts, process, job = [desktop.in_front()], None, None
        try:
            address = f"http://127.0.0.1:{server.port}/screen/{server.invite_screen()}"
            process, job = desktop.start(browser_command(exe, address, rect, self._folder))
            window = self._window_of(process)
            if self._closing.is_set():
                return ""
            if window is None:
                return "the browser did not open"
            for _ in range(10):
                self._look_front()
                self._sleep(SETTLE_S / 10)
            desktop.settle(window, rect)
            desktop.give_front(*(one for one in reversed(self._fronts) if one != window))
            self.state, zone, ticks = "open", free_zone(screens, rect), [0]
            desktop.cover(window, rect, lambda message, wparam, lparam: self._message(server, rect, message, wparam, lparam),
                          lambda: self._tick(server, zone, ticks, rect))
            return "" if self._closing.is_set() else "the browser was closed"
        finally:
            server.forget_screen()
            if self._shut:
                self._shut = None
                desktop.shut_pointer(None)
            desktop.end(process, job)
            remove_browser_folder(self._folder, HELD_S)

    def _window_of(self, process):
        for _ in range(int(WINDOW_WAIT_S / LOOK_S)):
            if self._closing.is_set() or process.poll() is not None:
                return None
            self._look_front()
            window = self._desktop.window_of(process.pid)
            if window:
                return window
            self._sleep(LOOK_S)
        return None

    def _look_front(self):
        front = self._desktop.in_front()
        if front != self._fronts[-1]:
            self._fronts.append(front)

    def _message(self, server, rect, message, wparam, lparam) -> bool:
        if message in (WM_LBUTTONDOWN, WM_LBUTTONDBLCLK):
            self._pressed = True
            self._desktop.capture(True)
        elif message in (WM_LBUTTONUP, WM_MOUSEMOVE) and not self._pressed:
            return True  # it only goes over it
        touch = touch_of(message, wparam, lparam, rect)
        if message == WM_LBUTTONUP:
            self._pressed = False
            self._desktop.capture(False)
        if touch is None:
            return False
        server.touch(touch)
        return True

    def _tick(self, server, zone, ticks, panel=None) -> bool:
        """Twenty times a second: the keys, and the pointer in its place, for the game and Windows
        let it go whenever another window comes in front."""
        if self._closing.is_set():
            return False
        keys = self._desktop.lock_keys()
        if keys and not self._keys:
            self.toggle_mouse()
        self._keys = keys
        out = self.mouse_out and zone is not None
        if out:
            game = self._desktop.game_place()
            if game is not None and not (panel and meet(game, panel)):
                zone = game
            if self._shut and zone != self._shut:
                self._desktop.shut_pointer(None)  # from the game to another program, or back
            now = self._desktop.pointer_place()
            wanted = confine(now, zone)
            if wanted != now:
                self._desktop.shut_pointer(wanted)
            self._shut = zone
        elif self._shut:
            self._shut = None
            self._desktop.shut_pointer(None)
        if ticks[0] % TELL_MOUSE_TICKS == 0 or out != getattr(self, "_told", None):
            self._told = out
            server.touch({"t": "mouse", "out": out})
        ticks[0] += 1
        return True
