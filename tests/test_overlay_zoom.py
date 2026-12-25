r"""Tests for the overlay's zoom: the whole overlay drawn larger, by steps.

Run from the project root:  .venv\Scripts\python.exe tests\test_overlay_zoom.py

No window is shown. The overlay runs on a made-up window that is a plain block of
memory, on made-up monitors; one real window, never shown, changes its bitmap to see
that Windows takes it and that nothing is left behind.
"""

import copy
import ctypes
import logging
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.core import config_utils  # noqa: E402

_OWN = tempfile.TemporaryDirectory(prefix="scdash-settings-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the player's own settings

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:900])
    if not cond:
        failures.append(name)


def finish():
    print()
    if failures:
        print(ascii(f"FAILURES: {len(failures)}: " + ", ".join(failures)).strip("'\""))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.overlay import layered_window as lw  # noqa: E402
from helpers.overlay.canvas import GdipCanvas  # noqa: E402
from helpers.overlay.overlay import Overlay  # noqa: E402
from helpers.overlay.panel import CHMAX, CW, HMAX, W, compact_height, height, status_height  # noqa: E402

try:
    from helpers.overlay.place import STEPS, fitting, step, zoom_of  # noqa: E402
except ImportError as exc:
    check("helpers.overlay.place imports", False, f"{type(exc).__name__}: {exc}")
    finish()

BIG, SMALL = (0, 0, 2560, 1440), (2560, 200, 1920, 1080)
FULL, COMPACT = (W, HMAX), (CW, CHMAX)


# 1. which zoom --------------------------------------------------------------------------------

def steps():
    check("the steps", tuple(STEPS) == (1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4), STEPS)
    check("each one is itself", [zoom_of(value) for value in STEPS] == list(STEPS), [zoom_of(value) for value in STEPS])
    got = {repr(value): zoom_of(value) for value in (1.4, 0.5, 0, -3, 9, 10 ** 400, None, "2", "big", True, [2], float("nan"), float("inf"))}
    check("anything else is the step under it, and 1 what is no number", got == {
        "1.4": 1.25, "0.5": 1, "0": 1, "-3": 1, "9": 4, repr(10 ** 400): 4, "None": 1, "'2'": 1, "'big'": 1, "True": 1, "[2]": 1, "nan": 1, "inf": 1},
        {key[:9]: value for key, value in got.items()})
    check("one step up and one down", [step(1, True), step(1.5, True), step(3, True), step(4, False), step(1.25, False)] == [1.25, 1.75, 4, 3, 1])
    check("and no further than the ends", (step(4, True), step(1, False)) == (4, 1), (step(4, True), step(1, False)))


def fits():
    def at(size, windows=1.0):
        return size[0] * windows, size[1] * windows
    got = [fitting(4, FULL, BIG), fitting(4, COMPACT, BIG), fitting(3, FULL, SMALL), fitting(4, COMPACT, SMALL)]
    check("what fits: 3 and 4 on a 2560 px screen, 2 and 3 on a 1920 px one", got == [3, 4, 2, 3], got)
    check("what is asked for, when it fits", [fitting(zoom, FULL, BIG) for zoom in (1, 1.5, 2.5)] == [1, 1.5, 2.5])
    check("Windows' own scale counts: at 150 %, 3 is 2", fitting(3, at(FULL, 1.5), BIG) == 2, fitting(3, at(FULL, 1.5), BIG))
    check("on a screen narrower than the overlay, 1", fitting(2, FULL, (0, 0, 800, 600)) == 1)


# 2. the overlay ---------------------------------------------------------------------------------

class Config(dict):
    def __init__(self, values=None):
        super().__init__(values or {})
        self.saved = []

    def __bool__(self):
        return True

    def get(self, key, default=None):
        return dict.get(self, key, default)

    def set(self, key, value, save=True):
        self[key] = value
        self.saved.append((key, value))


class Mouse:
    """The keys, the button, the cursor and two monitors of different sizes."""

    def __init__(self, monitors=(BIG, SMALL)):
        self.held, self.pressed, self.at = False, False, (-9999, -9999)
        self.monitors = list(monitors)

    def keys(self):
        return self.held, self.held

    def button(self):
        return self.pressed

    def cursor(self):
        return self.at

    def bounds(self):
        left, top = min(m[0] for m in self.monitors), min(m[1] for m in self.monitors)
        return left, top, max(m[0] + m[2] for m in self.monitors) - left, max(m[1] + m[3] for m in self.monitors) - top

    def monitor(self, point):
        """The one that has the point, else the nearest."""
        def away(m):
            return max(m[0] - point[0], 0, point[0] - m[0] - m[2] + 1) ** 2 + max(m[1] - point[1], 0, point[1] - m[1] - m[3] + 1) ** 2
        return min(self.monitors, key=away)


class Window:
    """A window that is only its memory."""

    refuses = False

    def __init__(self, x=0, y=0, width=W, height=HMAX):
        self.x, self.y = x, y
        self.sizes, self.presented = [], []
        self._make(width, height)
        self.size = (width, height)
        self.on_mouse, self.grab_cursor, self.shown = None, False, True

    def _make(self, width, height):
        self.width, self.height, self.stride = width, height, width * 4
        self.bits = (ctypes.c_ubyte * (width * height * 4))()
        self.sizes.append((width, height))

    def resize(self, width, height):
        if self.refuses:
            raise OSError("no memory for the overlay's bitmap")
        self._make(width, height)

    def present(self, height=None, width=None, at=None):
        self.size = (min(self.width, width or self.width), min(self.height, height or self.height))
        if at is not None:
            self.x, self.y = at
        self.presented.append(self.size)

    def move(self, x, y):
        self.x, self.y = x, y

    def rect(self):
        return (self.x, self.y) + self.size

    def show(self):
        self.shown = True

    def set_click_through(self, _on):
        pass

    def capture(self, _on):
        pass

    def drawn(self):
        """(width, height) of what is not empty in its memory."""
        data, wide, tall = bytes(self.bits), 0, 0
        for row in range(self.height):
            line = data[row * self.stride:(row + 1) * self.stride].rstrip(b"\0")
            if line:
                wide, tall = max(wide, -(-len(line) // 4)), row + 1
        return wide, tall


FRAME = {
    "header": {"sequence": "1"}, "game": {"state": "GAME_STATE_IN_GAME"},
    "actor": {"vitals": {"health": {"current": 100.0}}, "state": {"player_name": "Me", "tracked_contract": {
        "revision": 1, "details": {"title": "MY MISSION", "current_objective": {"text": "GO"}, "objectives_total": 1}}}},
    "vehicle": {"state": {"class_name": "A_B", "name": "B", "health": 1.0, "shields": {"faces": [1.0] * 4},
                          "master_mode": {"mode": "VEHICLE_MASTER_MODE_SCM"}}},
}


def pilot(number):
    return {"handle": f"Pilot_{number}", "ship": "GLADIUS", "status": "FLYING", "faces": [1.0] * 4, "hull": 1.0, "health": 100.0,
            "mission": None, "location": "Pyro", "shard": "", "crime_stat": 0, "armistice": False, "game_mode": "",
            "combat": {"mode": "SCM", "speed": 200, "boost": 1.0, "cm": (9, 9), "alarms": [], "hit": None}}


numbers = iter(range(2, 10 ** 6))


def fresh(frame=FRAME):
    """The same moment, one frame later."""
    frame = copy.deepcopy(frame)
    frame["header"]["sequence"] = str(next(numbers))
    return frame


def overlay(live=True, pilots=2, monitors=(BIG, SMALL), windows=1.0, at=(100, 100), **values):
    """An overlay on a made-up window; `windows` is Windows' own scale."""
    config, mouse = Config({key.replace("_", ".", 1): value for key, value in values.items()}), Mouse(monitors)
    made = Overlay(MessageBus(), config, inputs=mouse)
    made._dpi = made._scale = windows
    made._window = Window(*at, round(W * windows), round(HMAX * windows))
    made._window.on_mouse = made._on_mouse
    made._canvas = GdipCanvas(W, HMAX, windows, buffer=made._window.bits, stride=made._window.stride)
    made.set_participants([pilot(number) for number in range(pilots)])
    if live:
        made._on_frame(fresh())
    else:
        made._status = {"state": "connecting", "target": "127.0.0.1:2942"}
    made._on_tick()
    return made, config, mouse


def tall_of(made):
    if made._state is None:
        return status_height(made._status, CW if made._compact else W)
    return (compact_height if made._compact else height)(made._state)


def sizes():
    for zoom in STEPS:
        for name, live, compact, mode in (("full, PVE", True, False, "pve"), ("full, PVP", True, False, "pvp"), ("compact, PVP", True, True, "pvp"),
                                          ("no live data", False, False, "pve"), ("compact, no live data", False, True, "pve")):
            fitted = fitting(zoom, COMPACT if compact else FULL, BIG)
            made, _config, _mouse = overlay(live=live, overlay_zoom=zoom, overlay_compact=compact, overlay_mode=mode)
            wide, tall = (CW if compact else W) * fitted, tall_of(made) * fitted
            shown = made._window.presented[-1]
            check(f"{zoom:g}\u00d7, {name}: the window has that size", shown == (round(wide), int(tall) + 1), (shown, wide, tall))
            drawn = made._window.drawn()
            check(f"... and the drawing fills it ({zoom:g}\u00d7, {name})", abs(drawn[0] - wide) <= 2 and abs(drawn[1] - tall) <= 2, (drawn, wide, tall))
    made, _config, _mouse = overlay(overlay_zoom=3, windows=1.5, pilots=1)
    check("Windows' scale and the zoom go together, as far as they fit", made._scale == 1.5 * 2 and made._window.presented[-1][0] == W * 3,
          (made._scale, made._window.presented[-1]))
    made, _config, _mouse = overlay(overlay_zoom=3, at=(2700, 400))
    check("on the smaller monitor it is as large as fits there", made._scale == 2, made._scale)
    made, _config, mouse = overlay(overlay_zoom=4, overlay_compact=True, at=(10, 100))
    mouse.held, mouse.at = True, (60, 300)
    made._on_tick()
    mouse.pressed = True
    made._on_mouse("down", 50, 200)
    mouse.at = (2800, 500)
    made._on_tick()
    check("dragged there it keeps its size while it is held", made._dragging and made._scale == 4, (made._dragging, made._scale))
    mouse.pressed = False
    made._on_mouse("up", 0, 0)
    made._on_tick()
    check("... and takes the one that fits when it is dropped", made._scale == 3, made._scale)


def changing():
    made, config, _mouse = overlay(overlay_mode="pve")
    made.add_event("kill", "Buccaneer")
    window, state = made._window, made._state
    config["overlay.zoom"] = 2.5
    before = len(window.presented)
    made._on_tick()
    check("a zoom chosen in SETTINGS shows at the next tick", window.presented[-1][0] == W * 2.5 and len(window.presented) == before + 1, window.presented)
    check("... on the same window, with the mission and the pilots as they were", made._window is window and made._state is state
          and made._state.mission["title"] == "MY MISSION" and len(made._state.participants) == 2)
    made._on_tick()
    check("... and it is drawn once", len(window.presented) == before + 1, window.presented)
    made._on_frame(fresh())
    made._on_tick()
    check("the events are still there too", any(text == "Buccaneer" for _age, _kind, text in made._state.events), made._state.events)
    config["overlay.zoom"] = 1
    made._on_tick()
    check("and back", window.presented[-1][0] == W and made._scale == 1, window.presented[-1])
    config["overlay.zoom"] = 4
    made._on_tick()
    check("too large for the screen: as large as it fits, and the choice stays", made._scale == 3 and config["overlay.zoom"] == 4 and config.saved == [],
          (made._scale, config.saved))
    config["overlay.compact"] = True
    made._compact = True
    made._on_tick()
    check("... and the compact layout, which fits, gets it", made._scale == 4 and window.presented[-1][0] == CW * 4, (made._scale, window.presented[-1]))


def born():
    """show() makes the window with its zoom, instead of making it twice."""
    import wx

    import helpers.overlay.overlay as module
    app = wx.App(False)  # _placement asks wx for the primary display
    wx.Log.SetActiveTarget(wx.LogStderr())

    class NoTimer:
        def __init__(self, _callback):
            pass

        def Start(self, _ms):  # noqa: N802 - wx's name
            pass

        Stop = lambda self: None  # noqa: E731

    class Memory(Window):
        def destroy(self):
            pass

    real = module.LayeredWindow, module._Tick
    module.LayeredWindow, module._Tick = Memory, NoTimer
    try:
        for zoom in (1, 2):
            made = Overlay(MessageBus(), Config({"overlay.zoom": zoom}), inputs=Mouse())
            made.show()
            made._on_frame(fresh())
            made._on_tick()
            scale = made._dpi * fitting(zoom, (W * made._dpi, HMAX * made._dpi), BIG)
            check(f"it starts at {zoom}\u00d7, with its bitmap made once", made._scale == scale and made._window.sizes == [(round(W * scale), round(HMAX * scale))]
                  and made._window.presented[-1][0] == round(W * scale), (made._dpi, made._scale, made._window.sizes, made._window.presented[-1:]))
            made.stop()
    finally:
        module.LayeredWindow, module._Tick = real
    del app


class Heard(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


def refused():
    heard = Heard()
    logging.getLogger("helpers.overlay.overlay").addHandler(heard)
    try:
        made, config, _mouse = overlay()
        made._window.refuses = True
        config["overlay.zoom"] = 3
        for _ in range(5):
            made._on_frame(fresh())
            made._on_tick()
        check("Windows refuses the larger bitmap: the overlay goes on at the size it had", made._scale == 1 and made._window.presented[-1][0] == W, made._scale)
        check("... and the log says so once", sum("zoom" in line for line in heard.lines) == 1, heard.lines)
        made._window.refuses = False
        config["overlay.zoom"] = 2
        made._on_tick()
        check("another zoom is tried again", made._scale == 2, made._scale)
    finally:
        logging.getLogger("helpers.overlay.overlay").removeHandler(heard)


def real_window():
    count = lambda: ctypes.windll.user32.GetGuiResources(ctypes.windll.kernel32.GetCurrentProcess(), 0)  # noqa: E731 - its GDI objects
    ctypes.windll.kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    ctypes.windll.user32.GetGuiResources.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    window = lw.LayeredWindow(-20000, -20000, W, HMAX)  # never shown
    try:
        canvas = GdipCanvas(W, HMAX, 1.0, buffer=window.bits, stride=window.stride)
        handle, start = window.hwnd, count()
        for number in range(50):
            zoom = STEPS[number % len(STEPS)]
            window.resize(round(W * zoom), round(HMAX * zoom))
            canvas.resize(zoom, window.bits, window.stride)
            canvas.begin()
            canvas.rect(0, 0, W, HMAX, (255, 255, 255, 1.0))
            canvas.text(20, 40, "sharp", 12, (0, 0, 0, 1.0))
            canvas.end()
            shown = window.present(round(HMAX * zoom), round(W * zoom))
            if number < len(STEPS):
                last = window.bits[window.stride * (window.height - 2) + 4 * (window.width - 2)]
                check(f"a real window takes {zoom:g}\u00d7: Windows shows it and the drawing gets to its corner", bool(shown) and last == 255
                      and window.rect()[2:] == (round(W * zoom), round(HMAX * zoom)) and window.stride == 4 * window.width,
                      (shown, last, window.rect(), window.stride))
        check("... it is the same window, and fifty changes leave nothing behind", window.hwnd == handle and count() <= start, (start, count()))
        refusing, before = lw.gdi32.CreateDIBSection, (window.bits, window.stride, window.rect())
        try:
            lw.gdi32.CreateDIBSection = lambda *args: None
            try:
                window.resize(9999, 9999)
                said = ""
            except OSError as exc:
                said = str(exc)
        finally:
            lw.gdi32.CreateDIBSection = refusing
        check("a bitmap that Windows refuses raises, and the old one stays", said and (window.bits, window.stride, window.rect()) == before, said)
        check("... and still shows", bool(window.present()))
    finally:
        window.destroy()


section("steps", steps)
section("fits", fits)
section("sizes", sizes)
section("changing", changing)
section("born", born)
section("refused", refused)
section("real window", real_window)
finish()
