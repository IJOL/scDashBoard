"""Hears the game's `/showlocation`: it leaves the player's exact spot on the clipboard.

The clipboard is the player's own. It is looked at only while the game's telemetry is coming
and `overlay.point` is on, and then only for whether it has changed. What is copied with
another program in front is not opened. With the game in front its first letters are read,
and the rest only if they are those of a `/showlocation`; anything else is neither read
further, nor kept, nor said to anybody. A recording that is under way keeps the readings
(helpers.services.capture).

What counts is the moment: the ground of a planet goes at hundreds of metres a second
(helpers.atlas.turn). So it looks every ten milliseconds, and the time is the game's, which is the
same in every PC: the one of a frame is as late as the frame, so what counts is how far it is from
this PC's clock in the frame that was the least late. With no such time it is this PC's. Each reading
goes out on POINT_CHANNEL: {"at": unix seconds, "point": (x, y, z) in metres from the system's star,
"heard": the same moment by this PC's clock, "game": whether `at` is the game's}.
"""

import ctypes
import logging
import threading
import time
from collections import deque
from ctypes import wintypes

from ..atlas.turn import LONGEST, read_point
from ..core.channels import FRAME_CHANNEL, POINT_CHANNEL
from ..core.game_finder import GAME_EXE
from ..core.game_process import in_front
from .capture import REPLAY_KEY

log = logging.getLogger(__name__)

EVERY_S = 0.01
IDLE_S = 0.5          # between two looks at whether the game is there
QUIET_S = 5.0         # without a frame for so long, it is not
TRIES = 25            # to open it: the game may still be at it
FIRST = "coordinates:"
CF_UNICODETEXT = 13
FRAMES = 20           # the last ones, a second of them, that say how far the game's clock is
SINCE_MS = 1.5e12     # 2017: under it the game has no time yet, as while it loads


class WindowsClipboard:
    """The clipboard as Windows has it: a number that goes up with each change, and its text."""

    def __init__(self):
        self._user32, self._kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
        self._user32.OpenClipboard.argtypes = [wintypes.HWND]
        self._user32.GetClipboardData.argtypes, self._user32.GetClipboardData.restype = [wintypes.UINT], wintypes.HANDLE
        for call, result in ((self._kernel32.GlobalLock, ctypes.c_void_p), (self._kernel32.GlobalUnlock, wintypes.BOOL), (self._kernel32.GlobalSize, ctypes.c_size_t)):
            call.argtypes, call.restype = [wintypes.HANDLE], result

    def number(self) -> int:
        return self._user32.GetClipboardSequenceNumber()

    def text(self) -> str:
        """The text, when it begins as a `/showlocation` does and is no longer than one; "" else."""
        for _ in range(TRIES):
            if self._user32.OpenClipboard(None):
                break
            time.sleep(0.004)
        else:
            return ""
        try:
            handle = self._user32.GetClipboardData(CF_UNICODETEXT)
            where = self._kernel32.GlobalLock(handle) if handle else None
            if not where:
                return ""
            try:
                letters = self._kernel32.GlobalSize(handle) // 2
                begins = ctypes.wstring_at(where, min(letters, len(FIRST) + 8)).split("\0")[0]
                if not begins.lstrip().lower().startswith(FIRST):
                    return ""
                return ctypes.wstring_at(where, min(letters, LONGEST + 1)).split("\0")[0]
            finally:
                self._kernel32.GlobalUnlock(handle)
        finally:
            self._user32.CloseClipboard()


def game_time(frame) -> "float | None":
    """The game's clock in a frame, in unix seconds, or None."""
    header = frame.get("header")
    said = header.get("game_time_unix_ms") if isinstance(header, dict) else None
    try:
        ms = float(said) if isinstance(said, (int, float, str)) and not isinstance(said, bool) else 0.0
    except (ValueError, OverflowError):
        return None
    return ms / 1000 if SINCE_MS < ms < 1e14 else None


class PointWatcher:
    """`playing()` says whether the game is the window in front."""

    def __init__(self, bus, config, clipboard=None, clock=time.time, playing=lambda: in_front(GAME_EXE)):
        self._bus = bus
        self._config = config
        self._clipboard = clipboard if clipboard is not None else WindowsClipboard()
        self._clock = clock
        self._playing = playing
        self._known = deque(maxlen=20)  # the last readings, as numbers that say nothing of them
        self._behind = deque(maxlen=FRAMES)  # how far this PC's clock was from the game's in the last frames
        self._heard = None      # when the last frame of the game came
        self._number = None     # the clipboard's at the last look, None while nobody looks
        self._ending = threading.Event()
        self._thread = None
        self._subscription = None

    def start(self):
        if self._thread is None:
            self._ending.clear()
            self._subscription = self._bus.subscribe(FRAME_CHANNEL, self._on_frame)
            self._thread = threading.Thread(target=self._run, name="point-watcher", daemon=True)
            self._thread.start()

    def stop(self):
        self._ending.set()
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(2.0)
        if self._subscription is not None:
            self._bus.unsubscribe(self._subscription)
            self._subscription = None

    def _on_frame(self, message):
        """The bus's thread: the game is there, unless it is a capture that plays."""
        frame = message.content or {}
        if not frame.get(REPLAY_KEY):
            self._heard = time.monotonic()
            game = game_time(frame)
            if game is not None:
                self._behind.append(self._clock() - game)

    def _run(self):
        while not self._ending.is_set():
            try:
                looks = self.look()
            except Exception:
                log.exception("the clipboard could not be looked at")
                looks = False
            self._ending.wait(EVERY_S if looks else IDLE_S)

    def look(self) -> bool:
        """One look; whether there is something to look for. What changed while nobody was
        looking is not read."""
        if self._heard is None or time.monotonic() - self._heard > QUIET_S or not self._config.get("overlay.point", True):
            self._number = None
            return False
        number = self._clipboard.number()
        if number != self._number:
            at, first, self._number = self._clock(), self._number is None, number
            if not first and self._playing():
                self._hear(at, read_point(self._clipboard.text()))
        return True

    def _hear(self, at, point):
        """The figures of one of before are that one, copied again: by now the ground is elsewhere."""
        if point is not None and hash(point) not in self._known:
            self._known.append(hash(point))
            behind = tuple(self._behind)  # the bus's thread adds to it
            self._bus.publish(POINT_CHANNEL, {"at": at - min(behind, default=0.0), "point": point, "heard": at, "game": bool(behind)})
