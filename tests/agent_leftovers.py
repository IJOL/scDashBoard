r"""Edge cases of review item 329's four small fixes that the reviewer's tests leave out.

- 329.1 the update's quit (gui._quit_for_update): with no app and no window,
  with a window that already waits in the tray, and the quit() that comes
  after it — the window's quit(), never its Close(), whatever the window has done;
- 329.2 fit_place: a place ending in the separator, a place of only the
  separator or only spaces, a "›" without its spaces, and the exact fit;
- 329.3 the overlay's start: _refused holds the fitted zoom so the ticks do
  not ask for the refused bitmap again, a chosen zoom that fits only to 1x
  asks once and warns nothing, and the cleanup after a show() that could
  not begin;
- 329.4 the stopped recording: close() twice, close() on a controller that
  never started, a normal stop() then close(), and the error that stays
  readable after close().

The arbiter's files pin the real window, the real canvas and the real disk;
here gui.py's calls are pinned against a window that keeps the same books,
the monitors are made up, and the capture goes to a temp folder. No window
is shown, no network, no game. Run from the worktree root:

    $env:PYTHONDONTWRITEBYTECODE='1'; C:\Users\nacho\git\scDashBoard\.venv\Scripts\python.exe -B tests\agent_leftovers.py
"""

import logging
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.core import config_utils  # noqa: E402

_OWN = tempfile.TemporaryDirectory(prefix="scdash-settings-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the settings of whoever runs this

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:700])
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


# 1. 329.1: the update's quit -------------------------------------------------------------------------------
# The arbiters (tests/test_update_question.py, tests/test_main_window.py) pin the real window and the whole
# flow; here gui.py's own calls are pinned against a window that keeps the same books: Close() is the ✕
# (a hide to the tray, and once per run, the balloon), quit() closes everything once and finds nothing after.

import gui  # noqa: E402 - the app's entry point; it brings no wx of itself (the arbiter pins that)


class Window:
    """What gui.py knows of the main window, as MainWindow has it."""

    def __init__(self, happened):
        self.happened = happened
        self.balloons = 0
        self.quits = 0

    def Close(self):  # noqa: N802 - as MainWindow has it
        self.happened.append("hid to the tray")
        if self.balloons == 0:
            self.balloons += 1
            self.happened.append("balloon: still running in the tray")

    def quit(self):
        self.quits += 1
        if self.quits == 1:
            self.happened.append("quit closed everything")


class App:
    def __init__(self, happened):
        self.happened = happened

    def ExitMainLoop(self):  # noqa: N802 - as wx has it
        self.happened.append("the app ended")


def update_quit():
    happened = []
    gui._quit_for_update(None, None)
    check("329.1: no app and no window: neither call nor exception", happened == [], happened)

    happened = []
    window = Window(happened)
    gui._quit_for_update(None, window)
    check("329.1: no app: the window quits all the same, and there is no loop to end",
          happened == ["quit closed everything"], happened)

    happened = []
    window = Window(happened)
    gui._quit_for_update(App(happened), window)
    check("329.1: the window's own quit() ends the loop: quit first, then the app ends, and Close() is never called",
          happened == ["quit closed everything", "the app ended"] and window.balloons == 0, happened)

    happened = []
    window = Window(happened)
    window.Close()  # the ✕: the window waits in the tray, and the balloon said it is still running
    gui._quit_for_update(App(happened), window)
    check("329.1: an update while the window waits in the tray still quits it: no second hide, no second balloon",
          happened == ["hid to the tray", "balloon: still running in the tray",
                       "quit closed everything", "the app ended"] and window.balloons == 1, happened)

    happened = []
    window = Window(happened)
    gui._quit_for_update(App(happened), window)
    window.quit()  # what gui.py runs after the main loop, whatever ended it
    window.quit()
    check("329.1: the quit() that comes after the update finds nothing to do",
          happened == ["quit closed everything", "the app ended"] and window.quits == 3, happened)


# 2. 329.2: the place that does not fit ------------------------------------------------------------------------
# The arbiter (tests/test_overlay_where.py) pins the columns of both layouts; here fit_place's own edges are
# pinned on the real canvas's measurements, at the participant row's size and weight.

from helpers.overlay.canvas import GdipCanvas  # noqa: E402
from helpers.overlay.panel import fit, fit_place  # noqa: E402

INTO = " \u203a "
PLACE = f"Stanton{INTO}Port Tressler"


def places():
    canvas = GdipCanvas(840, 400)  # only its measurements are used
    size, weight = 11, 400

    def wide(text):
        return canvas.text_width(text, size, weight)

    # A place ending in the separator has no tail: the whole place goes, cut by fit —
    # never empty, never the dash of no place.
    ending = f"Stanton{INTO}"
    room = wide(ending) - 10  # ten pixels short of the whole: it must be cut
    got = fit_place(canvas, ending, size, room, weight)
    check("329.2: a place ending in the separator falls back to the whole place cut by fit, not to nothing",
          room < wide(ending) and got == fit(canvas, ending, size, room, weight)
          and got.endswith("...") and got not in ("", "-"), (got, room))
    deep = f"Stanton{INTO}Hurston{INTO}"
    got = fit_place(canvas, deep, size, room, weight)
    check("329.2: ... also when the separator ends several names",
          got == fit(canvas, deep, size, room, weight) and got.endswith("...") and got != "-", got)

    # Only the separator, or only spaces: still a place that fits, and it goes whole.
    check("329.2: a place of only the separator fits and goes whole",
          fit_place(canvas, INTO, size, 200, weight) == INTO, INTO)
    check("329.2: a place of only spaces goes as it is too: only None and the empty string are no place",
          fit_place(canvas, "   ", size, 200, weight) == "   "
          and fit_place(canvas, "", size, 200, weight) == "-" and fit_place(canvas, None, size, 200, weight) == "-", None)

    # A "›" without its spaces is no separator: the name is one, cut as one.
    one = "Nyx\u203aLevski"
    tight = wide("Nyx")  # narrow enough that the whole does not fit
    got = fit_place(canvas, one, size, tight, weight)
    check("329.2: a separator without its spaces does not split the name: it is one, cut as one",
          wide(one) > tight and got == fit(canvas, one, size, tight, weight)
          and got != "Levski" and got.startswith("N"), (got, tight))

    # The exact fit: the measured width is the column's, and the place is whole.
    exact = wide(PLACE)
    check("329.2: a place measured to the pixel draws whole, not cut",
          fit_place(canvas, PLACE, size, exact, weight) == PLACE, exact)
    check("329.2: ... a pixel short, the inner name goes alone, whole",
          wide("Port Tressler") <= exact - 1
          and fit_place(canvas, PLACE, size, exact - 1, weight) == "Port Tressler",
          (exact, wide("Port Tressler")))


# 3. 329.3: the overlay's start ------------------------------------------------------------------------------------
# The arbiter (tests/test_overlay_zoom.py) pins the refused bitmap at the start with the asked and the
# fitted zoom the same; here _refused is pinned to hold the FITTED one, a chosen zoom that fits only to
# 1x is pinned to ask once and warn nothing, and the cleanup after a show() that could not begin.

import wx  # noqa: E402

wx_app = wx.App(False)  # _placement asks wx for the primary display
wx.Log.SetActiveTarget(wx.LogStderr())  # a wx log error never becomes a message box

from overlay_fakes import Config, Mouse, fresh  # noqa: E402
from overlay_fakes import Window as Memory  # noqa: E402 - a window that is only its memory

import helpers.overlay.overlay as overlay_module  # noqa: E402
from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.overlay.overlay import Overlay  # noqa: E402
from helpers.overlay.panel import BITMAP_H, HMAX, W  # noqa: E402
from helpers.overlay.place import fitting  # noqa: E402


class Listed(MessageBus):
    """A bus that knows who is still listening."""

    def __init__(self):
        super().__init__()
        self.live = {}

    def subscribe(self, channel, callback):
        key = super().subscribe(channel, callback)
        self.live[key] = channel
        return key

    def unsubscribe(self, subscription_id):
        super().unsubscribe(subscription_id)
        self.live.pop(subscription_id, None)


class Heard(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


class NoTimer:
    def __init__(self, _callback):
        pass

    def Start(self, _ms):  # noqa: N802 - wx's name
        pass

    Stop = lambda self: None  # noqa: E731


class Refusing(Memory):
    """Windows' bitmap: every ask is written down, and a width above `most` is
    refused, as a real one is when there is no room for it."""
    most = 10 ** 9
    asked = []

    def _make(self, width, height):
        Refusing.asked.append(width)
        if width > self.most:
            raise OSError(f"could not create the overlay's bitmap of {width} x {height}")
        super()._make(width, height)

    resize = _make


def patched(body):
    """Run `body` with the overlay's window and timer made up, and the log heard."""
    heard = Heard()
    logger = logging.getLogger("helpers.overlay.overlay")
    logger.addHandler(heard)
    real = overlay_module.LayeredWindow, overlay_module._Tick
    overlay_module.LayeredWindow, overlay_module._Tick = Refusing, NoTimer
    Refusing.asked, Refusing.most = [], 10 ** 9
    try:
        body(heard)
    finally:
        overlay_module.LayeredWindow, overlay_module._Tick = real
        logger.removeHandler(heard)


def fitted_zoom(heard):
    """The chosen 4 fits a monitor up to 3 only: 3 is tried and refused, so the
    overlay starts at 1x and _refused holds 3 — the fitted one, not the asked —
    and the ticks never ask for it again."""
    config = Config({"overlay.zoom": 4, "overlay.position": "100,100,tl"})
    mouse = Mouse()
    made = Overlay(Listed(), config, inputs=mouse)
    _hold, dpi = made._placement()
    monitor = (0, 0, round(W * dpi * 3) + 10, round(HMAX * dpi * 3) + 10)  # 3x fits, 4x does not
    mouse.monitors = [monitor]
    if fitting(4, (W * dpi, HMAX * dpi), monitor) != 3:
        check("329.3: the monitor of this check has room for 3x and not for 4x", False, (dpi, monitor))
        return
    bus = made._bus
    Refusing.most = round(W * dpi * 3) - 1  # Windows refuses the 3x bitmap
    try:
        made.show()
        said = ""
    except OSError as exc:
        said = str(exc)
    check("329.3: the chosen 4 is fitted to 3, refused, and the overlay starts at 1x",
          said == "" and made._zoom == 1 and made._scale == dpi and made._refused == 3,
          (said, made._zoom, made._scale, made._refused))
    check("329.3: ... the fitted zoom is asked for once, then the 1x one, and the 1x window is made",
          Refusing.asked == [round(W * dpi * 3), round(W * dpi)]
          and made._window.sizes == [(round(W * dpi), round(BITMAP_H * dpi))],
          (Refusing.asked, made._window.sizes))
    check("329.3: ... the log says so once, of the zoom it fitted to",
          sum("no zoom" in line for line in heard.lines) == 1
          and any("no zoom of 3" in line for line in heard.lines), heard.lines)
    check("329.3: ... the player's choice stays in the config, unsaved",
          config["overlay.zoom"] == 4 and config.saved == [], config.saved)
    for _ in range(5):
        made._on_frame(fresh())
        made._on_tick()
    check("329.3: the ticks do not ask for the refused zoom again: _refused holds the fitted one",
          len(Refusing.asked) == 2 and Refusing.asked.count(round(W * dpi * 3)) == 1, Refusing.asked)
    made.stop()
    check("329.3: ... and stopped, it listens to nothing", bus.live == {}, bus.live)


def only_1x(heard):
    """A chosen zoom that fits only to 1x on its monitor: the window is made
    once, at 1x, with no second attempt and no warning."""
    config = Config({"overlay.zoom": 4, "overlay.position": "100,100,tl"})
    mouse = Mouse()
    made = Overlay(Listed(), config, inputs=mouse)
    _hold, dpi = made._placement()
    monitor = (0, 0, round(W * dpi) + 10, round(HMAX * dpi) + 10)  # 1x fits, 1.25x does not
    mouse.monitors = [monitor]
    bus = made._bus
    try:
        made.show()
        said = ""
    except OSError as exc:
        said = str(exc)
    check("329.3: a chosen zoom that fits only to 1x: the window is made once, at 1x",
          said == "" and Refusing.asked == [round(W * dpi)]
          and made._zoom == 1 and made._scale == dpi, (said, Refusing.asked, made._zoom, made._scale))
    check("329.3: ... no second attempt, no 'no zoom' warning, and nothing refused to remember",
          not any("no zoom" in line for line in heard.lines) and made._refused is None, heard.lines)
    for _ in range(3):
        made._on_frame(fresh())
        made._on_tick()
    check("329.3: ... and the ticks ask for nothing more", len(Refusing.asked) == 1, Refusing.asked)
    made.stop()
    check("329.3: ... stopped, it listens to nothing", bus.live == {}, bus.live)


def refused_start(heard):
    """Windows gives no bitmap at all: show() raises as it used to, after
    unsubscribing; the cleanup that follows raises nothing, however often."""
    Refusing.most = 0
    config = Config({"overlay.zoom": 2, "overlay.position": "100,100,tl"})
    bus = Listed()
    made = Overlay(bus, config, inputs=Mouse(monitors=[(0, 0, 2600, 1400)]))
    try:
        made.show()
        said = ""
    except OSError as exc:
        said = str(exc)
    check("329.3: refused at the very start: show() raises as it used to", "bitmap" in said, said)
    check("329.3: ... and the bus delivers to nobody", bus.live == {}, bus.live)
    made.stop()
    made.stop()
    made._drop_listeners()
    check("329.3: ... stop() and _drop_listeners() after it raise nothing, and the bus stays empty",
          bus.live == {}, bus.live)

    # And a normal overlay stops twice without raising either.
    Refusing.most = 10 ** 9
    quiet = Listed()
    made2 = Overlay(quiet, Config({"overlay.position": "100,100,tl"}), inputs=Mouse(monitors=[(0, 0, 2600, 1400)]))
    made2.show()
    made2.stop()
    made2.stop()
    check("329.3: a normal stop() twice raises nothing, and the second finds the bus empty",
          quiet.live == {}, quiet.live)


# 4. 329.4: the stopped recording -----------------------------------------------------------------------------------
# The arbiter (tests/test_capture.py) pins the disk error itself and that close() takes the subscription
# away; here close()'s edges are pinned: twice, on a controller that never started, after a normal stop(),
# and the error that stays readable after it.

from helpers.core.channels import FRAME_CHANNEL  # noqa: E402
from helpers.services import capture  # noqa: E402


class FakeBus:
    """A synchronous bus: subscribers run inside publish(), on the caller's thread."""

    def __init__(self):
        self._subscribers = {}
        self.published = []

    def subscribe(self, channel, callback):
        key = f"{channel}#{len(self._subscribers)}"
        self._subscribers[key] = (channel, callback)
        return key

    def unsubscribe(self, key):
        self._subscribers.pop(key, None)

    def publish(self, channel, content):
        self.published.append((channel, content))
        for subscribed, callback in list(self._subscribers.values()):
            if subscribed == channel:
                callback(types.SimpleNamespace(content=content))

    def listening(self, channel):
        return [key for key, (subscribed, _callback) in self._subscribers.items() if subscribed == channel]


class BrokenFile:
    def write(self, _text):
        raise OSError("disk full")

    def close(self):
        pass


def frame(seq):
    return {"header": {"sequence": str(seq)}, "game": {"state": "GAME_STATE_IN_GAME"}}


def controller_of(bus, folder):
    return capture.CaptureController(bus, types.SimpleNamespace(is_running=False), folder=folder)


def closed_recorder():
    with tempfile.TemporaryDirectory() as tmp:
        bus = FakeBus()
        controller = controller_of(bus, tmp)
        controller.close()
        controller.close()
        recorder = controller.recorder
        check("329.4: close() on a controller that never recorded or played: nothing raises, nothing is listening",
              not controller.recording and bus.listening(FRAME_CHANNEL) == [], bus.listening(FRAME_CHANNEL))
        check("329.4: ... and its recorder was never started: no path, no frames, no error",
              recorder.path is None and recorder.frames == 0 and recorder.error is None,
              (recorder.path, recorder.frames, recorder.error))
        stopped = recorder.stop()
        check("329.4: ... the recorder's own stop() is a no-op too",
              stopped == (None, 0) and bus.listening(FRAME_CHANNEL) == [], stopped)

    with tempfile.TemporaryDirectory() as tmp:
        bus = FakeBus()
        controller = controller_of(bus, tmp)
        controller.record()
        bus.publish(FRAME_CHANNEL, frame(1))
        controller.stop_recording()
        controller.close()
        controller.close()
        check("329.4: a normal stop() then close(): nothing raises, and no subscription is left",
              not controller.recording and bus.listening(FRAME_CHANNEL) == [], bus.listening(FRAME_CHANNEL))

    with tempfile.TemporaryDirectory() as tmp:
        bus = FakeBus()
        controller = controller_of(bus, tmp)
        controller.record()
        bus.publish(FRAME_CHANNEL, frame(1))
        controller.close()
        controller.close()
        check("329.4: close() twice while recording: it closes once, and the second finds nothing",
              not controller.recording and bus.listening(FRAME_CHANNEL) == [], bus.listening(FRAME_CHANNEL))

    with tempfile.TemporaryDirectory() as tmp:
        bus = FakeBus()
        controller = controller_of(bus, tmp)
        controller.record()
        recorder = controller.recorder
        recorder._handle = BrokenFile()
        bus.publish(FRAME_CHANNEL, frame(2))  # the disk fails: the recording stops
        check("329.4: after a disk error the subscription is still there, for close() to take away",
              not recorder.recording and bus.listening(FRAME_CHANNEL) != [], bus.listening(FRAME_CHANNEL))
        controller.close()
        check("329.4: ... and close() takes it away, raising nothing",
              not controller.recording and bus.listening(FRAME_CHANNEL) == [], bus.listening(FRAME_CHANNEL))
        check("329.4: ... the reason stays readable after close()",
              "disk full" in (recorder.error or ""), recorder.error)


section("329.1 the update's quit", update_quit)
section("329.2 the place that does not fit", places)
section("329.3 the fitted zoom refused", lambda: patched(fitted_zoom))
section("329.3 a start at 1x only", lambda: patched(only_1x))
section("329.3 a start refused", lambda: patched(refused_start))
section("329.4 the stopped recording", closed_recorder)
finish()
