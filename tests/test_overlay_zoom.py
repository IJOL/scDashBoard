r"""Tests for the overlay's zoom: the whole overlay drawn larger, by steps.

Run from the project root:  .venv\Scripts\python.exe tests\test_overlay_zoom.py

No window is shown. The overlay runs on a made-up window that is a plain block of
memory, on made-up monitors; one real window, never shown, changes its bitmap to see
that Windows takes it and that nothing is left behind.
"""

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


from overlay_fakes import BIG, SMALL, Config, Mouse, Window, fresh, overlay, pilot  # noqa: E402

from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.overlay import layered_window as lw  # noqa: E402
from helpers.overlay.canvas import GdipCanvas  # noqa: E402
from helpers.overlay.overlay import Overlay  # noqa: E402
from helpers.overlay.panel import BITMAP_H, CHMAX, CW, CYAN, HMAX, W, compact_height, height, status_height  # noqa: E402

try:
    from helpers.overlay.panel import mode_button_rect, view_button_rect, zoom_button_rects  # noqa: E402
    from helpers.overlay.place import STEPS, Hold, fitting, step, zoom_of  # noqa: E402
except ImportError as exc:
    check("the overlay knows of its zoom and its buttons", False, f"{type(exc).__name__}: {exc}")
    finish()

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
            check(f"it starts at {zoom}\u00d7, with its bitmap made once", made._scale == scale and made._window.sizes == [(round(W * scale), round(BITMAP_H * scale))]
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


def no_room_at_first():
    """2026-12-26: the zoom's bitmap refused while the app starts left the player with no
    overlay at all. It starts at 1x, as it goes on at the size it had when it is refused later."""
    import wx

    import helpers.overlay.overlay as module
    app = wx.App(False)  # _placement asks wx for the primary display
    wx.Log.SetActiveTarget(wx.LogStderr())

    class NoTimer:
        def __init__(self, _callback):
            pass

        Start = lambda self, _ms: None  # noqa: E731,N815 - wx's name
        Stop = lambda self: None  # noqa: E731

    class Short(Window):
        """Windows gives no bitmap wider than `most`."""
        most, asked = 0, []

        def _make(self, width, height):
            Short.asked.append(width)
            if width > Short.most:
                raise OSError(f"could not create the overlay's bitmap of {width} x {height}")
            super()._make(width, height)

        resize = _make

    heard = Heard()
    logging.getLogger("helpers.overlay.overlay").addHandler(heard)
    real = module.LayeredWindow, module._Tick
    module.LayeredWindow, module._Tick = Short, NoTimer
    try:
        config, bus = Config({"overlay.zoom": 2}), Listed()
        made = Overlay(bus, config, inputs=Mouse())
        dpi = made._placement()[1]
        if fitting(2, (W * dpi, HMAX * dpi), BIG) != 2:
            check("the monitor of this check has room for 2\u00d7", False, dpi)
            return
        Short.most = round(W * dpi)
        try:
            made.show()
            said = ""
        except OSError as exc:
            said = str(exc)
        check("refused at the very start: there is an overlay all the same, at 1\u00d7", said == "" and made._window is not None and made._scale == dpi
              and made._window.sizes == [(round(W * dpi), round(BITMAP_H * dpi))], (said, made._scale, Short.asked))
        if said:
            return
        for _ in range(5):
            made._on_frame(fresh())
            made._on_tick()
        check("... it is drawn, and the player's choice stays", made._window.presented[-1][0] == round(W * dpi) and config["overlay.zoom"] == 2 and config.saved == [],
              (made._window.presented[-1:], config.saved))
        check("... the larger one is asked for once, not at each tick, and the log says so once", Short.asked.count(round(W * dpi * 2)) == 1
              and sum("zoom" in line for line in heard.lines) == 1, (Short.asked, heard.lines))
        Short.most = 10 ** 6
        config["overlay.zoom"] = 1.5
        made._on_tick()
        check("... and another zoom is tried again", made._scale == 1.5 * dpi, made._scale)
        made.stop()
        check("stopped, it listens to nothing", bus.live == {}, bus.live)

        for zoom in (2, 1):  # after its zoom, or at 1x from the first
            Short.most, bus = 0, Listed()
            made = Overlay(bus, Config({"overlay.zoom": zoom}), inputs=Mouse())
            try:
                made.show()
                said = ""
            except OSError as exc:
                said = str(exc)
            check(f"refused at 1\u00d7 too, with {zoom}\u00d7 asked for: show() says so, for POWER to tell", "bitmap" in said, said)
            check("... and the overlay that is not there listens to nothing", bus.live == {}, bus.live)
    finally:
        module.LayeredWindow, module._Tick = real
        logging.getLogger("helpers.overlay.overlay").removeHandler(heard)
    del app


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
        mine = lambda: (count(), ctypes.windll.user32.GetGuiResources(ctypes.windll.kernel32.GetCurrentProcess(), 1))  # noqa: E731 - and its windows
        try:
            lw.gdi32.CreateDIBSection = lambda *args: None
            start, raised = mine(), 0
            for _ in range(10):
                try:
                    lw.LayeredWindow(-20000, -20000, 100, 100)
                except OSError:
                    raised += 1
            now = mine()
        finally:
            lw.gdi32.CreateDIBSection = refusing
        check("a window that is born without its bitmap raises, and is not left half made", raised == 10 and now[0] <= start[0] and now[1] <= start[1],
              (raised, start, now))
    finally:
        window.destroy()


# 3. the buttons on the overlay ------------------------------------------------------------------------

AT_MENU = {"header": {"sequence": "1"}, "game": {"state": "GAME_STATE_FRONT_END"}}
KINDS = (("full, PVE", {}), ("full, PVP", {"overlay_mode": "pvp"}), ("compact, PVP", {"overlay_mode": "pvp", "overlay_compact": True}),
         ("no live data", {"live": False}), ("compact, no live data", {"live": False, "overlay_compact": True}), ("one line", {"overlay_mode": "pvp", "menu": True}))


class Words:
    """The overlay's canvas, writing down the words of the last drawing: {words: (x, y, alpha)}."""

    def __init__(self, canvas):
        self.canvas, self.said = canvas, {}

    def begin(self):
        self.said = {}
        self.canvas.begin()

    def text(self, x, y, s, size, color, *args, **more):
        self.said[s] = (x, y, tuple(color[:3]), color[3])
        self.canvas.text(x, y, s, size, color, *args, **more)

    def __getattr__(self, name):
        return getattr(self.canvas, name)


def held(menu=False, hold=Hold(2500, 1400, "br"), **how):
    """An overlay held by a corner, with Alt+Shift down over it."""
    made, config, mouse = overlay(pilots=0 if menu else 2, **how)
    made._canvas, made._hold, made._drawn = Words(made._canvas), hold, None
    if menu:
        made._on_frame(fresh(AT_MENU))
    made._on_tick()
    mouse.held, mouse.at = True, (made._window.x + 5, made._window.y + 5)
    made._on_tick()
    return made, config, mouse


def rects(made):
    """{name: where each button is, in logical pixels}."""
    width = CW if made._compact else W
    minus, label, plus = zoom_button_rects(width, made._rows)
    return {"minus": minus, "label": label, "plus": plus, "view": view_button_rect(width, made._rows), "layout": mode_button_rect(width, made._rows)}


def on(made, name):
    """The middle of a button on the screen."""
    x, y, w, h = rects(made)[name]
    return round(made._window.x + (x + w / 2) * made._scale), round(made._window.y + (y + h / 2) * made._scale)


def press(made, mouse, poll=False):
    """One click where the mouse is, seen by the window's message and the poll, or
    by the poll alone, as with the game in front."""
    x, y = mouse.at[0] - made._window.x, mouse.at[1] - made._window.y
    mouse.pressed = True
    if not poll:
        made._on_mouse("down", x, y)
    made._on_tick()
    made._on_tick()
    mouse.pressed = False
    if not poll:
        made._on_mouse("up", x, y)
    made._on_tick()


def under(made, mouse):
    """The button under the mouse now."""
    x, y = (mouse.at[0] - made._window.x) / made._scale, (mouse.at[1] - made._window.y) / made._scale
    return next((name for name, (bx, by, bw, bh) in rects(made).items() if bx <= x < bx + bw and by <= y < by + bh), None)


def shown():
    for zoom in (1, 1.5, 3):
        for name, how in KINDS:
            made, _config, _mouse = held(overlay_zoom=zoom, **how)
            where, width, rows, said = rects(made), CW if made._compact else W, made._rows, made._canvas.said
            order = [where[one] for one in ("minus", "label", "plus", "view", "layout")]
            check(f"{zoom:g}\u00d7, {name}: from left to right and inside the panel", all(a[0] + a[2] <= b[0] for a, b in zip(order, order[1:]))
                  and order[2][0] + order[2][2] + 4 <= order[3][0] and order[3][0] + order[3][2] + 2 <= order[4][0]
                  and order[0][0] > width / 2 and order[4][0] + order[4][2] <= width - 8 and all(y >= 2 and y + h <= rows - 2 and h >= 16 for _x, y, _w, h in order), (rows, order))
            words = {"minus": "\u2212", "label": f"{zoom:g}\u00d7", "plus": "+", "view": "PVE" if how.get("overlay_mode") == "pvp" else "PVP",
                     "layout": "FULL" if made._compact else "COMPACT"}
            inside = {one: word in said and where[one][0] <= said[word][0] <= where[one][0] + where[one][2] and where[one][1] < said[word][1] < where[one][1] + where[one][3]
                      for one, word in words.items()}
            check(f"... each with its word inside ({zoom:g}\u00d7, {name})", all(inside.values()), (inside, said))
            wide = {one: made._canvas.text_width(word, 12, 700) <= where[one][2] - 4 for one, word in words.items()}
            check(f"... and room for it ({zoom:g}\u00d7, {name})", all(wide.values()), wide)
    free, _config, mouse = overlay(pilots=2)
    free._canvas, free._drawn = Words(free._canvas), None
    free._on_tick()
    check("without Alt+Shift there are none", not {"\u2212", "+", "1\u00d7", "COMPACT"} & set(free._canvas.said), free._canvas.said)


def clicks():
    wanted = {"minus": lambda zoom, how: ("overlay.zoom", step(zoom, False)), "plus": lambda zoom, how: ("overlay.zoom", step(zoom, True)),
              "view": lambda zoom, how: ("overlay.mode", "pve" if how.get("overlay_mode") == "pvp" else "pvp"),
              "layout": lambda zoom, how: ("overlay.compact", not how.get("overlay_compact", False))}
    for zoom in (1.25, 1.5, 2.5):
        for name, how in KINDS:
            for poll in (False, True):
                wrong = {}
                for button, says in wanted.items():
                    made, config, mouse = held(overlay_zoom=zoom, **how)
                    mouse.at = on(made, button)
                    press(made, mouse, poll)
                    if config.saved != [says(zoom, how)] or made._dragging:
                        wrong[button] = (config.saved, made._dragging)
                    if under(made, mouse) != button:
                        wrong[button + " is not under the mouse any more"] = under(made, mouse)
                check(f"{zoom:g}\u00d7, {name}: each button does its thing once and stays under the mouse ({'the poll alone' if poll else 'with the message'})", wrong == {}, wrong)
    made, config, mouse = held(overlay_zoom=2)
    mouse.at = on(made, "label")
    before = made._window.rect()
    mouse.pressed = True
    made._on_mouse("down", mouse.at[0] - before[0], mouse.at[1] - before[1])
    made._on_tick()
    mouse.at = (mouse.at[0] - 200, mouse.at[1] - 100)
    made._on_tick()
    check("the number is no button: it does nothing and drags nothing", config.saved == [] and made._window.rect() == before, (config.saved, made._window.rect()))


def again():
    for name, how in (("full", {}), ("compact", {"overlay_compact": True})):
        made, config, mouse = held(overlay_zoom=1, **how)
        corner = made._hold
        mouse.at = on(made, "plus")
        for poll in (False, True, False):
            press(made, mouse, poll)
        check(f"+ three times without moving the mouse is three steps ({name})", config.saved == [("overlay.zoom", zoom) for zoom in (1.25, 1.5, 1.75)], config.saved)
        check("... with the button always under it", under(made, mouse) == "plus", under(made, mouse))
        mouse.held = False
        made._on_tick()
        x, y, w, _h = made._window.rect()
        check("let go, the overlay goes to its corner, at its new size", made._scale == 1.75 and (x + w, y + made._size[1]) == (2500, 1400) and made._hold == corner,
              (made._scale, made._window.rect(), made._hold))
        mouse.held, mouse.at = True, on(made, "minus")
        made._on_tick()
        config.saved.clear()
        for _ in range(3):
            press(made, mouse)
        check(f"\u2212 the same, though the overlay shrinks ({name})", config.saved == [("overlay.zoom", zoom) for zoom in (1.5, 1.25, 1)] and under(made, mouse) == "minus",
              (config.saved, under(made, mouse)))
        mouse.at = on(made, "view")
        press(made, mouse)
        check("... and from there another button can be clicked", config.saved[-1] == ("overlay.mode", "pvp"), config.saved)
        for poll, (to_x, to_y) in ((False, (1000, 300)), (True, (900, 250))):
            mouse.at = (made._window.x + 20, made._window.y + 40)
            made._on_tick()
            mouse.pressed = True
            if not poll:
                made._on_mouse("down", 20, 40)
            made._on_tick()
            mouse.at = (to_x + 20, to_y + 40)
            made._on_tick()
            seen = "the poll alone" if poll else "with the message"
            check(f"... or the overlay dragged, from where it is ({seen})", made._dragging and made._window.rect()[:2] == (to_x, to_y), (made._dragging, made._window.rect()))
            mouse.pressed = False
            if not poll:
                made._on_mouse("up", 20, 40)
            places = []
            for _ in range(3):
                made._on_tick()
                places.append(made._window.rect()[:2])
            check(f"... and it stays where it is dropped, with Alt+Shift still down ({seen})", places == [(to_x, to_y)] * 3, places)
            mouse.at = on(made, "view")
            press(made, mouse, poll)


def before_the_click():
    """Held by its bottom, the overlay's top moves when a pilot comes or goes, or the data
    stops: between reaching a button and clicking it, it went from under the mouse, and
    the click was for the game."""
    def group(count):
        return lambda made: (made.set_participants([pilot(number) for number in range(count)]), made._on_frame(fresh()))

    def silence(made):
        made._last_frame_at -= 10

    does = {"plus": "overlay.zoom", "minus": "overlay.zoom", "view": "overlay.mode", "layout": "overlay.compact"}
    for zoom in (1.25, 2):
        for name, change in (("a pilot leaves", group(1)), ("three pilots come", group(5)), ("the data stops", silence)):
            wrong = {}
            for button, key in does.items():
                for poll in (False, True):
                    made, config, mouse = held(overlay_zoom=zoom)
                    corner = made._hold
                    mouse.at = on(made, button)
                    made._on_tick()
                    change(made)
                    made._on_tick()
                    if not made._grabbing or under(made, mouse) != button:
                        wrong[button, poll] = (made._grabbing, under(made, mouse))
                        continue
                    press(made, mouse, poll)
                    mouse.held = False
                    made._on_tick()
                    x, y, w, _h = made._window.rect()
                    if [saved[0] for saved in config.saved] != [key] or made._hold != corner or (x + w, y + made._size[1]) != (2500, 1400):
                        wrong[button, poll] = (config.saved, made._hold, made._window.rect())
            check(f"{name} with the mouse on a button: it stays under it, the click does its thing, and let go the overlay is at its corner ({zoom:g}\u00d7)", wrong == {}, wrong)


def held_still():
    """Held with Alt+Shift it stays where it is, also through a click that moves nothing."""
    for poll in (False, True):
        made, config, mouse = held(overlay_zoom=1.25)
        made.set_participants([pilot(0)])
        made._on_frame(fresh())
        made._on_tick()
        mouse.at = (made._window.x + 60, made._window.y + 60)  # beside the buttons
        made._on_tick()
        before = made._window.rect()
        press(made, mouse, poll)
        check(f"a pilot has left, and a click beside the buttons does not take them from under the mouse ({'the poll alone' if poll else 'with the message'})",
              made._window.rect() == before and config.saved == [], (before, made._window.rect(), config.saved))
        mouse.held = False
        made._on_tick()
        x, y, w, _h = made._window.rect()
        check("... and let go it goes to its corner", (x + w, y + made._size[1]) == (2500, 1400), (made._window.rect(), made._size))


def to_the_last_pixel():
    """By rounding, after a click on the edge of a button the mouse could be one pixel
    outside it: the next click did nothing."""
    import math
    wrong, tried = [], 0
    for zoom in (1, 1.25, 1.5, 1.75, 2.5):
        for how in ({}, {"overlay_compact": True}):
            for button in ("minus", "plus", "view", "layout"):
                made, _config, _mouse = held(overlay_zoom=zoom, **how)
                (x, y, w, h), s = rects(made)[button], made._scale
                across = math.ceil(x * s), math.ceil((x + w) * s) - 1
                down = math.ceil(y * s), math.ceil((y + h) * s) - 1
                for px in across:
                    for py in down:
                        made, _config, mouse = held(overlay_zoom=zoom, **how)
                        mouse.at = made._window.x + px, made._window.y + py
                        made._on_tick()
                        press(made, mouse)
                        tried += 1
                        if under(made, mouse) != button:
                            wrong.append((f"{zoom:g}\u00d7", "compact" if how else "full", button, (px, py), under(made, mouse)))
    check("a click on any corner of a button leaves the mouse on that button", tried == 160 and wrong == [], (tried, len(wrong), wrong[:4]))


def beside():
    """A click beside the buttons is no drag, though the hand moves a little in it: after
    `+` the overlay may be partly outside the screen, under the mouse, and a drag that the
    player did not make took it inside and saved that for its place."""
    for monitors, screens in (((BIG,), "one screen"), ((BIG, SMALL), "two screens")):
        for how in ({}, {"overlay_compact": True}):
            for poll in (False, True):
                for hand in ((0, 0), (2, -3)):
                    made, config, mouse = held(hold=Hold(2535, 1367, "br"), monitors=monitors, **how)
                    mouse.at = on(made, "plus")
                    for _ in range(4):
                        press(made, mouse, poll)
                    mouse.at = (mouse.at[0], mouse.at[1] + 60)  # still over the panel, under the buttons
                    made._on_tick()
                    before, count, pinned = made._window.rect(), len(config.saved), under(made, mouse)
                    mouse.pressed = True
                    if not poll:
                        made._on_mouse("down", mouse.at[0] - before[0], mouse.at[1] - before[1])
                    made._on_tick()
                    mouse.at = (mouse.at[0] + hand[0], mouse.at[1] + hand[1])
                    made._on_tick()
                    if not poll:
                        made._on_mouse("move", 0, 0)
                    mouse.pressed = False
                    if not poll:
                        made._on_mouse("up", 0, 0)
                    made._on_tick()
                    name = f"{screens}, {'compact' if how else 'full'}, {'the poll alone' if poll else 'with the message'}, the hand moves {hand}"
                    check(f"a click beside the buttons moves nothing and saves nothing ({name})", pinned is None and made._window.rect() == before
                          and len(config.saved) == count and made._hold == Hold(2535, 1367, "br"), (pinned, before, made._window.rect(), config.saved[count:]))
                    mouse.held = False
                    made._on_tick()
                    x, y, w, _h = made._window.rect()
                    check("... and let go, it is at its corner", (x + w, y + made._size[1]) == (2535, 1367), (made._window.rect(), made._size))
    made, config, mouse = held(hold=Hold(2500, 1440, "br"))
    mouse.at = (made._window.x + 60, made._window.y + 60)
    made._on_tick()
    mouse.pressed = True
    made._on_tick()
    made.set_participants([pilot(number) for number in range(6)])
    made._on_frame(fresh())
    made._on_tick()
    before = made._window.rect()[:2]
    mouse.pressed = False
    made._on_tick()
    check("the button held still while the group grows: nothing moves and nothing is saved", config.saved == [] and made._window.rect()[:2] == before,
          (config.saved, before, made._window.rect()))
    mouse.held = False
    made._on_tick()
    x, y, w, _h = made._window.rect()
    check("... and let go it is at its corner, whole", (x + w, y + made._size[1]) == (2500, 1440), (made._window.rect(), made._size))
    made, config, mouse = held(hold=Hold(1000, 500, "tl"))
    start = made._window.rect()[:2]
    mouse.at = (start[0] + 60, start[1] + 60)
    made._on_tick()
    mouse.pressed = True
    made._on_tick()
    for far in (40, 2):
        mouse.at = (start[0] + 60 + far, start[1] + 60)
        made._on_tick()
    mouse.pressed = False
    made._on_tick()
    check("a drag can still leave it two pixels away", made._window.rect()[:2] == (1002, 500) and config.saved == [("overlay.position", "1842,500,tr")], (made._window.rect(), config.saved))


def ends():
    for button, zoom, how in (("minus", 1, {}), ("plus", 3, {}), ("plus", 4, {"overlay_compact": True})):
        made, config, mouse = held(overlay_zoom=zoom, **how)
        word = "\u2212" if button == "minus" else "+"
        other = "+" if button == "minus" else "\u2212"
        check(f"{word} at {zoom}\u00d7 is dim, the other is not", made._canvas.said[word][3] < 0.5 and made._canvas.said[other][2:] == (CYAN, 1.0),
              (made._canvas.said[word], made._canvas.said[other]))
        mouse.at, before = on(made, button), made._window.rect()
        press(made, mouse)
        check("... and does nothing", config.saved == [] and made._window.rect() == before and not made._dragging, (config.saved, made._window.rect()))
    made, config, mouse = held(overlay_zoom=4)
    check("a zoom that does not fit shows the one it has", "3\u00d7" in made._canvas.said and "4\u00d7" not in made._canvas.said, made._canvas.said)
    mouse.at = on(made, "minus")
    press(made, mouse)
    check("... and \u2212 goes down from that one", config.saved == [("overlay.zoom", 2.5)] and made._scale == 2.5, (config.saved, made._scale))


section("steps", steps)
section("fits", fits)
section("sizes", sizes)
section("changing", changing)
section("born", born)
section("refused", refused)
section("no room at first", no_room_at_first)
section("real window", real_window)
section("shown", shown)
section("clicks", clicks)
section("again", again)
section("before the click", before_the_click)
section("held still", held_still)
section("to the last pixel", to_the_last_pixel)
section("beside", beside)
section("ends", ends)
finish()
