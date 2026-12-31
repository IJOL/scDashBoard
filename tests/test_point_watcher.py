r"""Tests for who hears a `/showlocation` (helpers.services.point_watcher). The clipboard is a made-up
one, but for one check of how Windows' is read, which looks at nothing that is on it.

Run from the project root:  .venv\Scripts\python.exe tests\test_point_watcher.py
"""

import logging
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]".replace("\n", " ") if detail != "" else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:900])
    if not cond:
        failures.append(name)


def finish():
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


from helpers.core.channels import FRAME_CHANNEL, POINT_CHANNEL  # noqa: E402
from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.services import point_watcher  # noqa: E402
from helpers.services.capture import REPLAY_KEY  # noqa: E402
from helpers.services.point_watcher import PointWatcher  # noqa: E402

POINT = "Coordinates: x:6448258183.142506 y:-3813503950.390166 z:5890.061702"
SECRET = "correct horse battery staple"


class Clipboard:
    """The number and the text, and how many times each is asked."""

    def __init__(self):
        self.now, self.words, self.numbers, self.reads = 7, SECRET, 0, 0
        self.game = True  # the game is the window in front

    def put(self, words):
        self.now, self.words = self.now + 1, words

    def number(self):
        self.numbers += 1
        return self.now

    def text(self):
        self.reads += 1
        return self.words


class Bus:
    def __init__(self):
        self.said = []

    def publish(self, channel, content):
        self.said.append((channel, content))

    def subscribe(self, _channel, _callback):
        return 1

    def unsubscribe(self, _subscription):
        return True


class Message:
    def __init__(self, content):
        self.content = content


def watcher(**settings):
    bus, clipboard, moments = Bus(), Clipboard(), iter(range(1000, 9999))
    made = PointWatcher(bus, settings, clipboard, clock=lambda: float(next(moments)), playing=lambda: clipboard.game)
    return made, bus, clipboard


def point(x):
    return f"Coordinates: x:{x}.5 y:-3813503950.390166 z:5890.061702"


def look_checks():
    made, bus, clipboard = watcher()
    check("without the game nobody looks at the clipboard", made.look() is False and clipboard.numbers == clipboard.reads == 0)
    made._on_frame(Message({REPLAY_KEY: True}))
    check("... nor while a capture plays", made.look() is False and clipboard.numbers == 0)
    made._on_frame(Message({"game": {}}))
    clipboard.put(POINT)
    check("what was there before is not read", made.look() is True and clipboard.reads == 0 and bus.said == [])
    for _ in range(50):
        made.look()
    check("nor anything while it does not change", clipboard.reads == 0)
    clipboard.put(POINT)
    made.look()
    check("a showlocation goes out, with its moment", bus.said == [(POINT_CHANNEL, {"at": 1001.0, "point": (6448258183.142506, -3813503950.390166, 5890.061702), "heard": 1001.0, "game": False})], bus.said)
    made.look()
    check("... once", len(bus.said) == 1)
    clipboard.put(point(1))
    made.look()
    check("another one is another reading", len(bus.said) == 2 and bus.said[-1] == (POINT_CHANNEL, {"at": 1002.0, "point": (1.5, -3813503950.390166, 5890.061702), "heard": 1002.0, "game": False}), bus.said[-1])
    clipboard.put(POINT)
    made.look()
    check("the same figures as before are an old one that is copied again: the ground has moved, and nobody is there", len(bus.said) == 2, bus.said[2:])
    for words in (SECRET, "", "Coordinates: nowhere", "x" * 5000):
        clipboard.put(words)
        made.look()
    check("any other text goes nowhere", len(bus.said) == 2, bus.said[2:])
    reads, clipboard.game = clipboard.reads, False
    for words in (SECRET, point(2)):
        clipboard.put(words)
        made.look()
    check("what is copied in another program is not even opened", clipboard.reads == reads and len(bus.said) == 2, (clipboard.reads, reads))
    clipboard.game = True
    made.look()
    check("... nor when one is back in the game", clipboard.reads == reads and len(bus.said) == 2)
    made._heard -= 60
    clipboard.put(point(3))
    check("when the game goes quiet nobody looks", made.look() is False and len(bus.said) == 2)
    made._on_frame(Message({}))
    made.look()
    check("... and what came meanwhile is not read when it is back", len(bus.said) == 2)
    off, bus, clipboard = watcher(**{"overlay.point": False})
    off._on_frame(Message({}))
    clipboard.put(POINT)
    check("with its switch off nobody looks", off.look() is False and clipboard.numbers == 0)


def clock_checks():
    """The time of a reading is the game's, which is the same in every PC (the shared spots' design, 2026-12-31)."""
    NOW = 1798668000.0

    class Now:
        at = NOW

        def __call__(self):
            return self.at

    def reading(*frames, wait=0.05):
        """`frames`: (how far the game's clock is ahead, how late the frame comes)."""
        clock, bus, clipboard = Now(), Bus(), Clipboard()
        made = PointWatcher(bus, {}, clipboard, clock=clock, playing=lambda: True)
        for one in frames:
            clock.at += wait
            made._on_frame(Message(one if isinstance(one, dict) else {"header": {"game_time_unix_ms": str(round((clock.at + one[0] - one[1]) * 1000))}}))
        made.look()
        clipboard.put(POINT)
        made.look()
        said = bus.said[-1][1]
        return round(said["at"] - clock.at, 3), said["game"], said["heard"] == clock.at

    check("a reading has the time of the game", reading((60.0, 0.0)) == (60.0, True, True), reading((60.0, 0.0)))
    check("... also when this PC's clock is ahead", reading((-3600.0, 0.0)) == (-3600.0, True, True), reading((-3600.0, 0.0)))
    check("a frame that came late does not move it", reading((60.0, 0.0), (60.0, 2.0), (60.0, 0.5)) == (60.0, True, True), reading((60.0, 0.0), (60.0, 2.0), (60.0, 0.5)))
    check("a clock that is put right on the way is followed", reading(*[(300.0, 0.0)] * 30, *[(0.0, 0.0)] * 20) == (0.0, True, True), reading(*[(300.0, 0.0)] * 30, *[(0.0, 0.0)] * 20))
    for odd in (None, "x", 0, "0", -1, True, [1], float("nan"), float("inf"), "9" * 400):
        got = reading({"header": {"game_time_unix_ms": odd}})
        check(f"with {str(odd)[:12]!r} for a time it has this PC's", got == (0.0, False, True), got)
    for frame in ({}, {"header": None}, {"header": 7}):
        check(f"... and with {frame}", reading(frame) == (0.0, False, True), reading(frame))
    played = reading((60.0, 0.0), {REPLAY_KEY: True, "header": {"game_time_unix_ms": "1700000000000"}})
    check("a capture that plays says nothing of the time", played == (60.0, True, True), played)


def quiet_checks():
    lines = []

    class Heard(logging.Handler):
        def emit(self, record):
            lines.append(record.getMessage())
    handler = Heard()
    logging.getLogger().addHandler(handler)
    made, _bus, clipboard = watcher()
    made._on_frame(Message({}))
    made.look()
    clipboard.put(SECRET)
    made.look()
    clipboard.put(POINT)
    made.look()
    logging.getLogger().removeHandler(handler)
    check("nothing of the clipboard goes to the log, not even the spot", lines == [], lines)
    check("... and nothing of it is kept", SECRET not in repr(vars(made)) and "6448258183" not in repr({k: v for k, v in vars(made).items() if k != "_bus"}))


def thread_checks():
    bus, clipboard, heard = MessageBus(), Clipboard(), []
    bus.start()
    bus.subscribe(POINT_CHANNEL, lambda message: heard.append((time.time(), message.content)))
    made = PointWatcher(bus, {}, clipboard, playing=lambda: True)
    made.start()
    made.start()
    bus.publish(FRAME_CHANNEL, {"game": {}})
    until = time.monotonic() + 5
    while made._number is None and time.monotonic() < until:
        time.sleep(0.01)
    late = []
    for number in range(5):
        put = time.time()
        clipboard.put(point(number))
        many = len(heard)
        while len(heard) == many and time.time() < put + 2:
            time.sleep(0.001)
        late.append(heard[-1][1]["at"] - put if heard else 9)
    check("its thread hears each one within some hundredths of a second", len(heard) == 5 and max(late) < 0.06, [round(one, 4) for one in late])
    made.stop()
    check("stopped it looks no more", not [t for t in threading.enumerate() if t.name == "point-watcher"])
    made.stop()
    bus.stop()

    broken, _bus, clipboard = watcher()
    clipboard.number = lambda: 1 / 0
    broken._on_frame(Message({}))
    logging.disable(logging.CRITICAL)
    broken.start()
    time.sleep(0.05)
    check("an error of ours does not end it", broken._thread.is_alive())
    broken.stop()
    logging.disable(logging.NOTSET)


def windows_checks():
    """The real one, with a memory of our own in the place of what is on the clipboard."""
    import ctypes
    real = point_watcher.WindowsClipboard()
    check("Windows gives the number of the clipboard", isinstance(real.number(), int))
    for words, wanted in ((POINT, POINT), (SECRET * 40, ""), ("  " + POINT, "  " + POINT), ("", ""), (POINT + "\0rest", POINT), ("coordinates: " + "9" * 500, None)):
        memory = ctypes.create_unicode_buffer(words)
        touched = []

        class User:
            OpenClipboard = staticmethod(lambda _w: 1)
            GetClipboardData = staticmethod(lambda _f: 99)
            CloseClipboard = staticmethod(lambda: touched.append("closed"))

        class Kernel:
            GlobalLock = staticmethod(lambda _h: ctypes.addressof(memory))
            GlobalUnlock = staticmethod(lambda _h: touched.append("unlocked"))
            GlobalSize = staticmethod(lambda _h: ctypes.sizeof(memory))
        real._user32, real._kernel32 = User, Kernel
        got = real.text()
        check(f"of {words[:14]!r} it gives {'nothing' if wanted == '' else 'its beginning' if wanted is None else 'it'}, and lets go of it",
              (got == wanted if wanted is not None else len(got) <= 201) and touched == ["unlocked", "closed"], (got[:30], touched))

    class Taken(User):
        OpenClipboard = staticmethod(lambda _w: 0)
    real._user32 = Taken
    began = time.monotonic()
    check("one that somebody else has open is let be", real.text() == "" and time.monotonic() - began < 1.0)


for title, body in (("the looks", look_checks), ("the game's clock", clock_checks), ("what is private", quiet_checks), ("its thread", thread_checks), ("Windows", windows_checks)):
    section(title, body)
finish()
